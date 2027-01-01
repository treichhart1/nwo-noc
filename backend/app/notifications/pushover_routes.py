"""Private Pushover administrator APIs; there is no public callback receiver."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from app.api.deps import require_admin
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import User
from app.notifications import pushover_service as service
from app.notifications.models import NotificationCredential as Credential, NotificationDelivery as Delivery
from app.notifications.pushover_contracts import PushoverCancel, PushoverConfig, PushoverCredentials
from app.notifications.pushover_models import PushoverIntegration as Integration, PushoverMessage as Message
from app.notifications.routes import tx
from app.notifications.service import audit, lock
from app.notifications.slack_contracts import EVENTS, SlackApproval, SlackSourceRequest

router = APIRouter(prefix="/api/notifications/pushover", tags=["Native Pushover"], dependencies=[Depends(require_admin)])


def read(db, fn):
    """Reads take no notification lock, so an open page never blocks delivery work."""
    try:
        return fn()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, "Notification storage unavailable") from None


@router.get("")
def status(db=Depends(get_db)):
    def load():
        r = db.get(Integration, 1)
        return {
            "host_transport_enabled": settings.pushover_native_transport_enabled,
            "host_worker_enabled": settings.pushover_native_worker_enabled,
            "configuration": r.config if r else None,
            "revision": r.revision if r else None,
            "live_authorized": bool(r and r.live_authorized),
            "authorization_reference": r.authorization_reference if r else None,
            "health": r.health if r else "not_configured",
            "last_submission_at": r.last_submission_at if r else None,
            "quota_remaining": r.quota_remaining if r else None,
            "blocked_until": r.blocked_until if r else None,
            "credentials_configured": db.get(Credential, service.PROVIDER) is not None,
            "events": sorted(EVENTS),
            "counts": dict(db.execute(select(Delivery.state, func.count()).where(Delivery.channel == "pushover").group_by(Delivery.state)).all()),
            "open_emergency_receipts": db.scalar(select(func.count()).select_from(Message).where(Message.receipt_state.in_(service.OPEN))),
        }

    return read(db, load)


@router.put("/configuration")
def configure(body: PushoverConfig, db=Depends(get_db), user=Depends(require_admin)):
    def save():
        lock(db)
        if service.unresolved(db):
            raise ValueError("Wait for open submissions and emergency receipts before changing configuration")
        for item in body.recipients.values():
            staff = db.get(User, item.user_id) if item.user_id else None
            if item.user_id and (not staff or not staff.is_active or staff.role not in {"admin", "operator", "technician"}):
                raise ValueError("Active permitted NOC user required for each mapped recipient")
        r = db.get(Integration, 1)
        if not r:
            r = Integration(id=1, config={}, revision=0)
            db.add(r)
        r.config = body.model_dump()
        r.revision += 1
        r.live_authorized = False
        r.health = "configuration_changed"
        audit(db, user.id, "pushover_configuration_saved", revision=r.revision)
        return {"revision": r.revision, "live_authorized": False, "messages_sent": 0}

    return tx(db, save)


@router.put("/credentials")
def store(body: PushoverCredentials, db=Depends(get_db), user=Depends(require_admin)):
    def save():
        lock(db)
        service.store_credentials(db, body.application_token.get_secret_value(),
                                  {k: v.get_secret_value() for k, v in body.recipient_keys.items()}, user.id)
        return {"credentials_configured": True, "live_authorized": False, "messages_sent": 0}

    return tx(db, save)


@router.post("/authorize")
def activate(body: SlackApproval, db=Depends(get_db), user=Depends(require_admin)):
    def save():
        if not body.confirm:
            raise ValueError("Explicit sender and recipient authorization required")
        r = db.get(Integration, 1)
        if not r:
            raise LookupError()
        r.live_authorized, r.authorization_reference = True, body.reference
        db.flush()
        service.ready(db)
        audit(db, user.id, "pushover_provider_authorized", revision=r.revision, reference=body.reference)
        return {"live_authorized": True, "messages_sent": 0}

    return tx(db, save)


@router.post("/disable")
def disable(db=Depends(get_db), user=Depends(require_admin)):
    def save():
        r = db.get(Integration, 1)
        if r:
            r.live_authorized = False
        audit(db, user.id, "pushover_sending_disabled")
        return {"live_authorized": False, "open_receipts_still_followed": True}

    return tx(db, save)


@router.post("/preview")
def preview(body: SlackSourceRequest, db=Depends(get_db), user=Depends(require_admin)):
    def load():
        p = service.prepare(db, body.kind, body.identifier, user.id)
        fields = p.snapshot[service.PROVIDER]["fields"]
        r = db.get(Integration, 1)
        return {
            "plan_id": p.id, "fingerprint": p.fingerprint, "status": p.status,
            "recipient": service.route(r.config, fields) if r else None,
            "message": service.compose(fields, r.config, 0) if r else None,
            "messages_sent": 0,
        }

    return tx(db, load)


@router.post("/plans/{identifier}/authorize")
def approve(identifier: int, body: SlackApproval, db=Depends(get_db), user=Depends(require_admin)):
    def save():
        if not body.confirm or not body.fingerprint:
            raise ValueError("Review the exact internal event fingerprint before live release")
        d = service.approve(db, identifier, user.id, body.reference, body.fingerprint)
        return {"delivery_id": d.id, "state": d.state, "recipient": d.recipient_key, "messages_sent": 0}

    return tx(db, save)


@router.get("/deliveries")
def deliveries(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000), db=Depends(get_db)):
    return read(db, lambda: {"items": [
        {
            "id": d.id, "plan_id": d.plan_id, "recipient": d.recipient_key, "event": m.event, "severity": m.severity,
            "priority": m.priority, "state": d.state, "error": d.last_error, "attempts": d.attempts,
            "receipt_state": m.receipt_state, "expires_at": m.expires_at, "acknowledged_at": m.acknowledged_at,
            "acknowledged_by": m.acknowledged_by, "incident_id": m.incident_id, "created_at": m.created_at,
        }
        for d, m in db.execute(select(Delivery, Message).join(Message, Message.delivery_id == Delivery.id)
                               .order_by(Delivery.id.desc()).offset(offset).limit(limit))
    ]})


@router.post("/deliveries/{identifier}/cancel")
def cancel(identifier: int, body: PushoverCancel, db=Depends(get_db), user=Depends(require_admin)):
    def stop():
        if not body.confirm:
            raise ValueError("Explicit cancellation required")
        return service.request_cancel(db, identifier, user.id, body.reference)

    return tx(db, stop)
