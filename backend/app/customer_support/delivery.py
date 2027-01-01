"""Bounded support consumer of canonical notification deliveries and attempts.

A session advisory lock serializes staff takeover with intent, recheck and I/O.
The global notification transaction lock is released before bounded network I/O.
Uncertain acceptance is quarantined, never sent again or switched to another provider.
"""

import json
import httpx
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import select, func, text, or_
from app.core.config import settings
from app.models.entities import User
from app.customers.models import CustomerAccount
from app.notifications import sms_service as sms
from app.notifications import email_service as email
from app.notifications.controls import require_processing
from app.notifications.models import (
    NotificationDelivery as Delivery,
    NotificationAttempt as Attempt,
    NotificationPlan as Plan,
    NotificationCredential,
)
from app.notifications.email_models import (
    EmailEnvelope,
    EmailProvider,
    EmailSuppression,
)
from app.notifications.sms_transport import NativeSMS, SMSFailure, segments
from app.notifications.email_transport import SendGrid, SMTP, EmailFailure
from app.notifications.secrets import unseal
from .models import Conversation, now
from .channel_models import SupportEnvelope, SupportBinding
from .channels import policy, unlock, content_hash, peer_blocked
from app.services.rf_analytics_queries import utc


@contextmanager
def conversation_guard(connection, identifier):
    # Transaction independent: intent must commit BEFORE I/O, while takeover is excluded.
    value = int.from_bytes(
        __import__("hashlib").sha256(identifier.encode()).digest()[:4],
        "big",
        signed=True,
    )
    global_locked = connection.scalar(text("SELECT pg_try_advisory_lock(74005,1)"))
    locked = global_locked and connection.scalar(
        text("SELECT pg_try_advisory_lock(74004,:key)"), {"key": value}
    )
    connection.commit()
    if not locked:
        if global_locked:
            connection.execute(text("SELECT pg_advisory_unlock(74005,1)"))
            connection.commit()
        raise ValueError("Conversation is busy; retry safely")
    try:
        yield
    finally:
        connection.execute(
            text("SELECT pg_advisory_unlock(74004,:key)"), {"key": value}
        )
        connection.execute(text("SELECT pg_advisory_unlock(74005,1)"))
        connection.commit()


def check(db, e, *, fixture=False, reserved=False):
    require_processing(db)
    row, cfg = policy(db, authorized=True)
    c = db.get(Conversation, e.conversation_id)
    data = unlock(e.ciphertext)
    actor = db.get(User, row.authorized_by)
    plan = db.get(Plan, db.get(Delivery, e.delivery_id).plan_id)
    if (
        not c
        or utc(c.expires_at) <= now()
        or utc(e.expires_at) <= now()
        or c.state == "closed"
        or e.policy_revision != row.revision
        or e.control_revision != c.control_revision
        or content_hash(data) != e.content_hash
        or plan.fingerprint != e.content_hash
        or plan.status != "approved"
        or not actor
        or not actor.is_active
        or actor.role != "admin"
    ):
        raise ValueError("Support authorization changed")
    if fixture:
        if not (
            e.simulated
            and settings.offline_mode
            and settings.app_env == "staging"
            and settings.synthetic_monitoring_enabled
        ):
            raise ValueError("Explicit isolated synthetic fixture required")
    elif e.simulated:
        raise ValueError("Simulated delivery cannot become live")
    sms_channel = e.provider in {"twilio", "telnyx"}
    p = db.get(sms.Provider if sms_channel else EmailProvider, e.provider)
    if not p or p.revision != e.provider_revision:
        raise ValueError("Provider configuration changed")
    from .numbers import route as number_route, scope as number_scope
    requested = db.get(User,data["requested_by"]) if data.get("requested_by") else None
    if e.purpose == "human" and (data.get("requested_by") or cfg.phone_routes):
        if not requested or not requested.is_active or requested.role not in {"admin","operator","technician"} or (requested.role == "technician" and c.assigned_to != requested.id) or not db.scalar(select(Conversation.id).where(Conversation.id==c.id,*number_scope(db,requested,Conversation))):
            raise ValueError("Staff number authorization changed")
    if sms_channel:
        if not cfg.sms_replies and e.purpose != "verification":
            raise ValueError("SMS replies disabled")
        if (
            not number_route(cfg,e.provider,data["number"])
            or data["number"] not in p.config.get("support_senders", [])
        ):
            raise ValueError("Dedicated support number not independently approved")
        if peer_blocked(db, data["destination"]):
            raise ValueError("Shared opt-out")
        if sms.native_contact_hash(data["destination"]) not in p.config.get(
            "recipient_hashes", []
        ):
            raise ValueError("Recipient not approved")
        if not fixture:
            sms.provider_ready(db, e.provider)
        price = p.config.get("price_per_segment_microunits")
        if type(price) is not int or price <= 0:
            raise ValueError("Reviewed pricing required")
        amount = segments(data["body"]) * price
        if amount <= 0:
            raise ValueError("Reviewed pricing required")
        sms.enforce_budget(db, p, 0 if reserved else amount, now())
        global_policy = sms.policy(db)
        for seconds, limit in [
            (60, global_policy.max_sms_per_minute),
            (3600, global_policy.max_sms_per_hour),
            (86400, global_policy.max_sms_per_day),
        ]:
            count = (
                db.scalar(
                    select(func.count(Attempt.id)).where(
                        Attempt.provider_name.is_not(None),
                        Attempt.created_at >= now() - timedelta(seconds=seconds),
                        Attempt.acceptance != "not_accepted",
                    )
                )
                or 0
            )
            if count + (0 if reserved else 1) > limit:
                raise ValueError("Global SMS frequency limit")
    else:
        if e.purpose != "verification":
            from .channels import email_followup_destination

            provider, destination = email_followup_destination(db, c)
            if (
                e.purpose != "human"
                or provider != e.provider
                or destination != data["destination"]
                or "support" not in p.config.get("purposes", [])
            ):
                raise ValueError(
                    "Explicit support email permission and reviewed human reply required"
                )
        if db.get(EmailSuppression, email.identity(data["destination"])):
            raise ValueError("Email suppression")
        if email.identity(data["destination"]) not in p.config.get(
            "recipient_hashes", []
        ):
            raise ValueError("Email recipient not approved")
        if not fixture:
            email.ready(db, e.provider)
        amount = p.config.get("estimated_cost_microunits")
        if amount is None:
            raise ValueError("Reviewed pricing required")
        month = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        for since, limit, countlimit in [
            (
                now() - timedelta(days=1),
                p.config.get("daily_budget_microunits", 0),
                p.config.get("daily_messages", 0),
            ),
            (
                month,
                p.config.get("monthly_budget_microunits", 0),
                p.config.get("monthly_messages", 0),
            ),
        ]:
            count, spent = db.execute(
                select(
                    func.count(Attempt.id),
                    func.coalesce(func.sum(Attempt.estimated_cost_microunits), 0),
                ).where(
                    Attempt.email_provider == e.provider,
                    Attempt.created_at >= since,
                    Attempt.acceptance != "not_accepted",
                )
            ).one()
            if (
                int(spent or 0) + (0 if reserved else amount) > limit
                or count + (0 if reserved else 1) > countlimit
            ):
                raise ValueError("Email spending or volume limit")
        recent = (
            db.scalar(
                select(func.count(Attempt.id)).where(
                    Attempt.email_provider == e.provider,
                    Attempt.created_at >= now() - timedelta(minutes=1),
                )
            )
            or 0
        )
        if recent + (0 if reserved else 1) > p.config.get("per_minute", 0):
            raise ValueError("Email rate limit")
    # OTP requires exact current registered destination; no replacements and no consent fabrication.
    if e.purpose == "verification":
        if (
            data.get("verification_hash") != c.code_hash
            or not cfg.automatic_verification
            or c.verified_at
            or c.verification_attempts >= 5
            or not c.code_hash
            or not c.code_expires_at
            or utc(c.code_expires_at) <= now()
        ):
            raise ValueError("Verification authorization expired")
        from .channels import registered

        _, _, destination, phone = registered(c, db)
        if destination != data["destination"] or phone != sms_channel:
            raise ValueError("Registered contact changed")
    elif c.verified_at:
        from app.customers.models import CustomerService

        account = db.get(CustomerAccount, c.customer_id) if c.customer_id else None
        service = db.get(CustomerService, c.service_id) if c.service_id else None
        if (
            not account
            or account.source_deleted_at
            or (account.phone if sms_channel else account.email) != data["destination"]
            or utc(account.last_synced_at)
            < now()
            - timedelta(seconds=settings.customer_support_source_max_age_seconds)
            or not service
            or service.source_deleted_at
            or service.customer_id != account.id
        ):
            raise ValueError("Registered service or support destination changed")
    if e.purpose == "human":
        if data.get("ticket_reference"):
            from .models import Ticket

            ticket = db.scalar(
                select(Ticket).where(
                    Ticket.reference == data["ticket_reference"],
                    Ticket.service_id == c.service_id,
                    Ticket.customer_id == c.customer_id,
                )
            )
            if not ticket or ticket.revision != data.get("ticket_revision"):
                raise ValueError(
                    "Ticket source changed; independently review follow-up again"
                )
        reviewer = (
            db.get(User, plan.evidence.get("reviewed_by"))
            if plan.evidence.get("reviewed_by")
            else None
        )
        if (
            not c.takeover
            or not c.verified_at
            or not reviewer
            or not reviewer.is_active
            or not (
                reviewer.role in {"admin", "operator"}
                or reviewer.role == "technician"
                and c.assigned_to == reviewer.id
            )
            or plan.evidence.get("review_fingerprint")
            != __import__("app.signup.crypto", fromlist=["digest"]).digest(
                "support_manual" if sms_channel else "support_manual_email",
                c.id + ":" + data["body"],
            )
        ):
            raise ValueError("Human ownership or exact-message approval changed")
    elif c.takeover:
        raise ValueError("Human takeover prevents automated replies")
    # Every unverified generic reply originates from a verified inbound request, not a staff-created peer.
    if e.purpose == "reply" and not c.verified_at:
        from .channel_models import SupportInbound

        key = e.source_key.removeprefix("inbound:")
        inbound = db.get(SupportInbound, key)
        if not inbound or inbound.conversation_id != c.id:
            raise ValueError("No authenticated inbound solicitation")
    return c, p, data, amount


def reserve(db, e, *, fixture=False):
    sms.lock(db)
    d = db.scalar(
        select(Delivery).where(Delivery.id == e.delivery_id).with_for_update()
    )
    if d.state not in {"queued", "retry"} or utc(d.next_attempt_at) > now():
        return None
    prior = db.scalar(
        select(Attempt.id)
        .where(Attempt.delivery_id == d.id, Attempt.acceptance != "not_accepted")
        .limit(1)
    )
    if prior:
        d.state = "reconciliation_required"
        return None
    try:
        c, p, data, amount = check(db, e, fixture=fixture)
    except (ValueError, OSError):
        d.state = "suppressed"
        d.last_error = "support_authorization_changed"
        return None
    cfg = policy(db)[1]
    day = now().replace(hour=0, minute=0, second=0, microsecond=0)
    for since, limit, personal in [
        (now() - timedelta(hours=1), cfg.global_hourly_messages, False),
        (day, cfg.daily_messages, False),
        (day.replace(day=1), cfg.monthly_messages, False),
        (day, cfg.per_customer_daily_messages, True),
    ]:
        statement = (
            select(func.count(Attempt.id))
            .join(SupportEnvelope, SupportEnvelope.delivery_id == Attempt.delivery_id)
            .where(Attempt.created_at >= since, Attempt.acceptance != "not_accepted")
        )
        if personal:
            statement = statement.join(
                Delivery, Delivery.id == Attempt.delivery_id
            ).join(Conversation, Conversation.id == SupportEnvelope.conversation_id)
            statement = statement.where(
                or_(
                    Conversation.customer_id == c.customer_id,
                    Delivery.recipient_key == d.recipient_key,
                )
                if c.customer_id
                else Delivery.recipient_key == d.recipient_key
            )
        if int(db.scalar(statement) or 0) >= limit:
            d.state = "suppressed"
            d.last_error = "support_usage_limit"
            return None
    if d.attempts >= 3:
        d.state = "dead_letter"
        return None
    d.attempts += 1
    d.state = "submitted"
    a = Attempt(
        delivery_id=d.id,
        attempt=d.attempts,
        outcome="intent_committed",
        acceptance="pending",
        claim_token=str(uuid4()),
        lease_expires_at=now() + timedelta(seconds=90),
        provider_name=e.provider if d.channel == "sms" else None,
        email_provider=e.provider if d.channel == "email" else None,
        destination_hash=sms.native_contact_hash(data["destination"])
        if d.channel == "sms"
        else email.identity(data["destination"]),
        content_hash=e.content_hash,
        config_revision=p.revision,
        estimated_cost_microunits=amount,
        currency="USD",
    )
    db.add(a)
    db.flush()
    if d.channel == "email":
        db.get(EmailEnvelope, d.id).correlation = a.claim_token.replace("-", "")
    return a.id


def run_one(factory, *, transports=None, smtp_factory=None, fixture=False):
    if fixture and transports is None and smtp_factory is None:
        raise ValueError("Explicit transport fixture required")
    with factory() as db:
        e = db.scalar(
            select(SupportEnvelope)
            .join(Delivery)
            .where(
                Delivery.state.in_(["queued", "retry"]),
                Delivery.next_attempt_at <= now(),
            )
            .order_by(Delivery.id)
            .limit(1)
        )
        if not e:
            return False
        did, cid = e.delivery_id, e.conversation_id
    # One provider request per worker; independent cross-process advisory lock plus row claim.
    with factory.kw["bind"].connect() as connection:
        with conversation_guard(connection, cid):
            with factory(bind=connection) as db:
                e = db.get(SupportEnvelope, did)
                ident = reserve(db, e, fixture=fixture)
                db.commit()
            if not ident:
                return True
            try:
                with factory(bind=connection) as db:
                    e = db.get(SupportEnvelope, did)
                    c, p, data, _ = check(db, e, fixture=fixture, reserved=True)
                    a = db.get(Attempt, ident)
                    if a.acceptance != "pending":
                        return True
                    if fixture:
                        if e.provider in {
                            "twilio",
                            "telnyx",
                            "sendgrid",
                        } and not isinstance(
                            (transports or {}).get(e.provider), httpx.MockTransport
                        ):
                            raise ValueError(
                                "Each selected HTTP provider requires an explicit offline mock"
                            )
                        if e.provider == "smtp" and not callable(smtp_factory):
                            raise ValueError(
                                "SMTP requires an explicit isolated fixture factory"
                            )
                    if e.provider in {"twilio", "telnyx"}:
                        provider = NativeSMS(
                            e.provider,
                            {**p.config, "sender": data["number"]},
                            sms.credentials(db, e.provider),
                            transport=(transports or {}).get(e.provider),
                            authorized=True,
                        )
                        request = ("sms", provider, data, a.claim_token)
                    else:
                        secret = json.loads(
                            unseal(
                                settings.notifications_vault_key_file,
                                db.get(
                                    NotificationCredential, "email.native." + e.provider
                                ).ciphertext,
                            )
                        )
                        provider = (
                            SendGrid(
                                p.config,
                                secret,
                                transport=(transports or {}).get(e.provider),
                            )
                            if e.provider == "sendgrid"
                            else SMTP(p.config, secret, factory=smtp_factory)
                        )
                        request = ("email", provider, data, a.claim_token)
                    db.commit()
                kind, provider, data, key = request
                if kind == "sms":
                    result = provider.submit(
                        destination=data["destination"], body=data["body"], key=key
                    )
                else:
                    import html

                    result = provider.send(
                        key="support-email:" + str(did),
                        destination=data["destination"],
                        correlation=key.replace("-", ""),
                        payload={
                            "subject": "Northwest Ohio Broadband customer support",
                            "text": data["body"],
                            "html": "<p>" + html.escape(data["body"]) + "</p>",
                        },
                    )
                failure = None
            except SMSFailure as exc:
                result = None
                failure = exc
            except EmailFailure as exc:
                result = None
                failure = exc
            except (ValueError, OSError, LookupError):
                # Final authorization failed before any network I/O.
                result = None
                failure = EmailFailure("recipient_rejected", acceptance="not_accepted")
            except Exception:
                # Unclassified errors cannot prove non-acceptance.
                result = None
                failure = EmailFailure()
            with factory(bind=connection) as db:
                a = db.get(Attempt, ident)
                d = db.get(Delivery, did)
                e = db.get(SupportEnvelope, did)
                if e.provider in {"twilio", "telnyx"}:
                    if isinstance(failure, EmailFailure):
                        failure = SMSFailure(
                            failure.code,
                            not_accepted=failure.acceptance == "not_accepted",
                        )
                    previous_submission = db.get(
                        sms.Provider, e.provider
                    ).last_submission_at
                    sms.finish(
                        db, ident, result=result, failure=failure, allow_failover=False
                    )
                    if (failure and failure.code == "opt_out") or (
                        result and result.opt_out
                    ):
                        db.execute(
                            text("SELECT public.noc_sms_enforce_opt_out(:phone,:at,:identity)"),
                            {"phone": unlock(e.ciphertext)["destination"], "at": now(), "identity": sms.native_contact_hash(unlock(e.ciphertext)["destination"])},
                        )
                else:
                    sms.lock(db)
                    if result:
                        a.acceptance = "accepted"
                        a.outcome = "accepted"
                        a.provider_message_id = result.message_id
                        if d.state == "submitted":
                            d.state = "accepted"
                        d.provider_receipt = result.message_id
                    elif a.acceptance != "accepted":
                        a.acceptance = failure.acceptance
                        a.outcome = failure.code
                        d.last_error = failure.code
                        d.state = (
                            "reconciliation_required"
                            if failure.acceptance != "not_accepted"
                            else (
                                "retry"
                                if failure.code == "rate_limited" and d.attempts < 3
                                else "dead_letter"
                            )
                        )
                        d.next_attempt_at = now() + timedelta(
                            seconds=failure.retry_after
                        )
                    a.updated_at = now()
                if e.simulated and result:
                    d.state = "simulated"
                    a.outcome = "simulated"
                    if e.provider in {"twilio", "telnyx"}:
                        row = db.get(sms.Provider, e.provider)
                        row.health = "simulated_submission"
                        row.last_submission_at = previous_submission
                db.commit()
    return True


def recover(db):
    """Process death after intent is always uncertain, even when no receipt exists."""
    rows = list(
        db.scalars(
            select(Attempt)
            .join(SupportEnvelope, SupportEnvelope.delivery_id == Attempt.delivery_id)
            .where(Attempt.acceptance == "pending", Attempt.lease_expires_at <= now())
            .with_for_update(skip_locked=True)
            .limit(20)
        )
    )
    for a in rows:
        a.acceptance = "unknown"
        a.outcome = "worker_interrupted"
        a.updated_at = now()
        d = db.get(Delivery, a.delivery_id)
        d.state = "reconciliation_required"
        d.last_error = "worker_interrupted"
    return len(rows)
