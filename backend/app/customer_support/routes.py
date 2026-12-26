"""Operator access to the customer support queue."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from app.core.database import get_db
from app.customers.routes import customer_operator
from app.signup.crypto import unseal

router = APIRouter(
    prefix="/api/customer-support",
)


@router.get("/tickets")
def tickets(
    offset: int = Query(0, ge=0, le=10000),
    db=Depends(get_db),
    user=Depends(customer_operator),
):
    from .models import Ticket
    from .numbers import ticket_scope as number_ticket_scope
    rows = db.execute(select(Ticket.reference,Ticket.created_at,Ticket.wrapped_key,Ticket.pii_ciphertext).where(Ticket.closed_at.is_(None),*number_ticket_scope(db,user,Ticket)).order_by(Ticket.created_at.desc(),Ticket.reference).limit(51).offset(offset)).all()
    try:
        items = [
            {
                "reference": row.reference,
                "created_at": row.created_at,
                **unseal(row, row.pii_ciphertext),
            }
            for row in rows[:50]
        ]
    except (ValueError, OSError):
        raise HTTPException(503, "Ticket records cannot be unlocked.") from None
    return {"items": items, "next_offset": offset + 50 if len(rows) > 50 else None}


@router.post("/tickets/{reference}/close")
def close(reference: str, db=Depends(get_db), user=Depends(customer_operator)):
    from . import workspace

    row = workspace.scope(db, reference, user, lock=True)
    if row.closed_at:
        return {"closed_at": row.closed_at}
    workspace.review(
        db,
        row,
        workspace.Review(
            revision=row.revision,
            status="closed",
            priority=row.priority,
            assigned_to=row.assigned_to,
            note="Operator reviewed closure through the preserved ticket API",
            resolution_category="administrative",
        ),
        user,
    )
    db.commit()
    return {"closed_at": row.closed_at}


# Conversations reuse canonical tickets and assignment scope.
from datetime import timedelta
from uuid import uuid4, UUID
from typing import Literal, Annotated
from fastapi import Response, Header
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, or_
from app.api.deps import current_user, require_admin
from app.models.entities import User
from .models import Conversation, Event, InboxState, now
from . import engine
from app.signup import crypto


class VerificationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: int = Field(gt=0)
    method: Literal["registered_phone", "registered_email"]
    registered_channel_attested: Literal[True]


class UpdateConversation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    assigned_to: int | None = None
    takeover: bool = True
    state: Literal["verified", "human_requested", "closed"] = "human_requested"
    resolution_note: str = Field(default="", max_length=2000)


class HumanReply(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)
    send_sms: bool = False
    send_email: bool = False
    review_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


def scoped(db, ident, user, *, lock=False):
    from .numbers import scope as number_scope
    statement = select(Conversation).where(Conversation.id == ident, *number_scope(db,user,Conversation))
    if lock:
        # Same namespace as delivery's session lock: staff takeover cannot race provider I/O.
        import hashlib

        value = int.from_bytes(
            hashlib.sha256(ident.encode()).digest()[:4], "big", signed=True
        )
        if not db.scalar(
            text("SELECT pg_try_advisory_xact_lock(74004,:key)"), {"key": value}
        ):
            raise HTTPException(
                409, "Conversation delivery is in progress; retry takeover"
            )
        statement = statement.with_for_update()
    row = db.scalar(statement)
    if not row or (
        user.role not in {"admin", "operator"}
        and not (user.role == "technician" and row.assigned_to == user.id)
    ):
        raise HTTPException(404, "Conversation unavailable")
    return row


def view(c, user):
    payload = crypto.unseal(c, c.pii_ciphertext) if c.wrapped_key else {}
    return {
        "id": c.id,
        "created_at": c.created_at,
        "expires_at": c.expires_at,
        "verified": bool(c.verified_at and c.wrapped_key),
        "verification_attempts": c.verification_attempts,
        "pending": c.pending,
        "state": c.state,
        "assigned_to": c.assigned_to,
        "takeover": c.takeover,
        "ticket_reference": c.ticket_reference,
        "snapshot": c.public_snapshot,
        "history": payload.get("history", []),
        "can_issue_verification": user.role == "admin",
        "identity_claim": payload.get("identity")
        if user.role in {"admin", "operator"}
        else None,
        "operator": engine.operator_data(c),
    }


@router.get("/conversations")
def conversations(
    response: Response,
    offset: int = Query(0, ge=0, le=10000),
    db=Depends(get_db),
    user=Depends(current_user),
    search: Annotated[str, Query(max_length=80)] = "",
    state: Annotated[str, Query(max_length=40)] = "",
    starred: bool = False,
    unread: bool = False,
):
    response.headers["Cache-Control"] = "no-store"
    if user.role not in {"admin", "operator", "technician"}:
        raise HTTPException(403, "Support staff access required")
    unread_count = (select(func.count(Event.id)).where(Event.conversation_id == Conversation.id, Event.kind == 'message', Event.id > func.coalesce(InboxState.read_through, 0)).correlate(Conversation, InboxState).scalar_subquery())
    latest = (select(func.max(Event.id)).where(Event.conversation_id == Conversation.id, Event.kind == 'message', Event.processed_at.is_not(None)).correlate(Conversation).scalar_subquery())
    from .numbers import scope as number_scope
    q = select(Conversation, unread_count.label('unread_count'), func.coalesce(InboxState.starred, False).label('starred'), latest.label('latest_message_id')).outerjoin(InboxState, (InboxState.conversation_id == Conversation.id) & (InboxState.user_id == user.id))
    q = q.where(*number_scope(db,user,Conversation))
    if search.strip():
        q = q.where(or_(Conversation.id.icontains(search.strip(), autoescape=True), Conversation.ticket_reference.icontains(search.strip(), autoescape=True)))
    if state:
        q = q.where(Conversation.state == state)
    if starred:
        q = q.where(InboxState.starred.is_(True))
    if unread:
        q = q.where(unread_count > 0)
    if user.role == "technician":
        q = q.where(Conversation.assigned_to == user.id)
    results = list(
        db.execute(
            q.order_by(Conversation.created_at.desc(), Conversation.id)
            .offset(offset)
            .limit(51)
        )
    )
    rows = [r[0] for r in results]
    return {
        "items": [
            {
                "id": c.id,
                "unread_count": count, "starred": star, "latest_message_id": last,
                "verified": bool(c.verified_at),
                "state": c.state,
                "pending": c.pending,
                "assigned_to": c.assigned_to,
                "takeover": c.takeover,
                "ticket_reference": c.ticket_reference,
                "attempts": c.verification_attempts,
                "created_at": c.created_at,
            }
            for c, count, star, last in results[:50]
        ],
        "next_offset": offset + 50 if len(rows) > 50 else None,
        "activity": {
            "scope": "Visible assigned page only"
            if user.role == "technician"
            else "Visible page only",
            "verification_attempts": sum(c.verification_attempts for c in rows[:50]),
            "pending_requests": sum(bool(c.pending) for c in rows[:50]),
            "quarantined_conversations": sum(
                c.state == "human_required" for c in rows[:50]
            ),
            "message_requests": sum(c.message_count for c in rows[:50]),
        },
    }


@router.get("/conversations/{ident}")
def detail(
    ident: str, response: Response, db=Depends(get_db), user=Depends(current_user)
):
    response.headers["Cache-Control"] = "no-store"
    c = scoped(db, ident, user)
    value = view(c, user)
    reader = db.get(InboxState, (c.id, user.id))
    value['starred'] = bool(reader and reader.starred)
    value['latest_message_id'] = db.scalar(select(func.max(Event.id)).where(Event.conversation_id == c.id, Event.kind == 'message', Event.processed_at.is_not(None)))
    value["channels"] = [
        {
            "provider": r.provider,
            "number": r.number,
            "suppressed": channels.peer_blocked(
                db, channels.unlock(r.ciphertext)["peer"]
            ),
        }
        for r in db.scalars(
            select(SupportBinding).where(
                SupportBinding.conversation_id == c.id,
                SupportBinding.ciphertext != "",
            )
        )
    ]
    return value


class InboxUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    starred: bool | None = None
    read_through: int | None = Field(default=None, ge=0)


@router.patch('/conversations/{ident}/inbox')
def update_inbox(ident: str, body: InboxUpdate, db=Depends(get_db), user=Depends(current_user)):
    c = scoped(db, ident, user, lock=True)
    if body.read_through:
        event = db.get(Event, body.read_through)
        if not event or event.conversation_id != c.id or event.kind != 'message' or event.processed_at is None:
            raise HTTPException(422, 'Read cursor must identify a processed customer request in this conversation')
    row = db.get(InboxState, (c.id, user.id))
    if row is None:
        row = InboxState(conversation_id=c.id, user_id=user.id, read_through=0, starred=False)
        db.add(row)
    if body.starred is not None:
        row.starred = body.starred
    if body.read_through is not None:
        row.read_through = max(row.read_through, body.read_through)
    db.commit()
    return {'starred': row.starred, 'read_through': row.read_through}


class InternalNote(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)
    request_key: UUID


@router.post('/conversations/{ident}/notes')
def internal_note(ident: str, body: InternalNote, db=Depends(get_db), user=Depends(current_user)):
    c = scoped(db, ident, user, lock=True)
    key = 'note:' + str(body.request_key)
    prior = db.scalar(select(Event).where(Event.conversation_id == c.id, Event.request_key == key))
    digest = crypto.digest('support_internal_note', body.text)
    if prior:
        if prior.digest != digest:
            raise HTTPException(409, 'Note request already used for different content')
        return {'recorded': True}
    data = engine.operator_data(c)
    notes = data.setdefault('internal_notes', [])
    if len(notes) >= 200:
        raise HTTPException(409, 'Conversation note limit reached; use the canonical ticket workspace')
    notes.append({'text': body.text, 'actor': user.id, 'at': now().isoformat()})
    engine.save_operator(c, data)
    db.add(Event(conversation_id=c.id, request_key=key, kind='staff_note', digest=digest, processed_at=now()))
    engine.audit(db, c, 'internal_note_recorded', user.id)
    db.commit()
    return {'recorded': True}


@router.post("/conversations/{ident}/verification")
def verification_issue(
    ident: str,
    body: VerificationIssue,
    response: Response,
    db=Depends(get_db),
    user=Depends(require_admin),
):
    response.headers["Cache-Control"] = "no-store"
    c = scoped(db, ident, user, lock=True)
    try:
        code = engine.issue_code(db, c, body.service_id, body.method, user.id)
    except ValueError:
        raise HTTPException(
            409, "Registered identity/service requires staff review"
        ) from None
    db.commit()
    return {
        "one_time_code": code,
        "expires_in_seconds": 300,
        "delivery": "Administrator must deliver through the independently verified registered contact. Never log this code.",
    }


@router.patch("/conversations/{ident}")
def update_conversation(
    ident: str, body: UpdateConversation, db=Depends(get_db), user=Depends(current_user)
):
    c = scoped(db, ident, user, lock=True)
    if not body.takeover:
        from .numbers import destination, route
        cfg=channels.policy(db)[1]
        bindings=list(db.scalars(select(SupportBinding).where(SupportBinding.conversation_id==c.id,SupportBinding.ciphertext!='').limit(2)))
        if bindings:
            try:
                provider,number=destination(db,c,cfg)
                rule=route(cfg,provider,number)
                if not rule or rule.purpose!='support':raise ValueError()
            except ValueError:raise HTTPException(409,'This business number requires human handling') from None
    if user.role == "technician" and body.assigned_to != c.assigned_to:
        raise HTTPException(403, "Assignment requires operator approval")
    if body.assigned_to:
        assignee = db.get(User, body.assigned_to)
        if (
            not assignee
            or not assignee.is_active
            or assignee.role not in {"admin", "operator", "technician"}
        ):
            raise HTTPException(422, "Invalid support assignment")
    c.control_revision += 1
    c.assigned_to = body.assigned_to
    c.takeover = body.takeover
    if c.ticket_reference:
        from .models import Ticket

        linked = db.scalar(
            select(Ticket)
            .where(Ticket.reference == c.ticket_reference)
            .with_for_update()
        )
        if linked:
            linked.assigned_to = body.assigned_to
    from app.services.rf_analytics_queries import utc

    if body.state == "verified" and (not c.verified_at or utc(c.expires_at) <= now()):
        raise HTTPException(409, "Identity verification cannot be bypassed")
    c.state = body.state
    if body.state == "closed":
        c.expires_at = now()
        c.code_hash = None
    data = engine.operator_data(c)
    data.setdefault("resolution_notes", []).append(
        {"text": body.resolution_note, "actor": user.id, "at": now().isoformat()}
    )
    engine.save_operator(c, data)
    db.add(
        Event(
            conversation_id=c.id,
            request_key=str(uuid4()),
            kind="staff_update",
            processed_at=now(),
        )
    )
    engine.audit(db, c, "staff_update", user.id)
    db.commit()
    return {"state": c.state}


@router.post("/conversations/{ident}/reply")
def human_reply(
    ident: str, body: HumanReply, db=Depends(get_db), user=Depends(current_user)
):
    c = scoped(db, ident, user, lock=True)
    from app.services.rf_analytics_queries import utc

    if (
        not c.takeover
        or not c.verified_at
        or c.state == "closed"
        or utc(c.expires_at) <= now()
    ):
        raise HTTPException(
            409, "Verified active conversation and human takeover required"
        )
    if body.send_sms and body.send_email:
        raise HTTPException(422, "Review one independent delivery channel at a time")
    if body.send_sms or body.send_email:
        from .natural import approved_text

        try:
            approved_text(body.text)
        except ValueError:
            raise HTTPException(422, "Unsafe SMS text") from None
        from .channel_models import SupportBinding
        from .channels import enqueue, unlock

        binding = db.scalar(
            select(SupportBinding).where(SupportBinding.conversation_id == c.id)
        )
        expected = crypto.digest(
            "support_manual_email" if body.send_email else "support_manual",
            c.id + ":" + body.text,
        )
        if (
            (body.send_sms and not binding)
            or body.review_fingerprint != expected
            or len(body.text) > 640
        ):
            raise HTTPException(
                409, "Exact message preview and independent channel approval required"
            )
        if body.send_email:
            try:
                provider, destination = channels.email_followup_destination(db, c)
            except ValueError:
                raise HTTPException(
                    409, "Verified support email permission unavailable"
                ) from None
        else:
            from .numbers import destination as number_destination
            try:
                provider, number = number_destination(db,c,channels.policy(db)[1])
            except ValueError:raise HTTPException(409,'Unambiguous active number association required') from None
            binding=db.scalar(select(SupportBinding).where(SupportBinding.conversation_id==c.id,SupportBinding.provider==provider,SupportBinding.number==number))
            destination = unlock(binding.ciphertext)["peer"]
        try:
            did = enqueue(
                db,
                c,
                source_key="staff:" + str(uuid4()),
                purpose="human",
                requested_by=user.id,
                provider=provider,
                destination=destination,
                number=binding.number if body.send_sms else None,
                body=body.text,
            )
        except (ValueError, OSError):
            raise HTTPException(
                409,
                "Support delivery authorization or source is unavailable; review configuration before retrying",
            ) from None
        from app.notifications.models import NotificationPlan

        plan = db.get(NotificationPlan, db.get(NotificationDelivery, did).plan_id)
        plan.evidence = {
            **plan.evidence,
            "reviewed_by": user.id,
            "review_fingerprint": expected,
        }
    data = crypto.unseal(c, c.pii_ciphertext)
    if len(data.get("history", [])) >= 60:
        raise HTTPException(409, "Conversation limit reached; use the ticket workflow")
    data.setdefault("history", []).append(
        {"role": "staff", "text": body.text, "at": now().isoformat()}
    )
    c.pii_ciphertext = crypto.seal(c, data)
    if c.ticket_reference:
        from .models import Ticket
        from sqlalchemy import update

        db.execute(
            update(Ticket)
            .where(
                Ticket.reference == c.ticket_reference,
                Ticket.service_id == c.service_id,
                Ticket.first_response_at.is_(None),
            )
            .values(first_response_at=now())
        )
    engine.audit(db, c, "human_reply", user.id)
    db.commit()
    return {"status": "recorded"}


class TicketReview(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["open", "assigned", "in_progress", "resolved", "closed"]
    priority: Literal["low", "normal", "high"] = "normal"
    reason: str = Field(min_length=10, max_length=1000)


@router.patch("/conversations/{ident}/ticket")
def review_ticket(
    ident: str, body: TicketReview, db=Depends(get_db), user=Depends(current_user)
):
    from .models import Ticket

    c = scoped(db, ident, user, lock=True)
    if not c.ticket_reference:
        raise HTTPException(404, "Ticket unavailable")
    if (body.priority == "high" and user.role != "admin") or (
        body.status == "closed" and user.role == "technician"
    ):
        raise HTTPException(403, "Administrator/operator review required")
    row = db.scalar(
        select(Ticket)
        .where(
            Ticket.reference == c.ticket_reference, Ticket.service_id == c.service_id
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Ticket unavailable")
    if row.closed_at:
        raise HTTPException(409, "Closed ticket history is immutable")
    from . import workspace

    workspace.review(
        db,
        row,
        workspace.Review(
            revision=row.revision,
            status=body.status,
            priority=body.priority,
            assigned_to=row.assigned_to,
            note=body.reason,
            resolution_category="administrative"
            if body.status in {"resolved", "closed"}
            else None,
        ),
        user,
    )
    engine.audit(db, c, "ticket_reviewed", user.id)
    db.commit()
    return {"status": row.status, "priority": row.priority}


@router.post("/conversations/{ident}/redact")
def redact(ident: str, db=Depends(get_db), user=Depends(require_admin)):
    from .models import Ticket

    c = scoped(db, ident, user, lock=True)
    ticket = (
        db.scalar(
            select(Ticket)
            .where(Ticket.reference == c.ticket_reference)
            .with_for_update()
        )
        if c.ticket_reference
        else None
    )
    if c.state != "closed" or (ticket and ticket.closed_at is None):
        raise HTTPException(
            409,
            "Close conversation and linked ticket before approved retention redaction",
        )
    if ticket:
        ticket.wrapped_key = ""
        ticket.pii_ciphertext = ""
    c.wrapped_key = ""
    c.pii_ciphertext = ""
    c.operator_wrapped_key = None
    c.operator_ciphertext = None
    c.customer_id = None
    c.service_id = None
    c.code_hash = None
    for event in db.scalars(select(Event).where(Event.conversation_id == c.id)):
        event.ciphertext = None
    from .channel_models import SupportInbound
    from app.notifications.email_models import EmailEnvelope
    from app.notifications.sms_models import SMSWebhookEvent

    for binding in db.scalars(
        select(SupportBinding).where(SupportBinding.conversation_id == c.id)
    ):
        binding.ciphertext = ""
    for envelope in db.scalars(
        select(SupportEnvelope).where(SupportEnvelope.conversation_id == c.id)
    ):
        envelope.ciphertext = ""
        email = db.get(EmailEnvelope, envelope.delivery_id)
        if email:
            email.ciphertext = ""
    for inbound in db.scalars(
        select(SupportInbound).where(SupportInbound.conversation_id == c.id)
    ):
        source = db.get(SMSWebhookEvent, inbound.event_key)
        if source:
            source.ciphertext = None
    engine.audit(db, c, "retention_redacted", user.id)
    db.commit()
    return {"status": "redacted", "audit_metadata_retained": True}


@router.get("/conversations/{ident}/ticket")
def ticket_detail(
    ident: str, response: Response, db=Depends(get_db), user=Depends(current_user)
):
    from .models import Ticket

    response.headers["Cache-Control"] = "no-store"
    c = scoped(db, ident, user)
    row = (
        db.scalar(
            select(Ticket).where(
                Ticket.reference == c.ticket_reference,
                Ticket.service_id == c.service_id,
            )
        )
        if c.ticket_reference
        else None
    )
    if not row:
        raise HTTPException(404, "Ticket unavailable")
    data = crypto.unseal(row, row.pii_ciphertext)
    return {
        "reference": row.reference,
        "status": row.status,
        "priority": row.priority,
        "assigned_to": row.assigned_to,
        "closed_at": row.closed_at,
        "history": data.get("staff_history", []),
    }


@router.post("/conversations/{ident}/sms-preview")
def sms_preview(
    ident: str, body: HumanReply, db=Depends(get_db), user=Depends(current_user)
):
    c = scoped(db, ident, user)
    if not c.takeover or not c.verified_at or len(body.text) > 640:
        raise HTTPException(409, "Verified human takeover and bounded SMS required")
    return {
        "text": body.text,
        "fingerprint": crypto.digest("support_manual", c.id + ":" + body.text),
        "submission": False,
    }


@router.post("/conversations/{ident}/email-preview")
def email_preview(
    ident: str, body: HumanReply, db=Depends(get_db), user=Depends(current_user)
):
    result = sms_preview(ident, body, db, user)
    c = scoped(db, ident, user)
    try:
        channels.email_followup_destination(db, c)
    except ValueError:
        raise HTTPException(
            409, "Separate verified support email permission required before preview"
        ) from None
    return {
        **result,
        "channel": "email",
        "fingerprint": crypto.digest("support_manual_email", c.id + ":" + body.text),
    }


# Private configuration extends Customer Communications, never the public gateway.
from .channel_contracts import SupportConfig
from .channel_models import (
    SupportPolicy,
    SupportEnvelope,
    SupportKnowledge,
    SupportBinding,
)
from . import channels
from app.notifications.models import (
    NotificationDelivery,
    NotificationAttempt,
    NotificationCredential,
)
from app.notifications.sms_models import SMSProviderConfig
from app.notifications.email_models import EmailProvider
from sqlalchemy import func
from pydantic import SecretStr


@router.get("/settings")
def support_settings(
    response: Response, db=Depends(get_db), user=Depends(require_admin)
):
    response.headers["Cache-Control"] = "no-store"
    row, cfg = channels.policy(db)
    return {
        "staff": [{'id':r.id,'name':r.username,'role':r.role} for r in db.scalars(select(User).where(User.is_active.is_(True),User.role.in_(['admin','operator','technician'])).order_by(User.username,User.id).limit(200))],
        "config": cfg.model_dump(mode="json"),
        "revision": row.revision if row else 0,
        "fingerprint": crypto.digest(
            "support_config",
            __import__("json").dumps(cfg.model_dump(mode="json"), sort_keys=True),
        ),
        "authorized": bool(row and row.authorized_revision == row.revision),
        "ai_credential_configured": db.get(NotificationCredential, "support.ai.openai")
        is not None,
        "providers": [
            {
                "provider": p.name,
                "health": p.health,
                "live_authorized": p.live_authorized,
                "last_submission": p.last_submission_at,
                "last_callback": p.last_callback_at,
                "dedicated_number_approved": cfg.numbers.get(p.name)
                in p.config.get("support_senders", []),
            }
            for p in db.scalars(select(SMSProviderConfig))
        ],
        "evidence_scope": "simulated offline fixtures"
        if __import__(
            "app.core.config", fromlist=["settings"]
        ).settings.customer_support_delivery_fixture
        else "Configured provider evidence; live compatibility requires separate acceptance",
        "ai_scope": "Approved response selection only; raw customer text and private evidence never sent to models",
        "live_delivery": "Disabled unless host, provider, recipient, support policy and emergency controls all authorize",
        "six_hour_qualification": "BLOCKED — qualified NOC-140A six-hour evidence still required",
    }


@router.put("/settings")
def save_support_settings(
    body: SupportConfig, db=Depends(get_db), user=Depends(require_admin),
    if_match: Annotated[str | None, Header(alias="If-Match")] = None
):
    prior = db.get(SupportPolicy,1)
    if if_match is not None and if_match != str(prior.revision if prior else 0):
        raise HTTPException(409,"Support policy changed; reload before saving. No configuration was overwritten")
    previous_config = SupportConfig.model_validate(prior.config if prior else {})
    explicit_routes = {(r.provider,r.number) for r in body.phone_routes}
    if any(body.numbers.get(r.provider)==r.number and (r.provider,r.number) not in explicit_routes for r in previous_config.phone_routes):
        raise HTTPException(409,"Keep a disabled restriction when revoking a dedicated number; remove its dedicated assignment before deleting the restriction")
    previous = previous_config.registration_records
    if body.registration_records[:len(previous)] != previous:
        raise HTTPException(409,'Registration history is append-only; append a new status observation')
    if any(r.observed_at>now() for r in body.registration_records[len(previous):]):
        raise HTTPException(422,'Registration evidence cannot be future-dated')
    from app.notifications.models import NotificationPlan
    for mode in body.outage_modes:
        plan=db.get(NotificationPlan,mode.plan_id)
        if not plan or plan.kind not in {'outage','update','extended','maintenance','rescheduled'}:
            raise HTTPException(422,'Outage mode requires an existing canonical incident or maintenance notice')
        if mode.enabled and (plan.status not in {'approved','complete'} or not now()<mode.expires_at<=now()+timedelta(days=7)):
            raise HTTPException(422,'Enabled outage mode requires reviewed source and expiry within7days')
    for shift in body.on_call_shifts:
        person=db.get(User,shift.staff_id)
        if not person or not person.is_active or person.role not in {'admin','operator','technician'}:
            raise HTTPException(422,'On-call shifts require active support staff')
    from app.customers.models import CustomerAccount
    if any(not db.get(CustomerAccount,r.customer_id) for r in body.priority_rules):
        raise HTTPException(422,'Priority policies require canonical customer records')
    row = db.get(SupportPolicy, 1)
    if not row:
        row = SupportPolicy(id=1, config=body.model_dump(mode="json"), revision=1)
        db.add(row)
    else:
        row.config = body.model_dump(mode="json")
        row.revision += 1
    row.authorized_by = None
    row.authorized_revision = None
    row.authorization_reference = None
    row.authorized_at = None
    from app.models.entities import AuditLog

    db.add(
        AuditLog(
            user_id=user.id,
            action="support.settings_changed",
            entity_type="support_policy",
            entity_id="1",
            details={"revision": row.revision},
        )
    )
    db.commit()
    return {"revision": row.revision, "authorization_revoked": True}


class SupportApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    reference: str = Field(
        min_length=3, max_length=120, pattern=r"^[A-Za-z0-9_.:/ -]+$"
    )


@router.post("/settings/authorize")
def authorize_support(
    body: SupportApproval, db=Depends(get_db), user=Depends(require_admin)
):
    import json

    row, cfg = channels.policy(db)
    if (
        not row
        or not cfg.enabled
        or cfg.emergency_disabled
        or body.fingerprint
        != crypto.digest(
            "support_config", json.dumps(cfg.model_dump(mode="json"), sort_keys=True)
        )
    ):
        raise HTTPException(
            409,
            "Review the exact enabled configuration before independent authorization",
        )
    for number_rule in cfg.phone_routes:
        if not number_rule.enabled:continue
        from .numbers import registration_status
        if registration_status(cfg,number_rule.provider,number_rule.number)!="approved":
            raise HTTPException(409,"Record reviewed provider registration evidence for every enabled business number; no carrier approval is inferred")
        provider_row = db.get(SMSProviderConfig, number_rule.provider)
        if not provider_row or number_rule.number not in provider_row.config.get('support_senders',[]):
            raise HTTPException(409,'Every enabled business number requires independent provider approval')
        for staff_id in number_rule.staff_ids:
            member=db.get(User,staff_id)
            if not member or not member.is_active or member.role not in {'admin','operator','technician'}:
                raise HTTPException(422,'Enabled number routes require active support staff')
    p = db.get(SMSProviderConfig, cfg.provider)
    if not p or cfg.numbers.get(cfg.provider) not in p.config.get(
        "support_senders", []
    ):
        raise HTTPException(
            409,
            "Dedicated support number must be independently approved by provider configuration",
        )
    row.authorized_by = user.id
    row.authorized_revision = row.revision
    row.authorization_reference = body.reference
    row.authorized_at = now()
    policy_audit(
        db, user, "policy_authorized", revision=row.revision, reference=body.reference
    )
    db.commit()
    return {"authorized": True, "provider_activation": False}


@router.post("/settings/emergency-disable")
def disable_support(db=Depends(get_db), user=Depends(require_admin)):
    row, cfg = channels.policy(db)
    if row:
        row.config = {**cfg.model_dump(mode="json"), "emergency_disabled": True}
        row.revision += 1
        row.authorized_revision = None
        policy_audit(db, user, "emergency_disabled", revision=row.revision)
        db.commit()
    return {"disabled": True, "stop_processing_preserved": True}


class AISecret(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: SecretStr


@router.put("/settings/ai-credential")
def ai_credential(body: AISecret, db=Depends(get_db), user=Depends(require_admin)):
    from app.notifications.secrets import seal
    from app.core.config import settings

    if not 10 <= len(body.value.get_secret_value()) <= 4096:
        raise HTTPException(422, "Bounded write-only credential required")
    row = db.get(NotificationCredential, "support.ai.openai")
    ciphertext = seal(
        settings.notifications_vault_key_file, body.value.get_secret_value()
    )
    if row:
        row.ciphertext = ciphertext
    else:
        db.add(
            NotificationCredential(provider="support.ai.openai", ciphertext=ciphertext)
        )
    p = db.get(SupportPolicy, 1)
    if p:
        p.revision += 1
        p.authorized_revision = None
    policy_audit(db, user, "ai_credential_rotated")
    db.commit()
    return {"configured": True, "authorization_revoked": True}


class KnowledgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Literal[
        "scope",
        "wired",
        "lights",
        "human",
        "billing",
        "resolved",
        "wifi",
        "slow",
        "internet",
        "customer_radio",
        "contact",
        "hours",
        "service_visit",
        "faq",
    ]
    text: str = Field(min_length=1, max_length=640)
    source: str = Field(min_length=5, max_length=240)
    document_id: int | None = Field(default=None, gt=0)


@router.get("/settings/knowledge")
def knowledge(db=Depends(get_db), user=Depends(require_admin)):
    rows = db.scalars(
        select(SupportKnowledge).order_by(SupportKnowledge.id.desc()).limit(50)
    )
    return {
        "items": [
            {
                "id": r.id,
                "topic": r.topic,
                "text": r.text,
                "source": r.source,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.post("/settings/knowledge")
def add_knowledge(
    body: KnowledgeInput, db=Depends(get_db), user=Depends(require_admin)
):
    from .natural import approved_text

    try:
        approved_text(body.text)
    except ValueError:
        raise HTTPException(422, "Unsafe public support text") from None
    values = body.model_dump(exclude={"document_id"})
    if body.document_id:
        from app.maintenance_ops.models import Document, Version
        from app.maintenance_ops.service import trusted_clean

        document = db.get(Document, body.document_id)
        version = (
            db.scalar(
                select(Version).where(
                    Version.document_id == body.document_id,
                    Version.number == document.approved_revision,
                )
            )
            if document and not document.deleted_at and document.approved_revision
            else None
        )
        if not version or not trusted_clean(version):
            raise HTTPException(
                409, "An approved, scanner-verified document revision is required"
            )
        values["source"] = (
            f"Document {document.id} revision {version.number}: " + body.source[:180]
        )
    row = SupportKnowledge(**values, approved_by=user.id)
    db.add(row)
    p = db.get(SupportPolicy, 1)
    if p:
        p.revision += 1
        p.authorized_revision = None
    policy_audit(db, user, "knowledge_revision_approved", topic=body.topic)
    db.commit()
    return {"revision": row.id, "authorization_revoked": True}


@router.get("/usage")
def support_usage(db=Depends(get_db), user=Depends(require_admin)):
    from datetime import timedelta

    since = now() - timedelta(days=1)
    rows = db.execute(
        select(NotificationDelivery.state, SupportEnvelope.provider, func.count())
        .join(SupportEnvelope, SupportEnvelope.delivery_id == NotificationDelivery.id)
        .where(NotificationDelivery.next_attempt_at >= since)
        .group_by(NotificationDelivery.state, SupportEnvelope.provider)
    ).all()
    return {
        "scope": "Last 24 hours of scheduled support deliveries; provider acceptance is not final delivery",
        "rows": [{"state": s, "provider": p, "count": n} for s, p, n in rows],
        "ai_usage": [
            {"reserved_calls": x.count, "window": x.window}
            for x in db.scalars(
                select(
                    __import__(
                        "app.signup.models", fromlist=["PublicBudget"]
                    ).PublicBudget
                ).where(
                    __import__(
                        "app.signup.models", fromlist=["PublicBudget"]
                    ).PublicBudget.key
                    == crypto.digest(
                        "support_language_day",
                        now()
                        .replace(hour=0, minute=0, second=0, microsecond=0)
                        .isoformat(),
                    )
                )
            )
        ],
        "monitoring_qualification": "NO-GO: six-hour qualified acceptance remains blocked",
    }


@router.get("/conversations/{ident}/deliveries")
def support_deliveries(ident: str, db=Depends(get_db), user=Depends(current_user)):
    c = scoped(db, ident, user)
    rows = db.execute(
        select(NotificationDelivery, SupportEnvelope)
        .join(SupportEnvelope, SupportEnvelope.delivery_id == NotificationDelivery.id)
        .where(SupportEnvelope.conversation_id == c.id)
        .order_by(NotificationDelivery.id.desc())
        .limit(50)
    ).all()
    return {
        "items": [
            {
                "id": d.id,
                "purpose": e.purpose,
                "provider": e.provider,
                "state": d.state,
                "simulated": e.simulated,
                "attempts": d.attempts,
                "error": d.last_error,
                "provider_status": d.provider_status,
                "receipt": d.provider_receipt,
                "expires_at": e.expires_at,
            }
            for d, e in rows
        ]
    }


class DeliveryReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["keep_quarantined", "abandon_without_resend"]
    reference: str = Field(min_length=10, max_length=240)


@router.post("/conversations/{ident}/deliveries/{delivery_id}/review")
def review_support_delivery(
    ident: str,
    delivery_id: int,
    body: DeliveryReview,
    db=Depends(get_db),
    user=Depends(current_user),
):
    c = scoped(db, ident, user, lock=True)
    if user.role not in {"admin", "operator"}:
        raise HTTPException(403, "Operator reconciliation review required")
    envelope = db.get(SupportEnvelope, delivery_id)
    d = db.get(NotificationDelivery, delivery_id)
    if (
        not envelope
        or envelope.conversation_id != c.id
        or not d
        or d.state not in {"reconciliation_required", "dead_letter", "failed"}
    ):
        raise HTTPException(
            409, "A quarantined delivery in this conversation is required"
        )
    # An operator note is not evidence that a provider rejected a request. Never clear acceptance.
    d.state = (
        "dead_letter"
        if body.decision == "abandon_without_resend"
        else "reconciliation_required"
    )
    private = engine.operator_data(c)
    private.setdefault("delivery_reviews", []).append(
        {
            "delivery": delivery_id,
            "decision": body.decision,
            "reference": body.reference,
            "actor": user.id,
            "at": now().isoformat(),
        }
    )
    engine.save_operator(c, private)
    engine.audit(db, c, "delivery_reviewed", user.id)
    db.commit()
    return {
        "state": d.state,
        "retry_authorized": False,
        "provider_acceptance_unchanged": True,
    }


def policy_audit(db, user, action, **details):
    from app.models.entities import AuditLog

    db.add(
        AuditLog(
            user_id=user.id,
            action="support." + action,
            entity_type="support_policy",
            entity_id="1",
            details=details,
        )
    )


# Extend this router, preserving its existing routes and authorization contracts.
from . import workspace_routes


class OnCallAcknowledgement(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_key: UUID


@router.get('/operations')
def communications_operations(response:Response,offset:int=Query(0,ge=0,le=100000),db=Depends(get_db),user=Depends(current_user)):
    if user.role not in {'admin','operator','technician'}:raise HTTPException(403,'Support staff access required')
    response.headers['Cache-Control']='no-store'
    from .models import Ticket
    from .numbers import ticket_scope as number_ticket_scope
    from .operations import status
    cfg=channels.policy(db)[1]
    q=select(Ticket).where(Ticket.closed_at.is_(None),Ticket.wrapped_key!='',Ticket.status.notin_(['closed','resolved']),*number_ticket_scope(db,user,Ticket))
    if user.role=='technician':q=q.where(Ticket.assigned_to==user.id)
    rows=list(db.scalars(q.order_by(Ticket.created_at,Ticket.reference).offset(offset).limit(51)))
    try:channels.policy(db,authorized=True);authorized=True
    except ValueError:authorized=False
    return {'on_call_enabled':cfg.on_call_enabled and authorized,'on_call_configured':cfg.on_call_enabled,'tickets':[{'reference':t.reference,'assigned_to':t.assigned_to,'state':t.status,**status(db,t,cfg,now())} for t in rows[:50]],'next_offset':offset+50 if len(rows)>50 else None, 'registration_scope':'Operator-recorded provider evidence; not carrier/legal approval or live delivery verification','activation_scope':'Provider, host and recipient authorizations remain independent; this workspace does not activate them'}


@router.post('/operations/tickets/{reference}/acknowledge')
def acknowledge_on_call(reference:str,body:OnCallAcknowledgement,db=Depends(get_db),user=Depends(current_user)):
    from .operations import acknowledge
    acknowledge(db,reference,user,body.request_key);db.commit();return {'acknowledged':True,'customer_delivery':False}


from .campaigns import Campaign


def campaign_view(db,plan):
    from .campaigns import body
    from app.notifications.models import NotificationRecipient
    from collections import Counter
    recipients=list(db.scalars(select(NotificationRecipient).where(NotificationRecipient.plan_id==plan.id).order_by(NotificationRecipient.id).limit(2501)))
    return {'id':plan.id,'state':plan.status,'fingerprint':plan.fingerprint,'due_at':plan.due_at,'body':body(plan),'purpose':plan.snapshot['communications']['purpose'],'provider':plan.snapshot['communications']['provider'],'number':plan.snapshot['communications']['number'],'selected_service_ids':plan.target.get('service_ids',[]),'eligible_customer_ids':[r.customer_id for r in recipients if r.state=='eligible'],'recipient_counts':dict(Counter(r.reason for r in recipients)),'estimated_cost_microunits':plan.estimated_cost_microunits,'submission_scope':'Draft/queue state; not verified carrier delivery'}


@router.post('/operations/messages')
def prepare_customer_message(body:Campaign,db=Depends(get_db),user=Depends(require_admin)):
    from .campaigns import create
    try:
        plan=create(db,body,user.id);db.commit();return campaign_view(db,plan)
    except (ValueError,LookupError,OSError):raise HTTPException(409,'Message source, consent, evidence, schedule or sender requires review') from None


@router.get('/operations/messages')
def customer_messages(response:Response,offset:int=Query(0,ge=0,le=10000),db=Depends(get_db),user=Depends(require_admin)):
    from app.notifications.models import NotificationPlan
    response.headers['Cache-Control']='no-store'
    rows=list(db.scalars(select(NotificationPlan).where(NotificationPlan.kind=='customer_broadcast').order_by(NotificationPlan.id.desc()).offset(offset).limit(26)))
    return {'items':[campaign_view(db,p) for p in rows[:25]],'next_offset':offset+25 if len(rows)>25 else None}


class MessageReview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    fingerprint:str=Field(pattern=r'^[a-f0-9]{64}$')


@router.post('/operations/messages/{identifier}/approve')
def approve_customer_message(identifier:int,body:MessageReview,db=Depends(get_db),user=Depends(require_admin)):
    from app.notifications import service
    from app.notifications.models import NotificationPlan
    plan=db.get(NotificationPlan,identifier)
    if not plan or plan.kind!='customer_broadcast':raise HTTPException(404,'Customer message unavailable')
    if plan.status!='draft':raise HTTPException(409,'Only a current draft can be approved')
    if not any(r['state']=='eligible' for r in plan.snapshot['audience']):raise HTTPException(409,'No eligible customer recipients; resolve the suppression or source review first')
    try:service.approve(db,identifier,user.id,expected_fingerprint=body.fingerprint)
    except (ValueError,LookupError,OSError):raise HTTPException(409,'Review the current recipients, source, controls and exact fingerprint before approval') from None
    db.commit();return {'state':plan.status,'native_release_required':True,'note':'Uses existing SMS provider delivery authorization; no live message was sent'}


@router.post('/operations/messages/{identifier}/cancel')
def cancel_customer_message(identifier:int,db=Depends(get_db),user=Depends(require_admin)):
    from app.notifications.models import NotificationPlan
    from app.notifications.service import lock,audit
    lock(db);plan=db.get(NotificationPlan,identifier)
    if not plan or plan.kind!='customer_broadcast':raise HTTPException(404,'Customer message unavailable')
    plan.status='cancelled'
    for d in db.scalars(select(NotificationDelivery).where(NotificationDelivery.plan_id==identifier,NotificationDelivery.state.in_(['queued','retry']))):d.state='cancelled'
    audit(db,user.id,'customer_message_cancelled',plan_id=identifier);db.commit()
    return {'cancelled':True,'warning':'Submitted or accepted messages cannot be recalled; ambiguous attempts remain quarantined'}


@router.get('/operations/correlation')
def customer_support_correlation(response:Response,offset:int=Query(0,ge=0,le=100000),days:int=Query(90,ge=1,le=366),site_id:int|None=Query(None,ge=1),db=Depends(get_db),user=Depends(require_admin)):
    from app.finance.routes import financial_access
    financial_access(user,db)
    from .correlation import report
    response.headers['Cache-Control']='no-store'
    return report(db,offset=offset,days=days,site_id=site_id)
