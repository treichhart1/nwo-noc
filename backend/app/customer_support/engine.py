"""One canonical conversation, existing ticket queue, no external account/network writes."""

import secrets, hmac, re
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4
from sqlalchemy import select, text, or_, func
from app.core.config import settings
from app.models.entities import AuditLog
from app.customers.models import CustomerAccount, CustomerService
from app.signup import crypto
from app.services.rf_analytics_queries import utc
from .models import Conversation, Ticket, Event, now
from .contracts import Message
from .diagnostics import collect
from .guidance import reply


def audit(db, c, action, actor=None):
    db.add(
        AuditLog(
            user_id=actor,
            action="support." + action,
            entity_type="support_conversation",
            entity_id=c.id,
            details={"state": c.state},
        )
    )


def operator_data(c):
    if not c.operator_wrapped_key:
        return {}
    return crypto.unseal(
        SimpleNamespace(wrapped_key=c.operator_wrapped_key), c.operator_ciphertext
    )


def save_operator(c, data):
    holder = SimpleNamespace()
    crypto.initialize(holder, data)
    c.operator_wrapped_key = holder.wrapped_key
    c.operator_ciphertext = holder.pii_ciphertext


def issue_code(db, c, service_id, method, actor):
    if c.code_issues >= 3 or c.verified_at or utc(c.expires_at) <= now():
        raise ValueError("Verification cannot be issued")
    claim = crypto.unseal(c, c.pii_ciphertext)["identity"]
    account = db.scalar(
        select(CustomerAccount).where(
            CustomerAccount.external_id == claim["account_reference"],
            CustomerAccount.source_deleted_at.is_(None),
        )
    )
    service = db.get(CustomerService, service_id)
    if (
        not account
        or not service
        or service.customer_id != account.id
        or service.source_deleted_at
        or utc(account.last_synced_at)
        < now() - timedelta(seconds=settings.customer_support_source_max_age_seconds)
    ):
        raise ValueError("Registered source record requires review")
    supplied = claim["contact"]
    registered = account.phone if method == "registered_phone" else account.email
    if method != claim["contact_method"] or not registered:
        raise ValueError("Registered source record requires review")
    normal = (
        lambda s: re.sub(r"\D", "", s)[-10:]
        if method == "registered_phone"
        else s.strip().casefold()
    )
    if not hmac.compare_digest(normal(supplied), normal(registered)):
        raise ValueError("Registered source record requires review")
    code = str(secrets.randbelow(1000000)).zfill(6)
    c.customer_id = account.id
    c.service_id = service.id
    c.code_hash = crypto.digest("support_code", c.token_hash + ":" + code)
    c.code_expires_at = now() + timedelta(minutes=5)
    c.code_issues += 1
    audit(db, c, "code_issued_registered_channel", actor)
    db.flush()
    return code


def ticket(db, c, message, snapshot, private):
    if not message.confirm_ticket:
        return None
    # Serialize different conversations for the same service, not just one browser session.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(74003,:service)"),
            {"service": c.service_id},
        )
    existing = db.scalar(
        select(Ticket)
        .where(Ticket.service_id == c.service_id, Ticket.closed_at.is_(None))
        .order_by(Ticket.created_at)
        .with_for_update()
        .limit(1)
    )
    if existing:
        c.ticket_reference = existing.reference
        return existing.reference
    reference = "NWO-" + uuid4().hex[:16].upper()
    transcript = crypto.unseal(c, c.pii_ciphertext).get("history", [])
    completed = [
        {"topic": item.get("topic"), "answer": item["answer"], "at": item.get("at")}
        for item in transcript
        if item.get("role") == "customer"
        and item.get("answer") not in {None, "not_answered"}
    ]
    if message.answer != "not_answered":
        completed.append(
            {"topic": message.topic, "answer": message.answer, "at": now().isoformat()}
        )
    payload = {
        "issue": message.topic,
        "troubleshooting_steps_reported": completed,
        "conversation_summary": "Verified customer requested staff review for "
        + message.topic
        + "; customer-reported steps are retained, not independently proven.",
        "notes": message.text,
        "troubleshooting": "attempted",
        "conversation_id": c.id,
        "verified_customer_id": c.customer_id,
        "service_id": c.service_id,
        "diagnostics": private,
        "conversation": transcript[:40],
        "outage_association": private.get("incident_id"),
        "suggested_priority": "normal",
        "phone": "",
        "address": "",
    }
    holder = SimpleNamespace()
    crypto.initialize(holder, payload)
    row = Ticket(
        submission_key=str(uuid4()),
        digest=crypto.digest("support_ticket", c.id),
        reference=reference,
        wrapped_key=holder.wrapped_key,
        pii_ciphertext=holder.pii_ciphertext,
        customer_id=c.customer_id,
        service_id=c.service_id,
        assigned_to=c.assigned_to,
        priority="normal",
        status="open",
    )
    db.add(row)
    db.flush()
    c.ticket_reference = reference
    audit(db, c, "ticket_confirmed")
    return reference


def process_one(db, *, provider=None, language_provider=None):
    at = now()
    c = db.scalar(
        select(Conversation)
        .where(
            Conversation.verified_at.is_not(None),
            Conversation.expires_at > at,
            Conversation.state != "closed",
            or_(
                Conversation.pending.is_(True),
                Conversation.diagnosed_at.is_(None),
                Conversation.diagnosed_at < at - timedelta(seconds=60),
            ),
        )
        .order_by(
            Conversation.pending.desc(),
            Conversation.diagnosed_at.asc().nullsfirst(),
            Conversation.id,
        )
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not c:
        return False
    try:
        with db.begin_nested():
            return process_locked(
                db, c, at, provider=provider, language_provider=language_provider
            )
    except (ValueError, OSError):
        # Preserve encrypted input as quarantined evidence; do not poison other sessions.
        c.pending = False
        c.state = "human_required"
        c.diagnosed_at = at
        c.public_snapshot = {
            "at": at.isoformat(),
            "evidence_status": "unavailable",
            "known_outage": None,
        }
        event = db.scalar(
            select(Event)
            .where(Event.conversation_id == c.id, Event.processed_at.is_(None))
            .order_by(Event.id)
            .limit(1)
        )
        if event:
            event.processed_at = at
        db.add(
            Event(
                conversation_id=c.id,
                request_key=str(uuid4()),
                kind="processing_quarantined",
                processed_at=at,
            )
        )
        audit(db, c, "processing_quarantined")
        return True


def process_locked(db, c, at, *, provider=None, language_provider=None):
    safe, private = collect(db, c.customer_id, c.service_id, at=at)
    c.diagnosed_at = at
    c.public_snapshot = safe
    previous = operator_data(c)
    save_operator(c, previous | {"diagnostics": private})
    event = db.scalar(
        select(Event)
        .where(
            Event.conversation_id == c.id,
            Event.kind == "message",
            Event.processed_at.is_(None),
        )
        .order_by(Event.id)
        .limit(1)
    )
    if event:
        body = Message.model_validate(crypto.unseal(c, event.ciphertext))
        history = crypto.unseal(c, c.pii_ciphertext)
        allowed = False
        from .availability import ai_window_allowed
        from .channel_models import SupportInbound
        inbound_event = db.get(SupportInbound, event.request_key)
        ai_available = ai_window_allowed(db, at, sms=bool(inbound_event))
        if (
            settings.customer_support_ai_enabled
            and ai_available
            and settings.customer_support_ai_provider == "local_ollama"
            and not c.takeover
            and not body.human
            and c.state not in {"human_requested", "human_required"}
        ):
            # Global per-day reservations reuse the existing public budget table.
            from sqlalchemy.dialects.postgresql import insert
            from app.signup.models import PublicBudget

            day = at.replace(hour=0, minute=0, second=0, microsecond=0)
            key = crypto.digest("support_ai_day", day.isoformat())
            if db.get_bind().dialect.name == "postgresql":
                count = db.scalar(
                    insert(PublicBudget)
                    .values(key=key, window=day, count=1)
                    .on_conflict_do_update(
                        index_elements=[PublicBudget.key, PublicBudget.window],
                        set_={
                            "count": func.least(
                                PublicBudget.count + 1,
                                settings.customer_support_ai_daily_calls + 1,
                            )
                        },
                    )
                    .returning(PublicBudget.count)
                )
                allowed = count <= settings.customer_support_ai_daily_calls
        answer = reply(body, safe, provider=provider, ai_allowed=allowed)
        if body.ticket_feedback != "none":
            from .workspace import customer_feedback
            answer = {"text": customer_feedback(db, c, body) if private.get("source_status") != "unavailable" else "Your service association needs staff review before ticket feedback can be linked.", "step": "ticket_feedback", "ai_status": "disabled"}
        from .natural import rewrite

        if (
            not c.takeover
            and not body.human
            and not body.confirm_ticket
            and body.ticket_feedback == "none"
            and ai_available
            and c.state not in {"human_requested", "human_required"}
        ):
            answer = rewrite(db, answer, provider=language_provider)
        if c.takeover:
            answer = {
                "text": "A human support team member has taken over. Your message is retained for review.",
                "step": "human",
                "ai_status": "disabled",
            }
        if body.confirm_ticket:
            if private.get("source_status") == "unavailable":
                answer = {
                    "text": "Your current service association needs staff review before a verified ticket can be linked. Please contact the office.",
                    "step": "human",
                    "ai_status": "disabled",
                }
            else:
                ref = ticket(db, c, body, safe, private)
                answer = {
                    "text": "Your confirmed trouble ticket is "
                    + ref
                    + ". Staff will review it; no restoration time is promised.",
                    "step": "ticket_confirmed",
                    "ai_status": "disabled",
                }
        from .availability import apply_availability
        answer = apply_availability(db, c, answer, at)
        history.setdefault("history", []).extend(
            [
                {
                    "role": "customer",
                    "text": body.text,
                    "topic": body.topic,
                    "answer": body.answer,
                    "at": at.isoformat(),
                },
                {"role": "assistant", "at": at.isoformat(), **answer},
            ]
        )
        c.pii_ciphertext = crypto.seal(c, history)
        # Reply only to the authenticated channel of this event; web events never authorize SMS.
        from .channel_models import SupportInbound, SupportBinding

        inbound = inbound_event
        if inbound and not c.takeover:
            from .channels import policy, enqueue, unlock
            from zoneinfo import ZoneInfo

            cfg = policy(db)[1]
            local = at.astimezone(ZoneInfo(cfg.timezone))
            after_hours = not (
                local.weekday() < 5
                and cfg.business_start_hour <= local.hour < cfg.business_end_hour
            )
            if answer.get("step") in {"ticket_confirmed", "known_outage"}:
                answer = {**answer, "text": answer["text"] + " " + cfg.support_contact}
                history["history"][-1] = {
                    "role": "assistant",
                    "at": at.isoformat(),
                    **answer,
                }
                c.pii_ciphertext = crypto.seal(c, history)
            elif (after_hours and cfg.after_hours == "human_review") or c.state in {
                "human_requested",
                "human_required",
            }:
                answer = {
                    "text": "Your message is retained for staff review. No response or restoration time is promised. "
                    + cfg.support_contact,
                    "step": "human",
                    "ai_status": "disabled",
                }
                history["history"][-1] = {
                    "role": "assistant",
                    "at": at.isoformat(),
                    **answer,
                }
                c.pii_ciphertext = crypto.seal(c, history)
            binding = db.scalar(
                select(SupportBinding).where(SupportBinding.conversation_id == c.id)
            )
            if binding:
                enqueue(
                    db,
                    c,
                    source_key="engine:" + str(event.id),
                    purpose="reply",
                    provider=binding.provider,
                    destination=unlock(binding.ciphertext)["peer"],
                    number=binding.number,
                    body=answer["text"][:640],
                )
        event.processed_at = at
        if c.state == "human_required":
            c.state = "human_required"
        elif body.human or c.takeover or c.state == "human_requested":
            c.state = "human_requested"
        else:
            c.state = "ticket_open" if c.ticket_reference else "verified"
        audit(db, c, "message_processed")
    db.flush()
    c.pending = bool(
        db.scalar(
            select(Event.id)
            .where(
                Event.conversation_id == c.id,
                Event.kind == "message",
                Event.processed_at.is_(None),
            )
            .limit(1)
        )
    )
    return True
