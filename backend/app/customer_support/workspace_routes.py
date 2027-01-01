"""Private support center; public visitors retain only the existing capability gateway."""

from datetime import timedelta
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from sqlalchemy import select, func, case
from app.core.database import get_db
from app.api.deps import current_user, require_admin
from app.models.entities import User, Site
from app.customers.models import CustomerService
from app.notifications.models import NotificationDelivery
from .models import Ticket, Conversation, TicketActivity, Event, now
from .channel_models import SupportBinding, SupportEnvelope, SupportInbound
from . import workspace
from .routes import router
from app.notifications.slack_contracts import SlackSourceRequest
from typing import Literal


class OperatorNotice(SlackSourceRequest):
    channel: Literal["slack", "sms", "email"] = "slack"


def staff(user):
    if user.role not in {"admin", "operator", "technician"}:
        raise HTTPException(403, "Support staff access required")


def ticket_scope(user,db):
    from .numbers import ticket_scope as number_ticket_scope
    return number_ticket_scope(db,user,Ticket)+([Ticket.assigned_to == user.id] if user.role == "technician" else [])


def conversation_scope(user,db):
    from .numbers import scope as number_scope
    return number_scope(db,user,Conversation)+([Conversation.assigned_to == user.id] if user.role == "technician" else [])


@router.get("/workspace")
def inbox(
    response: Response,
    offset: int = Query(0, ge=0, le=10000),
    status: workspace.Status | None = None,
    assignment: str = Query("all", pattern="^(all|unassigned|mine)$"),
    outage: bool = False,
    db=Depends(get_db),
    user=Depends(current_user),
):
    staff(user)
    response.headers["Cache-Control"] = "no-store"
    q = select(Ticket).where(*ticket_scope(user,db), Ticket.wrapped_key != "")
    if status:
        q = q.where(Ticket.status == status)
    if assignment == "unassigned":
        q = q.where(Ticket.assigned_to.is_(None))
    elif assignment == "mine":
        q = q.where(Ticket.assigned_to == user.id)
    # Limit decryption to one bounded page; outage is explicitly a page filter.
    rows = list(
        db.scalars(
            q.order_by(Ticket.created_at.desc(), Ticket.reference)
            .offset(offset)
            .limit(51)
        )
    )
    items = [workspace.ticket_view(db, t) for t in rows[:50]]
    if outage:
        items = [t for t in items if t["outage_association"]]
    conversations = list(
        db.scalars(
            select(Conversation)
            .where(*conversation_scope(user,db), Conversation.state != "closed")
            .order_by(Conversation.created_at.desc())
            .limit(50)
        )
    )
    sms_ids = set(
        db.scalars(
            select(SupportBinding.conversation_id).where(
                SupportBinding.conversation_id.in_([c.id for c in conversations])
            )
        )
    )
    failures = db.execute(
        select(
            SupportEnvelope.conversation_id,
            NotificationDelivery.id,
            NotificationDelivery.state,
            SupportEnvelope.provider,
            SupportEnvelope.simulated,
        )
        .join(
            NotificationDelivery, NotificationDelivery.id == SupportEnvelope.delivery_id
        )
        .join(Conversation, Conversation.id == SupportEnvelope.conversation_id)
        .where(
            *conversation_scope(user,db),
            NotificationDelivery.state.in_(
                ["failed", "dead_letter", "reconciliation_required"]
            ),
        )
        .order_by(NotificationDelivery.id.desc())
        .limit(50)
    ).all()
    return {
        "can_prepare_operator_notice": user.role == "admin",
        "tickets": items,
        "next_offset": offset + 50 if len(rows) > 50 else None,
        "outage_filter_scope": "current page only",
        "conversations": [
            {
                "id": c.id,
                "channel": "sms_linked" if c.id in sms_ids else "website",
                "verified": bool(c.verified_at),
                "state": c.state,
                "assigned_to": c.assigned_to,
                "pending": c.pending,
                "expired": c.expires_at <= now(),
                "ticket_reference": c.ticket_reference,
            }
            for c in conversations
        ],
        "failed_deliveries": [dict(r._mapping) for r in failures],
        "scope": "assigned tickets/conversations only"
        if user.role == "technician"
        else "private support workspace",
        "assignees": [
            {"id": u.id, "name": u.username, "role": u.role}
            for u in db.scalars(
                select(User)
                .where(
                    User.is_active.is_(True),
                    User.role.in_(["admin", "operator", "technician"]),
                )
                .order_by(User.username)
                .limit(100)
            )
        ]
        if user.role != "technician"
        else [{"id": user.id, "name": user.username, "role": user.role}],
    }


@router.get("/workspace/tickets/{reference}")
def ticket_detail(
    reference: str,
    response: Response,
    history_offset: int = Query(0, ge=0, le=100000),
    db=Depends(get_db),
    user=Depends(current_user),
):
    response.headers["Cache-Control"] = "no-store"
    return workspace.ticket_view(
        db,
        workspace.scope(db, reference, user),
        detail=True,
        history_offset=history_offset,
    )


@router.patch("/workspace/tickets/{reference}")
def ticket_review(
    reference: str,
    body: workspace.Review,
    db=Depends(get_db),
    user=Depends(current_user),
):
    row = workspace.scope(db, reference, user, lock=True)
    workspace.review(db, row, body, user)
    db.commit()
    return workspace.ticket_view(db, row, detail=True)


@router.get("/workspace/analytics")
def analytics(
    response: Response,
    days: int = Query(30, ge=1, le=90),
    db=Depends(get_db),
    user=Depends(current_user),
):
    staff(user)
    response.headers["Cache-Control"] = "no-store"
    cutoff = now() - timedelta(days=days)
    tq = (
        select(Ticket)
        .where(*ticket_scope(user,db), Ticket.created_at >= cutoff)
        .subquery()
    )
    statuses = dict(
        db.execute(
            select(Ticket.status, func.count())
            .where(*ticket_scope(user,db))
            .group_by(Ticket.status)
        ).all()
    )
    aggregates = db.execute(
        select(
            func.count(tq.c.reference),
            func.avg(func.extract("epoch", tq.c.first_response_at - tq.c.created_at)),
            func.avg(func.extract("epoch", tq.c.resolved_at - tq.c.created_at)),
            func.count().filter(
                tq.c.resolution_mode == "human", tq.c.resolved_at.is_not(None)
            ),
        )
    ).one()
    tower = db.execute(
        select(CustomerService.site_id, Site.name, func.count())
        .select_from(tq)
        .join(CustomerService, CustomerService.id == tq.c.service_id)
        .outerjoin(Site, Site.id == CustomerService.site_id)
        .group_by(CustomerService.site_id, Site.name)
        .order_by(func.count().desc())
        .limit(40)
    ).all()
    cq = select(Conversation.id).where(
        *conversation_scope(user,db), Conversation.created_at >= cutoff
    )
    conv_count = db.scalar(select(func.count()).select_from(cq.subquery()))
    message_scope = (
        select(Event)
        .where(Event.conversation_id.in_(cq), Event.kind == "message")
        .subquery()
    )
    channel_counts = db.execute(
        select(
            func.count(),
            func.count().filter(
                message_scope.c.request_key.in_(select(SupportInbound.event_key))
            ),
        ).select_from(message_scope)
    ).one()
    sms_count = db.scalar(
        select(func.count(func.distinct(SupportBinding.conversation_id))).where(
            SupportBinding.conversation_id.in_(cq)
        )
    )
    abuse = db.scalar(
        select(func.count())
        .select_from(Event)
        .where(
            Event.conversation_id.in_(cq),
            Event.kind.in_(["processing_quarantined", "verification_request"]),
        )
    )
    from .channels import policy

    overdue = db.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            *ticket_scope(user,db),
            Ticket.closed_at.is_(None),
            Ticket.status != "resolved",
            Ticket.created_at < now() - timedelta(hours=policy(db)[1].overdue_hours),
        )
    )
    # Issues are encrypted: a bounded sample is explicitly not an all-time count.
    sample = list(
        db.scalars(
            select(Ticket)
            .where(
                *ticket_scope(user,db),
                Ticket.created_at >= cutoff,
                Ticket.wrapped_key != "",
            )
            .order_by(Ticket.created_at.desc())
            .limit(501)
        )
    )
    from collections import Counter
    from app.signup import crypto

    issues = Counter()
    for t in sample[:500]:
        try:
            issues[crypto.unseal(t, t.pii_ciphertext).get("issue", "Unknown")] += 1
        except (ValueError, OSError):
            issues["Encrypted issue unavailable; recovery required"] += 1
    return {
        "window_days": days,
        "scope": "assigned only"
        if user.role == "technician"
        else "all private support records",
        "status_counts": statuses,
        "open_requests": sum(
            v for k, v in statuses.items() if k not in {"closed", "resolved"}
        ),
        "tickets_created": aggregates[0],
        "average_first_staff_response_seconds": float(aggregates[1])
        if aggregates[1] is not None
        else None,
        "average_resolution_seconds": float(aggregates[2])
        if aggregates[2] is not None
        else None,
        "human_reviewed_resolutions": aggregates[3],
        "ai_confirmed_resolutions": None,
        "ai_resolution_note": "No independently validated AI attribution; customer-reported success is not proof of AI causation",
        "overdue_tickets": overdue,
        "by_tower": [
            {"site_id": r[0], "site": r[1] or "Unknown", "count": r[2]} for r in tower
        ],
        "by_service_area": None,
        "service_area_note": "Canonical service-area association unavailable; no address inference",
        "conversations_created": conv_count,
        "retained_messages_by_channel": {
            "sms": channel_counts[1],
            "website": channel_counts[0] - channel_counts[1],
        },
        "sms_linked_conversations": sms_count,
        "website_only_conversations": conv_count - sms_count,
        "channel_note": "Stored session counts include unverified/admission placeholders and do not establish unique customers. Retained message counts use signed inbound associations; accepted input is not a completed response or provider delivery.",
        "common_problems": dict(issues),
        "problem_sample_limited": len(sample) > 500,
        "abuse_requests": None,
        "verification_and_quarantine_events": abuse,
        "abuse_note": "Verification requests are not proof of abuse. Gateway rate-limit denials remain security audit evidence.",
    }


@router.post("/workspace/operator-notice")
def operator_notice(
    body: OperatorNotice, db=Depends(get_db), user=Depends(require_admin)
):
    if not body.kind.startswith("support_"):
        raise HTTPException(422, "Support source required")
    from app.notifications import slack_service

    try:
        if body.channel == "slack":
            plan = slack_service.prepare(db, body.kind, body.identifier, user.id)
        else:
            from app.notifications import slack_sources
            from app.notifications.models import NotificationPlan
            from app.notifications.service import digest, lock

            lock(db)
            fields = slack_sources.snapshot(db, body.kind, body.identifier)
            snapshot = {
                "support_staff_review": fields,
                "requested_channel": body.channel,
                "recipient_contract": "BLOCKED: independently verified staff recipient/purpose mapping required",
            }
            fingerprint = digest(snapshot)
            key = digest(["support-staff-review", fingerprint])
            plan = db.scalar(
                select(NotificationPlan).where(NotificationPlan.dedupe_key == key)
            )
            if not plan:
                plan = NotificationPlan(
                    dedupe_key=key,
                    kind="support_operator_notice",
                    severity=fields["severity"],
                    confidence="recorded",
                    status="draft",
                    target={},
                    evidence={"event_type": fields["event"]},
                    snapshot=snapshot,
                    fingerprint=fingerprint,
                    created_by=user.id,
                    due_at=now(),
                    message="Recorded support event requires staff review. Open the private support workspace; no customer data is included.",
                    slack_payload={},
                )
                db.add(plan)
                db.flush()
    except (ValueError, LookupError):
        raise HTTPException(409, "Verified support event unavailable") from None
    db.commit()
    return {
        "plan_id": plan.id,
        "status": plan.status,
        "channel": body.channel,
        "delivery_authorized": False,
        "next_step": "Independent Slack channel/source approval is required. Staff SMS/email drafts remain BLOCKED until a verified staff recipient/purpose contract exists; no fake customers, recipients or deliveries are created.",
    }
