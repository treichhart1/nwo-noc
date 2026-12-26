"""Canonical ticket transitions and scoped workspace projections, no second queue."""

from datetime import datetime, timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, text, func
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from app.signup import crypto
from app.models.entities import User, AuditLog
from app.services.rf_analytics_queries import utc
from .models import Ticket, TicketActivity, Conversation, now

Status = Literal[
    "open",
    "assigned",
    "in_progress",
    "waiting_customer",
    "waiting_technician",
    "scheduled_service_visit",
    "resolved",
    "closed",
    "reopened",
]
TRANSITIONS = {
    "open": {
        "assigned",
        "in_progress",
        "waiting_customer",
        "waiting_technician",
        "resolved",
        "closed",
    },
    "assigned": {
        "in_progress",
        "waiting_customer",
        "waiting_technician",
        "scheduled_service_visit",
        "resolved",
        "closed",
    },
    "in_progress": {
        "waiting_customer",
        "waiting_technician",
        "scheduled_service_visit",
        "resolved",
        "closed",
    },
    "waiting_customer": {
        "in_progress",
        "waiting_technician",
        "scheduled_service_visit",
        "resolved",
        "closed",
    },
    "waiting_technician": {
        "assigned",
        "in_progress",
        "waiting_customer",
        "scheduled_service_visit",
        "resolved",
        "closed",
    },
    "scheduled_service_visit": {
        "in_progress",
        "waiting_customer",
        "waiting_technician",
        "resolved",
        "closed",
    },
    "resolved": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {
        "assigned",
        "in_progress",
        "waiting_customer",
        "waiting_technician",
        "scheduled_service_visit",
        "resolved",
        "closed",
    },
}


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_key: str = Field(
        default_factory=lambda: str(uuid4()), pattern=r"^[0-9a-f-]{36}$"
    )
    revision: int = Field(ge=1)
    status: Status
    priority: Literal["low", "normal", "high"] = "normal"
    assigned_to: int | None = Field(default=None, gt=0)
    note: str = Field(min_length=10, max_length=2000)
    customer_update: str = Field(default="", max_length=640)
    resolution_category: (
        Literal[
            "customer_equipment",
            "network_incident",
            "service_visit",
            "customer_confirmed",
            "administrative",
            "other",
        ]
        | None
    ) = None
    visit_at: datetime | None = None


def scope(db, reference, user, *, lock=False):
    if user.role not in {"admin", "operator", "technician"}:
        raise HTTPException(403, "Support staff access required")
    from .numbers import ticket_scope as number_ticket_scope
    q = select(Ticket).where(Ticket.reference == reference,*number_ticket_scope(db,user,Ticket))
    if user.role == "technician":
        q = q.where(Ticket.assigned_to == user.id)
    if lock:
        service = db.scalar(q.with_only_columns(Ticket.service_id))
        if service:
            db.execute(text("SELECT pg_advisory_xact_lock(74003,:id)"), {"id": service})
    row = db.scalar(q.with_for_update() if lock else q)
    if not row or not row.wrapped_key:
        raise HTTPException(404, "Ticket unavailable")
    return row


def activity(db, row, kind, data, *, actor=None, request_key=None):
    db.add(
        TicketActivity(
            reference=row.reference,
            request_key=request_key or str(uuid4()),
            kind=kind,
            actor_id=actor,
            ciphertext=crypto.seal(row, data),
        )
    )
    db.add(
        AuditLog(
            user_id=actor,
            action="support.ticket_" + kind,
            entity_type="customer_support_ticket",
            entity_id=row.reference,
            details={"status": row.status, "revision": row.revision},
        )
    )


def review(db, row, body, user):
    prior = db.scalar(
        select(TicketActivity).where(
            TicketActivity.reference == row.reference,
            TicketActivity.request_key == body.request_key,
        )
    )
    if prior:
        previous = crypto.unseal(row, prior.ciphertext)
        if previous.get("request") != body.model_dump(mode="json"):
            raise HTTPException(
                409, "Idempotency key already used for a different review"
            )
        return row
    if body.revision != row.revision:
        raise HTTPException(409, "Ticket changed; review the current revision")
    if user.role == "technician" and (
        body.priority == "high"
        or body.status == "closed"
        or body.assigned_to != user.id
    ):
        raise HTTPException(403, "Operator review required")
    if body.priority == "high" and user.role != "admin":
        raise HTTPException(403, "Administrator priority review required")
    if body.status != row.status and body.status not in TRANSITIONS.get(
        row.status, set()
    ):
        raise HTTPException(409, "Unsupported ticket transition")
    if body.assigned_to:
        assignee = db.get(User, body.assigned_to)
        if (
            not assignee
            or not assignee.is_active
            or assignee.role not in {"technician", "operator", "admin"}
        ):
            raise HTTPException(422, "Active authorized assignee required")
    if body.status in {"assigned", "scheduled_service_visit"} and not body.assigned_to:
        raise HTTPException(422, "Assignment required")
    if (
        body.status == "scheduled_service_visit"
        and (row.status != body.status or body.visit_at is not None)
        and (
            not body.visit_at or not body.visit_at.tzinfo or utc(body.visit_at) <= now()
        )
    ):
        raise HTTPException(422, "Future time-zone-aware service visit required")
    if body.status in {"resolved", "closed"} and not body.resolution_category:
        raise HTTPException(422, "Reviewed resolution category required")
    if body.customer_update:
        from .natural import approved_text

        try:
            approved_text(body.customer_update)
        except ValueError:
            raise HTTPException(422, "Unsafe customer-visible update") from None
    if body.status == "reopened" and row.closed_at and row.service_id:
        db.execute(
            text("SELECT pg_advisory_xact_lock(74003,:id)"), {"id": row.service_id}
        )
        duplicate = db.scalar(
            select(Ticket.reference)
            .where(
                Ticket.service_id == row.service_id,
                Ticket.closed_at.is_(None),
                Ticket.reference != row.reference,
            )
            .limit(1)
        )
        if duplicate:
            raise HTTPException(
                409, "An open canonical ticket already exists for this service"
            )
    before = {
        "status": row.status,
        "assigned_to": row.assigned_to,
        "priority": row.priority,
    }
    if (body.status=="reopened" and row.status!="reopened") or body.assigned_to!=row.assigned_to:
        from .operations import reset
        reset(db,row)
    row.status = body.status
    row.priority = body.priority
    row.assigned_to = body.assigned_to
    row.closed_at = (row.closed_at or now()) if body.status == "closed" else None
    if body.status == "resolved":
        row.resolved_at = row.resolved_at or now()
        row.resolution_mode = "human"
        row.resolution_category = body.resolution_category
    elif body.status == "closed" and not row.resolution_category:
        row.resolution_mode = "human"
        row.resolution_category = body.resolution_category
    elif body.status == "reopened":
        row.resolved_at = None
        row.resolution_mode = None
        row.resolution_category = None
    row.revision += 1
    data = crypto.unseal(row, row.pii_ciphertext)
    data.setdefault("staff_history", []).append(
        {
            "status": row.status,
            "reason": body.note,
            "at": now().isoformat(),
            "actor": user.id,
            "priority": body.priority,
        }
    )
    if body.visit_at:
        data["visit_at"] = body.visit_at.isoformat()
    if body.customer_update:
        data.setdefault("customer_updates", []).append(
            {
                "text": body.customer_update,
                "at": now().isoformat(),
                "revision": row.revision,
            }
        )
    row.pii_ciphertext = crypto.seal(row, data)
    activity(
        db,
        row,
        "reviewed",
        {
            "before": before,
            "request": body.model_dump(mode="json"),
            "status": row.status,
            "customer_update": body.customer_update,
        },
        actor=user.id,
        request_key=body.request_key,
    )
    return row


def ticket_view(db, row, *, detail=False, history_offset=0):
    try:
        data = crypto.unseal(row, row.pii_ciphertext)
    except (ValueError, OSError):
        if detail:
            raise HTTPException(
                503,
                "Ticket encryption key or ciphertext requires operator recovery; no data was discarded",
            ) from None
        data = {"issue": "Encrypted content unavailable; operator recovery required"}
    result = {
        "reference": row.reference,
        "created_at": row.created_at,
        "status": row.status,
        "priority": row.priority,
        "assigned_to": row.assigned_to,
        "customer_id": row.customer_id,
        "service_id": row.service_id,
        "revision": row.revision,
        "first_response_at": row.first_response_at,
        "resolved_at": row.resolved_at,
        "closed_at": row.closed_at,
        "resolution_category": row.resolution_category,
        "issue": data.get("issue", "Unknown"),
        "outage_association": data.get("outage_association"),
        "visit_at": data.get("visit_at"),
    }
    if detail:
        from .diagnostics import collect

        safe, private = (
            collect(db, row.customer_id, row.service_id)
            if row.customer_id and row.service_id
            else ({"evidence_status": "unavailable"}, {"source_status": "unverified"})
        )
        events = list(
            db.scalars(
                select(TicketActivity)
                .where(TicketActivity.reference == row.reference)
                .order_by(TicketActivity.id)
                .offset(history_offset)
                .limit(51)
            )
        )
        result.update(
            details={
                k: v
                for k, v in data.items()
                if k not in {"staff_history", "customer_updates"}
            },
            diagnostics=private,
            public_evidence=safe,
            history_offset=history_offset,
            next_history_offset=history_offset + 50 if len(events) > 50 else None,
            history=[
                {
                    "id": e.id,
                    "at": e.created_at,
                    "kind": e.kind,
                    "actor": e.actor_id,
                    **crypto.unseal(row, e.ciphertext),
                }
                for e in events[:50]
            ],
        )
    return result


def customer_feedback(db, c, body):
    """Called only by the existing verified, serialized conversation worker."""
    if body.ticket_feedback == "none":
        return None
    if c.service_id:
        db.execute(
            text("SELECT pg_advisory_xact_lock(74003,:id)"), {"id": c.service_id}
        )
    row = db.scalar(
        select(Ticket)
        .where(
            Ticket.reference == c.ticket_reference,
            Ticket.customer_id == c.customer_id,
            Ticket.service_id == c.service_id,
        )
        .with_for_update()
    )
    if not row:
        return "No verified ticket is linked to this conversation. You can request human assistance."
    prior = db.scalar(
        select(TicketActivity.id).where(
            TicketActivity.reference == row.reference,
            TicketActivity.request_key == str(body.request_key),
        )
    )
    if prior:
        return "Your ticket feedback is retained."
    if body.ticket_feedback == "confirmed" and row.status not in {"resolved", "closed"}:
        return "Staff have not marked this ticket resolved. Your feedback is retained in the conversation for review."
    if body.ticket_feedback == "unresolved":
        if row.service_id:
            db.execute(
                text("SELECT pg_advisory_xact_lock(74003,:id)"), {"id": row.service_id}
            )
            duplicate = db.scalar(
                select(Ticket)
                .where(
                    Ticket.service_id == row.service_id,
                    Ticket.closed_at.is_(None),
                    Ticket.reference != row.reference,
                )
                .limit(1)
            )
            if duplicate:
                c.ticket_reference = duplicate.reference
                return "Your service already has an open ticket. Staff will review the continued problem."
        if row.status != "reopened":
            from .operations import reset
            reset(db,row)
        row.status = "reopened"
        row.closed_at = None
        row.resolved_at = None
        row.resolution_mode = None
        row.resolution_category = None
    row.revision += 1
    activity(
        db,
        row,
        "customer_feedback",
        {
            "feedback": body.ticket_feedback,
            "satisfaction": body.satisfaction,
            "status": row.status,
        },
        request_key=str(body.request_key),
    )
    return (
        "Thank you. Your resolution confirmation is recorded."
        if body.ticket_feedback == "confirmed"
        else "Your unresolved ticket has been reopened for staff review. No response time is promised."
    )
