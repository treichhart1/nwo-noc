"""Support purpose authorization over the existing canonical notification outbox.

No phone replacement, account enumeration, implicit channel consent or failover.
All bodies (especially OTPs) stay in an encrypted extension, never Plan.message.
"""

import json
import hmac
import re
import secrets
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4
from sqlalchemy import select, func, text, or_
from app.core.config import settings
from app.customers.models import CustomerAccount, CustomerService
from app.models.entities import User
from app.signup import crypto
from app.services.rf_analytics_queries import utc
from app.notifications.models import (
    NotificationPlan as Plan,
    NotificationDelivery as Delivery,
    NotificationAttempt as Attempt,
)
from app.notifications.sms_models import SMSProviderConfig, SMSWebhookEvent
from app.notifications.email_models import EmailProvider, EmailSuppression
from app.notifications.secrets import seal, unseal
from app.notifications.sms_identity import contact_hash
from .models import Conversation, Event, now
from .channel_models import (
    SupportPolicy,
    SupportBinding,
    SupportInbound,
    SupportEnvelope,
)
from .channel_contracts import SupportConfig
from . import engine


def policy(db, *, authorized=False):
    row = db.get(SupportPolicy, 1)
    cfg = SupportConfig.model_validate(row.config if row else {})
    if authorized:
        actor = db.get(User, row.authorized_by) if row and row.authorized_by else None
        if (
            not row
            or not cfg.enabled
            or cfg.emergency_disabled
            or not actor
            or not actor.is_active
            or actor.role != "admin"
            or row.authorized_revision != row.revision
            or not row.authorized_at
            or not row.authorization_reference
        ):
            raise ValueError("Support requires current administrator authorization")
    return row, cfg


def protected(value):
    return seal(
        settings.notifications_vault_key_file,
        json.dumps(value, sort_keys=True, ensure_ascii=False),
    )


def unlock(value):
    return json.loads(unseal(settings.notifications_vault_key_file, value))


def content_hash(value):
    return crypto.digest("support_delivery", json.dumps(value, sort_keys=True))


def peer_blocked(db, phone):
    from app.notifications.models import (
        NotificationContactSuppression,
        NotificationSuppression,
    )
    from app.notifications.service import contact_hash as legacy_hash

    return bool(
        db.get(NotificationContactSuppression, legacy_hash(phone))
        or db.scalar(
            select(SMSWebhookEvent.key)
            .where(
                SMSWebhookEvent.contact_hash == contact_hash(phone),
                SMSWebhookEvent.kind == "stop",
            )
            .limit(1)
        )
        or db.scalar(
            select(CustomerAccount.id)
            .where(
                CustomerAccount.phone == phone, CustomerAccount.sms_opt_out.is_(True)
            )
            .limit(1)
        )
    )


def registered(c, db):
    claim = crypto.unseal(c, c.pii_ciphertext)["identity"]
    account = db.scalar(
        select(CustomerAccount).where(
            CustomerAccount.external_id == claim["account_reference"],
            CustomerAccount.source_deleted_at.is_(None),
        )
    )
    if not account or utc(account.last_synced_at) < now() - timedelta(
        seconds=settings.customer_support_source_max_age_seconds
    ):
        raise ValueError("Registered source requires review")
    phone = claim["contact_method"] == "registered_phone"
    normal = (
        (lambda x: re.sub(r"\D", "", x)[-10:])
        if phone
        else (lambda x: x.strip().casefold())
    )
    destination = account.phone if phone else account.email
    if not destination or not hmac.compare_digest(
        normal(destination), normal(claim["contact"])
    ):
        raise ValueError("Registered source requires review")
    services = list(
        db.scalars(
            select(CustomerService)
            .where(
                CustomerService.customer_id == account.id,
                CustomerService.source_deleted_at.is_(None),
            )
            .limit(2)
        )
    )
    # Never guess which service of a multi-service account the visitor owns.
    if len(services) != 1:
        raise ValueError("Service selection requires staff review")
    return account, services[0], destination, phone


def enqueue(
    db,
    c,
    *,
    source_key,
    purpose,
    provider,
    destination,
    body,
    number=None,
    simulated=False,
    requested_by=None,
):
    row, cfg = policy(db, authorized=True)
    if provider in {"twilio","telnyx"}:
        from .numbers import route as number_route
        if not number_route(cfg,provider,number):raise ValueError("Support number unavailable")
    if settings.customer_support_delivery_fixture:
        from app.signup.providers import isolated

        if not isolated():
            raise ValueError(
                "Synthetic support fixture outside isolated staging is forbidden"
            )
        simulated = True
    prior = db.scalar(
        select(SupportEnvelope).where(SupportEnvelope.source_key == source_key)
    )
    if prior:
        return prior.delivery_id
    actor = row.authorized_by
    pr = db.get(
        SMSProviderConfig if provider in {"twilio", "telnyx"} else EmailProvider,
        provider,
    )
    if not pr:
        raise ValueError("Configured provider unavailable")
    payload = {"destination": destination, "body": body, "number": number}
    if requested_by is not None:payload["requested_by"] = requested_by
    if purpose == "human" and c.ticket_reference:
        from .models import Ticket

        ticket = db.scalar(
            select(Ticket).where(
                Ticket.reference == c.ticket_reference,
                Ticket.service_id == c.service_id,
                Ticket.customer_id == c.customer_id,
            )
        )
        if not ticket:
            raise ValueError("Canonical ticket source requires review")
        payload.update(
            ticket_reference=ticket.reference, ticket_revision=ticket.revision
        )
    if purpose == "verification":
        payload["verification_hash"] = c.code_hash
    digest = content_hash(payload)
    plan = Plan(
        dedupe_key=crypto.digest("support_source", source_key),
        kind="support_" + purpose,
        severity="info",
        confidence="verified_request",
        status="approved",
        target={"support": c.id},
        evidence={"purpose": purpose},
        snapshot={"support_revision": row.revision},
        fingerprint=digest,
        created_by=actor,
        approved_by=actor,
        approved_at=now(),
        due_at=now(),
        message="[Encrypted support content]",
        slack_payload={},
    )
    db.add(plan)
    db.flush()
    delivery = Delivery(
        plan_id=plan.id,
        channel="sms" if provider in {"twilio", "telnyx"} else "email",
        recipient_key=crypto.digest("support_recipient", destination.casefold()),
        state="queued",
        next_attempt_at=now(),
        sms_provider=provider if provider in {"twilio", "telnyx"} else None,
    )
    db.add(delivery)
    db.flush()
    envelope = SupportEnvelope(
        delivery_id=delivery.id,
        conversation_id=c.id,
        source_key=source_key,
        purpose=purpose,
        provider=provider,
        ciphertext=protected(payload),
        content_hash=digest,
        policy_revision=row.revision,
        provider_revision=pr.revision,
        control_revision=c.control_revision,
        expires_at=min(
            utc(c.expires_at),
            now() + timedelta(minutes=5 if purpose == "verification" else 10),
        ),
        simulated=simulated,
    )
    db.add(envelope)
    db.flush()
    if delivery.channel == "email":
        from app.notifications.email_models import EmailEnvelope
        from app.notifications.email_service import identity

        db.add(
            EmailEnvelope(
                delivery_id=delivery.id,
                support_delivery_id=delivery.id,
                provider=provider,
                source={"support": c.id},
                contact_hash=identity(destination),
                ciphertext=envelope.ciphertext,
            )
        )
    engine.audit(db, c, "delivery_prepared", actor)
    return delivery.id


def email_followup_destination(db, c):
    """Separate verified support-purpose permission; no implicit SMS/email crossover."""
    from app.notifications.email_models import EmailPreference
    from app.notifications.email_service import identity

    cfg = policy(db)[1]
    account = db.get(CustomerAccount, c.customer_id) if c.customer_id else None
    service = db.get(CustomerService, c.service_id) if c.service_id else None
    if (
        not cfg.email_replies
        or not c.verified_at
        or not account
        or not service
        or service.customer_id != account.id
        or account.source_deleted_at
        or service.source_deleted_at
        or not account.email
        or utc(account.last_synced_at)
        < now() - timedelta(seconds=settings.customer_support_source_max_age_seconds)
    ):
        raise ValueError(
            "Current verified service and independently enabled email replies required"
        )
    permission = db.scalar(
        select(EmailPreference).where(
            EmailPreference.customer_id == account.id,
            EmailPreference.purpose == "support",
            EmailPreference.granted.is_(True),
            EmailPreference.contact_hash == identity(account.email),
        )
    )
    if not permission or db.get(EmailSuppression, identity(account.email)):
        raise ValueError("Separate verified support email permission required")
    return cfg.email_provider, account.email


def issue_automatic(db, c, source_key):
    row, cfg = policy(db, authorized=True)
    if not cfg.automatic_verification:
        raise ValueError("Automatic verification disabled")
    account, service, destination, phone = registered(c, db)
    if c.code_expires_at and utc(c.code_expires_at) > now() + timedelta(minutes=4):
        raise ValueError("Resend cooldown")
    if c.verification_attempts >= 5:
        raise ValueError("Verification attempts exhausted")
    if phone and peer_blocked(db, destination):
        raise ValueError("Shared opt-out prevents delivery")
    code = engine.issue_code(
        db,
        c,
        service.id,
        "registered_phone" if phone else "registered_email",
        row.authorized_by,
    )
    from .numbers import destination as number_destination
    provider, number = number_destination(db,c,cfg) if phone else (cfg.email_provider,None)
    return enqueue(
        db,
        c,
        source_key=source_key,
        purpose="verification",
        provider=provider,
        destination=destination,
        number=number,
        body="Northwest Ohio Broadband support verification code: "
        + code
        + ". Expires in 5 minutes. Do not share this code. Reply STOP to opt out."
        if phone
        else "Your Northwest Ohio Broadband support verification code is "
        + code
        + ". It expires in 5 minutes. Do not share this code.",
    )


def process_verification(db):
    event = db.scalar(
        select(Event)
        .where(Event.kind == "verification_request", Event.processed_at.is_(None))
        .order_by(Event.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not event:
        return False
    c = db.scalar(
        select(Conversation)
        .where(Conversation.id == event.conversation_id)
        .with_for_update()
    )
    try:
        with db.begin_nested():
            issue_automatic(db, c, "web-verification:" + str(event.id))
    except (ValueError, OSError):
        # Same public acknowledgement and timing queue for matched/unmatched/suppressed records.
        engine.audit(db, c, "verification_request_review_required")
    event.processed_at = now()
    return True


def classify(message):
    value = message.casefold()
    if any(x in value for x in ["bill", "payment", "charge", "invoice"]):
        return "Billing"
    if any(x in value for x in ["person", "someone", "human", "technician"]):
        return "Human"
    if "outage" in value:
        return "Known outage"
    if any(x in value for x in ["wi-fi", "wifi"]):
        return "Wi-Fi problems"
    if any(x in value for x in ["slow", "crawling", "buffering"]):
        return "Slow speeds"
    if any(
        x in value
        for x in ["disconnect", "intermittent", "dropping", "cuts out", "cutting out"]
    ):
        return "Connection keeps dropping"
    return "No internet"


def answer_for(message):
    value = message.strip().casefold().rstrip(".!")
    return {
        "all devices": "all_devices",
        "all devices affected": "all_devices",
        "all": "all_devices",
        "one device": "one_device",
        "only one device": "one_device",
        "wired works": "wired_ok",
        "ethernet works": "wired_ok",
        "ethernet is also down": "wired_affected",
        "wired is down": "wired_affected",
        "lights checked": "lights_checked",
        "resolved": "resolved",
        "it works now": "resolved",
        "still unresolved": "unresolved",
        "not fixed": "unresolved",
    }.get(value, "not_answered")


def process_inbound(db):
    row, cfg = policy(db, authorized=True)
    if not cfg.sms_replies:
        return False
    # Only new signed events for the independently approved dedicated number are eligible.
    event = db.scalar(
        select(SMSWebhookEvent)
        .where(
            SMSWebhookEvent.kind.in_(["reply", "help", "start", "stop"]),
            SMSWebhookEvent.provider.in_({cfg.provider} | {r.provider for r in cfg.phone_routes if r.enabled}),
            SMSWebhookEvent.received_at >= row.authorized_at,
            ~SMSWebhookEvent.key.in_(select(SupportInbound.event_key)),
        )
        .order_by(SMSWebhookEvent.received_at, SMSWebhookEvent.key)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not event:
        return False
    data = (
        json.loads(unseal(settings.sms_callback_key_file, event.ciphertext))
        if event.ciphertext
        else {}
    )
    from .numbers import route as number_route
    active_route = number_route(cfg,event.provider,data.get("number"))
    if not active_route:
        db.add(SupportInbound(event_key=event.key, outcome="not_support_number"))
        return True
    cfg = cfg.model_copy(update={"provider":event.provider})
    # Atomic contact-scoped limits also cover unverified senders, not just verified chat messages.
    from app.signup.models import PublicBudget
    from sqlalchemy.dialects.postgresql import insert

    at = now()
    for width, limit in [(60, 6), (1800, 30)]:
        window = (
            at.replace(second=0, microsecond=0)
            if width == 60
            else at.replace(minute=(at.minute // 30) * 30, second=0, microsecond=0)
        )
        key = crypto.digest(
            "support_inbound_limit", event.contact_hash + ":" + str(width)
        )
        count = db.scalar(
            insert(PublicBudget)
            .values(key=key, window=window, count=1)
            .on_conflict_do_update(
                index_elements=[PublicBudget.key, PublicBudget.window],
                set_={"count": func.least(PublicBudget.count + 1, limit + 1)},
            )
            .returning(PublicBudget.count)
        )
        if count > limit:
            db.add(SupportInbound(event_key=event.key, outcome="rate_limited"))
            return True
    binding = db.scalar(
        select(SupportBinding)
        .where(
            SupportBinding.provider == cfg.provider,
            SupportBinding.number == data["number"],
            SupportBinding.contact_hash == event.contact_hash,
        )
        .with_for_update()
    )
    c = (
        db.scalar(
            select(Conversation)
            .where(Conversation.id == binding.conversation_id)
            .with_for_update()
        )
        if binding
        else None
    )
    if c and (utc(c.expires_at) <= now() or c.state == "closed"):
        c = None
    body = data.get("body", "").strip()
    if not c:
        # Share the web gateway admission lock/cap; SMS cannot bypass the session bound.
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(74002,1)")):
            return False
        active = db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.expires_at > now(), Conversation.state != "closed")
        )
        if active >= 100:
            db.add(
                SupportInbound(event_key=event.key, outcome="capacity_review_required")
            )
            return True
        holder = SimpleNamespace()
        crypto.initialize(holder, {"identity": {}, "history": []})
        c = Conversation(
            id=str(uuid4()),
            token_hash=crypto.digest("sms_session", secrets.token_urlsafe(32)),
            wrapped_key=holder.wrapped_key,
            pii_ciphertext=holder.pii_ciphertext,
            expires_at=now() + timedelta(minutes=30),
        )
        db.add(c)
        db.flush()
        if binding:
            binding.conversation_id = c.id
            binding.ciphertext = protected({"peer": data["peer"]})
        else:
            binding = SupportBinding(
                provider=cfg.provider,
                number=data["number"],
                contact_hash=event.contact_hash,
                conversation_id=c.id,
                ciphertext=protected({"peer": data["peer"]}),
            )
            db.add(binding)
    if active_route.purpose != "support":
        if not c.takeover:c.control_revision+=1
        c.takeover = True
        c.state = "human_requested"
    # STOP is enforced by the original gateway before this worker; never send a second STOP confirmation.
    response = None
    if event.kind in {"stop", "start"}:
        c.takeover = True
        c.control_revision += 1
        outcome = (
            "opt_out_recorded" if event.kind == "stop" else "consent_review_required"
        )
    elif peer_blocked(db, data["peer"]):
        outcome = "suppressed"
    elif event.kind == "help":
        provider = db.get(SMSProviderConfig, cfg.provider)
        if (
            provider.config.get("support_help_response", "provider_managed")
            == "noc_reviewed"
        ):
            response = (
                "Northwest Ohio Broadband support. "
                + cfg.support_contact
                + " Reply STOP to opt out. Verification is required for account-specific support."
            )
            outcome = "reviewed_help"
        else:
            outcome = "provider_help_review_required"
    elif re.fullmatch(r"LINK [A-F0-9]{16}", body.upper()):
        challenge = db.scalar(
            select(Event)
            .where(
                Event.kind == "channel_handoff",
                Event.digest == crypto.digest("support_handoff", body.upper()[5:]),
                Event.processed_at.is_(None),
                Event.created_at > now() - timedelta(minutes=3),
            )
            .with_for_update()
            .limit(1)
        )
        target = (
            db.scalar(
                select(Conversation)
                .where(Conversation.id == challenge.conversation_id)
                .with_for_update()
            )
            if challenge
            else None
        )
        account = (
            db.get(CustomerAccount, target.customer_id)
            if target and target.customer_id
            else None
        )
        if (
            target
            and target.verified_at
            and not db.scalar(select(SupportBinding.id).where(SupportBinding.conversation_id==target.id,SupportBinding.ciphertext!='',or_(SupportBinding.provider!=event.provider,SupportBinding.number!=data['number'])).limit(1))
            and utc(target.expires_at) > now()
            and target.state != "closed"
            and account
            and not account.source_deleted_at
            and account.phone == data["peer"]
            and utc(account.last_synced_at)
            > now()
            - timedelta(seconds=settings.customer_support_source_max_age_seconds)
        ):
            challenge.processed_at = now()
            if c.id != target.id:
                c.state = "closed"
                c.expires_at = now()
            c = target
            binding.conversation_id = c.id
            response = "Your verified support conversation is now linked to this registered telephone. How can we help?"
            outcome = "channel_linked"
        else:
            response = "This link was not accepted. Use your verified website session and currently registered telephone or contact the office."
            outcome = "handoff_rejected"
    elif body.upper().startswith("VERIFY ") and not c.verified_at:
        payload = crypto.unseal(c, c.pii_ciphertext)
        payload["identity"] = {
            "account_reference": body[7:].strip()[:120],
            "contact": data["peer"],
            "contact_method": "registered_phone",
        }
        c.pii_ciphertext = crypto.seal(c, payload)
        try:
            with db.begin_nested():
                issue_automatic(db, c, "sms-verification:" + event.key)
        except (ValueError, OSError):
            pass
        response = (
            "If the registered details can be verified, a code will be sent to the registered contact. Reply with the six-digit code. "
            + cfg.support_contact
        )
        outcome = "verification_requested"
    elif re.fullmatch(r"\d{6}", body) and not c.verified_at:
        supplied = crypto.digest("support_code", c.token_hash + ":" + body)
        accepted = db.scalar(
            text("SELECT public.noc_support_verify(:key,:code)"),
            {"key": c.token_hash, "code": supplied},
        )
        db.refresh(c)
        response = (
            "Verification accepted. How can we help?"
            if accepted
            else "Verification was not accepted. Contact the office or retry within the allowed attempts."
        )
        outcome = "verification_checked"
    elif not c.verified_at:
        response = (
            "Northwest Ohio Broadband support: reply VERIFY followed by your account reference to request verification through your registered number. "
            + cfg.support_contact
        )
        outcome = "verification_required"
    elif c.message_count >= 20 or c.verification_attempts >= 5:
        response = None
        outcome = "conversation_limit"
    else:
        from .contracts import Message

        topic = classify(body)
        is_human = topic == "Human"
        # SMS escalation uses a short-lived one-time challenge, never an unqualified YES.
        private = engine.operator_data(c)
        challenge = private.get("ticket_challenge")
        confirm = bool(
            challenge
            and body.upper() == "TICKET " + challenge["code"]
            and now().timestamp() < challenge["expires"]
        )
        if body.upper() == "TICKET":
            challenge = {
                "code": secrets.token_hex(3).upper(),
                "expires": now().timestamp() + 180,
            }
            private["ticket_challenge"] = challenge
            engine.save_operator(c, private)
            response = (
                "To confirm a trouble ticket for your verified service, reply TICKET "
                + challenge["code"]
                + ". This code expires in 3 minutes."
            )
        else:
            if confirm:
                private.pop("ticket_challenge", None)
                engine.save_operator(c, private)
            message = Message(
                request_key=uuid4(),
                topic="No internet" if is_human else topic,
                text=body[:1000],
                human=is_human or topic == "Billing",
                answer=answer_for(body),
                confirm_ticket=confirm,
                ticket_feedback="confirmed"
                if body.upper() == "CONFIRM RESOLUTION"
                else "unresolved"
                if body.upper() == "REOPEN TICKET"
                else "none",
            )
            # Same canonical engine event; no second support implementation.
            db.add(
                Event(
                    conversation_id=c.id,
                    request_key=event.key,
                    kind="message",
                    ciphertext=crypto.seal(c, message.model_dump(mode="json")),
                )
            )
            c.message_count += 1
            c.pending = True
        outcome = "message_retained"
    if active_route.purpose != "support" and not c.takeover:
        c.takeover=True;c.state="human_requested";c.control_revision+=1
    if response and active_route.purpose == "emergency":
        response = cfg.emergency_instructions + " " + response
    if response:
        enqueue(
            db,
            c,
            source_key="inbound:" + event.key,
            purpose="reply",
            provider=cfg.provider,
            destination=data["peer"],
            number=data["number"],
            body=response[:640],
        )
    db.add(SupportInbound(event_key=event.key, conversation_id=c.id, outcome=outcome))
    engine.audit(db, c, "sms_" + outcome)
    return True
