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
    rows = db.execute(
        text("""
        SELECT reference, created_at, wrapped_key, pii_ciphertext
        FROM customer_support_tickets WHERE closed_at IS NULL
        ORDER BY created_at DESC, reference LIMIT 51 OFFSET :offset
    """),
        {"offset": offset},
    ).all()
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
    closed = db.scalar(
        text("""
        UPDATE customer_support_tickets SET closed_at = COALESCE(closed_at, now())
        WHERE reference = :ref RETURNING closed_at
    """),
        {"ref": reference},
    )
    if closed is None:
        raise HTTPException(404, "Ticket not found")
    from app.models.entities import AuditLog

    db.execute(
        text(
            "UPDATE customer_support_tickets SET status='closed' WHERE reference=:ref"
        ),
        {"ref": reference},
    )
    db.add(
        AuditLog(
            user_id=user.id,
            action="support.ticket_closed",
            entity_type="customer_support_ticket",
            entity_id=reference,
            details={},
        )
    )
    db.commit()
    return {"closed_at": closed}


# Conversations reuse canonical tickets and assignment scope.
from datetime import timedelta
from uuid import uuid4
from typing import Literal
from fastapi import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from app.api.deps import current_user, require_admin
from app.models.entities import User
from .models import Conversation, Event, now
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


def scoped(db, ident, user, *, lock=False):
    statement = select(Conversation).where(Conversation.id == ident)
    if lock:
        statement = statement.with_for_update()
    row = db.scalar(statement)
    if not row or (
        user.role not in {"admin", "operator"}
        and not (user.role == "technician" and row.assigned_to == user.id)
    ):
        raise HTTPException(404, "Conversation unavailable")
    return row


def view(c, user):
    payload = crypto.unseal(c, c.pii_ciphertext)
    return {
        "id": c.id,
        "created_at": c.created_at,
        "expires_at": c.expires_at,
        "verified": bool(c.verified_at),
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
):
    response.headers["Cache-Control"] = "no-store"
    if user.role not in {"admin", "operator", "technician"}:
        raise HTTPException(403, "Support staff access required")
    q = select(Conversation)
    if user.role == "technician":
        q = q.where(Conversation.assigned_to == user.id)
    rows = list(
        db.scalars(
            q.order_by(Conversation.created_at.desc(), Conversation.id)
            .offset(offset)
            .limit(51)
        )
    )
    return {
        "items": [
            {
                "id": c.id,
                "verified": bool(c.verified_at),
                "state": c.state,
                "pending": c.pending,
                "assigned_to": c.assigned_to,
                "takeover": c.takeover,
                "ticket_reference": c.ticket_reference,
                "attempts": c.verification_attempts,
                "created_at": c.created_at,
            }
            for c in rows[:50]
        ],
        "next_offset": offset + 50 if len(rows) > 50 else None,
        "activity": {
            "scope": "Visible assigned page only" if user.role == "technician" else "Visible page only",
            "verification_attempts": sum(c.verification_attempts for c in rows[:50]),
            "pending_requests": sum(bool(c.pending) for c in rows[:50]),
            "quarantined_conversations": sum(c.state == "human_required" for c in rows[:50]),
            "message_requests": sum(c.message_count for c in rows[:50]),
        },
    }


@router.get("/conversations/{ident}")
def detail(
    ident: str, response: Response, db=Depends(get_db), user=Depends(current_user)
):
    response.headers["Cache-Control"] = "no-store"
    return view(scoped(db, ident, user), user)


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
    if body.state == "verified" and not c.verified_at:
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
    if not c.takeover or not c.verified_at or c.state == "closed":
        raise HTTPException(
            409, "Verified active conversation and human takeover required"
        )
    data = crypto.unseal(c, c.pii_ciphertext)
    if len(data.get("history", [])) >= 60:
        raise HTTPException(409, "Conversation limit reached; use the ticket workflow")
    data.setdefault("history", []).append(
        {"role": "staff", "text": body.text, "at": now().isoformat()}
    )
    c.pii_ciphertext = crypto.seal(c, data)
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
    payload = crypto.unseal(row, row.pii_ciphertext)
    payload.setdefault("staff_history", []).append(
        {
            "status": body.status,
            "priority": body.priority,
            "reason": body.reason,
            "actor": user.id,
            "at": now().isoformat(),
        }
    )
    row.pii_ciphertext = crypto.seal(row, payload)
    row.status = body.status
    row.priority = body.priority
    if body.status == "closed":
        row.closed_at = now()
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
