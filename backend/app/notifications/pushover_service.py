"""Pushover on the canonical plans, deliveries, attempts and controls."""

from datetime import datetime, timedelta
from uuid import uuid4
import json
import re
from sqlalchemy import select, func
from app.core.config import settings
from app.models.entities import Incident, IncidentNote, User
from app.notifications.models import (
    NotificationPlan as Plan,
    NotificationDelivery as Delivery,
    NotificationAttempt as Attempt,
    NotificationCredential as Credential,
)
from app.notifications.pushover_models import PushoverIntegration as Integration, PushoverMessage as Message
from app.notifications.pushover_transport import KEY, NativePushover, PushoverFailure, message
from app.notifications.service import lock, clock, utc, digest, audit, policy
from app.notifications.controls import control_status, require_processing
from app.notifications.secrets import seal, unseal
from app.notifications import slack_sources as sources
from app.notifications.slack_service import RANK, topic

PROVIDER = "native_pushover"
OPEN = ("waiting", "cancel_requested")
ENDED = {"recovery", "incident_closed"}


def host_authorized():
    if not settings.pushover_native_transport_enabled or not settings.pushover_egress_approved or settings.offline_mode:
        raise ValueError("Independent native Pushover host authorization required")


def credentials(db):
    row = db.get(Credential, PROVIDER)
    try:
        if not row:
            raise ValueError()
        return json.loads(unseal(settings.notifications_vault_key_file, row.ciphertext))
    except (ValueError, OSError):
        raise ValueError("Private Pushover credentials unavailable") from None


def unresolved(db):
    """Submissions or receipts that still need the current credentials."""
    return bool(
        db.scalar(select(Attempt.id).join(Delivery).where(Delivery.channel == "pushover", Attempt.acceptance == "pending").limit(1))
        or db.scalar(select(Message.delivery_id).where(Message.receipt_state.in_(OPEN)).limit(1))
    )


def store_credentials(db, token, keys, actor):
    row = db.get(Integration, 1)
    if not row:
        raise ValueError("Configure Pushover first")
    if unresolved(db):
        raise ValueError("Wait for open submissions and emergency receipts before credential rotation")
    if set(keys) != set(row.config["recipients"]) or not all(re.fullmatch(KEY, v) for v in (token, *keys.values())):
        raise ValueError("Exact application token and one key per approved recipient required")
    try:
        sealed = seal(settings.notifications_vault_key_file, json.dumps({"token": token, "keys": keys}))
    except (ValueError, OSError):
        raise ValueError("Private credential key file unavailable") from None
    stored = db.get(Credential, PROVIDER)
    if stored:
        stored.ciphertext, stored.updated_at = sealed, clock()
    else:
        db.add(Credential(provider=PROVIDER, ciphertext=sealed))
    row.revision += 1
    row.live_authorized = False
    audit(db, actor, "pushover_credentials_rotated")


def ready(db):
    host_authorized()
    require_processing(db)
    r = db.get(Integration, 1)
    if not r or not r.config.get("enabled") or not r.live_authorized or not r.authorization_reference:
        raise ValueError("Pushover lacks independent live authorization")
    if set(credentials(db)["keys"]) != set(r.config["recipients"]):
        raise ValueError("Pushover recipients changed; store their keys again")
    return r


def on_call_enabled(db):
    r = db.get(Integration, 1)
    return bool(r and r.live_authorized and r.config.get("enabled") and r.config.get("on_call_enabled"))


def route(config, fields, staff_id=None):
    if staff_id is not None:
        found = next((a for a, r in config["recipients"].items() if r["user_id"] == staff_id), None)
        if not found:
            raise ValueError("The on-call staff member has no approved Pushover recipient")
        return found
    if fields["severity"] == "critical":
        return config["routes"]["critical"]
    return config["event_routes"].get(fields["event"], config["routes"][fields["severity"]])


def priority(config, fields):
    if fields["event"] in ENDED:
        return -1
    return {"info": -1, "warning": 0, "critical": config["critical_priority"]}[fields["severity"]]


def compose(fields, config, delivery_id):
    """The same reviewed, PII-free evidence Slack uses, within Pushover limits."""
    full = sources.payload(fields, {"dashboard_origin": config["dashboard_origin"], "mode": "webhook"}, delivery_id=delivery_id)
    lines = full["text"].split("\n")
    url = lines.pop().removeprefix("Private NOC: ")
    level = priority(config, fields)
    return message(
        title=lines[0][:250], text="\n".join(lines[1:])[:1024], priority=level,
        timestamp=int(datetime.fromisoformat(fields["detected_at"]).timestamp()),
        url=url, url_title="Open private NOC",
        retry=config["retry_seconds"] if level == 2 else None, expire=config["expire_seconds"] if level == 2 else None)


def prepare(db, kind, identifier, actor):
    lock(db)
    fields = sources.snapshot(db, kind, identifier)
    fingerprint = digest(fields)
    key = digest(["native-pushover", kind, str(identifier), fingerprint])
    p = db.scalar(select(Plan).where(Plan.dedupe_key == key))
    if p:
        return p
    p = Plan(
        dedupe_key=key, incident_id=fields["incident_id"], kind="update", severity=fields["severity"], confidence="recorded",
        status="draft", target={}, evidence={}, snapshot={PROVIDER: {"kind": kind, "identifier": str(identifier), "fields": fields}},
        fingerprint=fingerprint, created_by=actor, due_at=clock(),
        message="Internal Pushover evidence; no customer messaging", slack_payload={})
    db.add(p)
    db.flush()
    audit(db, actor, "pushover_draft_created", plan_id=p.id, source_kind=kind)
    return p


def active_admin(db, ident):
    u = db.get(User, ident) if ident else None
    return bool(u and u.is_active and u.role == "admin")


def approve(db, plan_id, actor, reference, fingerprint, *, staff_id=None):
    lock(db)
    r = ready(db)
    p = db.get(Plan, plan_id)
    source = p.snapshot.get(PROVIDER) if p else None
    if not source:
        raise LookupError()
    fields = sources.snapshot(db, source["kind"], source["identifier"])
    if p.fingerprint != digest(fields) or p.fingerprint != fingerprint:
        raise ValueError("Source changed; prepare and review again")
    if p.status not in {"draft", "approved"} or not active_admin(db, actor):
        raise ValueError("Active administrator and an open plan required")
    if RANK[fields["severity"]] < RANK[r.config["minimum_severity"]] and fields["event"] not in ENDED:
        raise ValueError("Below configured Pushover severity threshold")
    alias = route(r.config, fields, staff_id)
    if db.scalar(select(Delivery.id).where(Delivery.plan_id == p.id, Delivery.channel == "pushover", Delivery.recipient_key == alias)):
        raise ValueError("This exact event was already released to this recipient")
    d = Delivery(plan_id=p.id, channel="pushover", recipient_key=alias, next_attempt_at=clock())
    db.add(d)
    db.flush()
    db.add(Message(
        delivery_id=d.id, source_kind=source["kind"], source_identifier=source["identifier"], incident_id=fields["incident_id"],
        topic=topic(fields), priority=priority(r.config, fields), severity=fields["severity"], event=fields["event"],
        approval={"actor": actor, "reference": reference, "revision": r.revision, "fingerprint": fingerprint, "staff_id": staff_id}))
    p.status, p.approved_by, p.approved_at = "approved", actor, clock()
    audit(db, actor, "pushover_delivery_released", plan_id=p.id, delivery_id=d.id, recipient=alias)
    db.flush()
    return d


def validate(db, d, m, now):
    r = ready(db)
    p = db.get(Plan, d.plan_id)
    fields = sources.snapshot(db, m.source_kind, m.source_identifier, now)
    if (
        not active_admin(db, m.approval["actor"]) or p.status not in {"approved", "complete"}
        or m.approval["revision"] != r.revision or m.approval["fingerprint"] != p.fingerprint
        or digest(fields) != p.fingerprint or route(r.config, fields, m.approval["staff_id"]) != d.recipient_key
    ):
        raise ValueError("Pushover approval or source changed; review again")
    return r, fields


def recover(db, now):
    for a in db.scalars(
        select(Attempt).join(Delivery).where(Delivery.channel == "pushover", Attempt.acceptance == "pending", Attempt.lease_expires_at <= now)
        .with_for_update(of=Attempt, skip_locked=True).limit(100)
    ):
        d = db.get(Delivery, a.delivery_id)
        a.acceptance, a.outcome, a.updated_at = "unknown", "reconciliation_required", now
        d.state, d.last_error = "reconciliation_required", "pushover_worker_interrupted"
        audit(db, None, "pushover_claim_quarantined", delivery_id=d.id)


def cooling(db, d, m, config, now):
    """Suppress a repeat of one topic; escalation and recovery always pass."""
    for old, at in db.execute(
        select(Message, Attempt.created_at).join(Attempt, Attempt.delivery_id == Message.delivery_id)
        .join(Delivery, Delivery.id == Message.delivery_id)
        .where(Message.topic == m.topic, Message.delivery_id != d.id, Delivery.recipient_key == d.recipient_key,
               Attempt.acceptance.in_(["pending", "accepted", "unknown"]),
               Attempt.created_at >= now - timedelta(seconds=config["cooldown_seconds"]))
        .order_by(Attempt.created_at.desc()).limit(1)
    ):
        if RANK[m.severity] <= RANK[old.severity] and not (m.event in ENDED and old.event != m.event):
            return utc(at) + timedelta(seconds=config["cooldown_seconds"])
    return None


def reserve(db, now):
    lock(db)
    recover(db, now)
    controls = control_status(db)
    r = db.get(Integration, 1)
    if controls["paused"] or controls["emergency_disabled"] or not r or r.blocked_until and utc(r.blocked_until) > now:
        return None
    sent = db.scalar(select(func.count(Attempt.id)).join(Delivery).where(
        Delivery.channel == "pushover", Attempt.created_at >= now - timedelta(hours=1)))
    if sent >= r.config["max_per_hour"]:
        return None
    for d, m in db.execute(
        select(Delivery, Message).join(Message, Message.delivery_id == Delivery.id)
        .where(Delivery.channel == "pushover", Delivery.state.in_(["queued", "retry"]), Delivery.next_attempt_at <= now)
        .order_by(Message.priority.desc(), Delivery.id).limit(20).with_for_update(of=Delivery, skip_locked=True)
    ).all():
        try:
            r, _ = validate(db, d, m, now)
        except (ValueError, LookupError, OSError):
            d.state, d.last_error, d.completed_at = "suppressed", "pushover_approval_or_source_changed", now
            continue
        wait = cooling(db, d, m, r.config, now)
        if wait:
            d.next_attempt_at, d.last_error = wait, "pushover_topic_cooldown"
            continue
        a = Attempt(
            delivery_id=d.id, attempt=d.attempts + 1, outcome="submitted", acceptance="pending", claim_token=str(uuid4()),
            lease_expires_at=now + timedelta(minutes=2), config_revision=r.revision, created_at=now, updated_at=now)
        d.state = "submitted"
        d.attempts += 1
        db.add(a)
        db.flush()
        audit(db, None, "pushover_claim_committed_before_io", delivery_id=d.id, attempt_id=a.id)
        return a.id
    return None


def finish(db, identifier, *, result=None, error=None, now=None):
    now = now or clock()
    lock(db)
    a = db.scalar(select(Attempt).where(Attempt.id == identifier).with_for_update())
    if a.acceptance != "pending":
        return
    d, r = db.get(Delivery, a.delivery_id), db.get(Integration, 1)
    m = db.get(Message, d.id)
    a.updated_at = now
    if error:
        a.acceptance = "not_accepted" if error.rejected else "unknown"
        a.outcome = d.last_error = r.health = error.code
        if error.code == "quota_exhausted":
            # Monthly allowance; Pushover states when it resets.
            r.blocked_until = max(error.reset_at or now + timedelta(hours=1), now + timedelta(minutes=5))
            d.state, d.next_attempt_at = "retry", r.blocked_until
        elif error.code == "connection_failed" and d.attempts < policy(db).max_attempts:
            d.state, d.next_attempt_at = "retry", now + timedelta(seconds=min(900, 30 * 2 ** (d.attempts - 1)))
        elif error.rejected:
            # A refused request will be refused again; repeating it risks a block.
            d.state, d.completed_at = "dead_letter", now
        else:
            d.state = "reconciliation_required"
    else:
        a.acceptance = a.outcome = d.state = "accepted"
        a.provider_message_id = d.provider_receipt = result.request
        d.provider_status, d.provider_status_at, d.completed_at, d.last_error = "accepted_by_pushover", now, now, None
        r.last_submission_at, r.health = now, "submission_verified"
        if result.remaining is not None:
            r.quota_remaining = result.remaining
        if result.receipt:
            m.receipt, m.receipt_state = result.receipt, "waiting"
            m.expires_at, m.next_poll_at = now + timedelta(seconds=r.config["expire_seconds"]), now + timedelta(seconds=30)
    audit(db, None, "pushover_attempt_completed", delivery_id=d.id, attempt_id=a.id, state=d.state, acceptance=a.acceptance)
    db.flush()


def run_batch(factory, *, transport=None, now=None, limit=20):
    host_authorized()
    if not 1 <= limit <= 100:
        raise ValueError("Bounded Pushover batch required")
    count, client = 0, None
    try:
        for _ in range(limit):
            with factory() as db:
                identifier = reserve(db, now or clock())
                db.commit()
            if identifier is None:
                break
            result = error = None
            try:
                with factory() as db:
                    a = db.get(Attempt, identifier)
                    d = db.get(Delivery, a.delivery_id)
                    r, fields = validate(db, d, db.get(Message, d.id), now or clock())
                    secret = credentials(db)
                    body, key = compose(fields, r.config, d.id), secret["keys"][d.recipient_key]
                    client = client or NativePushover(secret["token"], transport=transport, authorized=True)
            except (ValueError, LookupError, OSError):
                error = PushoverFailure("local_validation_failed", rejected=True)
            if not error:
                try:
                    result = client.send(key, body)
                except PushoverFailure as failure:
                    error = failure
                except Exception:
                    error = PushoverFailure()
            with factory() as db:
                finish(db, identifier, result=result, error=error, now=now)
                db.commit()
            count += 1
    finally:
        if client:
            client.__exit__(None, None, None)
    return {"processed": count, "provider": "pushover", "no_exactly_once_guarantee": True}


def ended(db, m, now):
    """The condition is over or already owned, so repeating the alarm is noise."""
    incident = db.get(Incident, m.incident_id) if m.incident_id else None
    if incident and (incident.acknowledged_at or incident.status in {"resolved", "closed"}):
        return True
    try:
        return sources.snapshot(db, m.source_kind, m.source_identifier, now)["event"] in ENDED
    except LookupError:
        return True
    except ValueError:
        return False


def request_cancel(db, delivery_id, actor, reference):
    lock(db)
    m = db.get(Message, delivery_id)
    d = db.get(Delivery, delivery_id)
    if not m:
        raise LookupError()
    if d.state in {"queued", "retry"}:
        d.state, d.last_error, d.completed_at = "suppressed", "operator_cancelled", clock()
    elif m.receipt_state == "waiting":
        m.receipt_state, m.next_poll_at = "cancel_requested", clock()
    else:
        raise ValueError("No unsent message or open emergency alarm to cancel")
    audit(db, actor, "pushover_cancel_requested", delivery_id=d.id, reference=reference)
    return {"delivery_state": d.state, "receipt_state": m.receipt_state}


def follow(factory, *, transport=None, now=None, limit=20):
    """Read acknowledgements and stop alarms that no longer apply.

    Receipts are polled: Pushover does not sign its callback, so no public
    receiver is offered.
    """
    host_authorized()
    fixed, processed = now, 0
    with factory() as db:
        lock(db)
        if control_status(db)["emergency_disabled"]:
            return {"processed": 0}
        now = fixed or clock()
        rows = list(db.scalars(select(Message).where(Message.receipt_state.in_(OPEN), Message.next_poll_at <= now)
                               .order_by(Message.next_poll_at).limit(limit).with_for_update(skip_locked=True)))
        if not rows:
            db.commit()
            return {"processed": 0}
        work = []
        for m in rows:
            if m.receipt_state == "waiting" and ended(db, m, now):
                m.receipt_state = "cancel_requested"
            # Claim before I/O: another worker sees this receipt as not due.
            m.next_poll_at = now + timedelta(seconds=30)
            work.append((m.delivery_id, m.receipt, m.receipt_state))
        try:
            secret = credentials(db)
        except ValueError:
            db.commit()
            return {"processed": 0, "status": "credentials_unavailable"}
        db.commit()
    with NativePushover(secret["token"], transport=transport, authorized=True) as client:
        for delivery_id, receipt, state in work:
            status, code = None, None
            try:
                status = client.receipt(receipt)
                if state == "cancel_requested" and not status.acknowledged and not status.expired:
                    client.cancel(receipt)
                    code = "cancelled"
            except PushoverFailure as failure:
                code = "missing" if failure.code == "not_found" else "failed"
            with factory() as db:
                lock(db)
                settle(db, delivery_id, status, code, secret["keys"], fixed or clock())
                db.commit()
            processed += 1
    return {"processed": processed}


def settle(db, delivery_id, status, code, keys, now):
    m = db.scalar(select(Message).where(Message.delivery_id == delivery_id).with_for_update())
    if m.receipt_state not in OPEN:
        return
    if status and status.acknowledged:
        m.receipt_state, m.acknowledged_at = "acknowledged", status.acknowledged_at or now
        r = db.get(Integration, 1)
        alias = next((a for a, k in keys.items() if k == status.acknowledged_by), None)
        mapped = (r.config["recipients"].get(alias) or {}).get("user_id")
        user = db.get(User, mapped) if mapped else None
        incident = db.scalar(select(Incident).where(Incident.id == m.incident_id).with_for_update()) if m.incident_id else None
        if user and user.is_active:
            m.acknowledged_by = user.id
            if incident and incident.status not in {"resolved", "closed"} and not incident.acknowledged_at:
                incident.acknowledged_at = m.acknowledged_at
                if incident.status == "open":
                    incident.status = "acknowledged"
                incident.revision += 1
                db.add(IncidentNote(incident_id=incident.id, user_id=user.id, body="Acknowledged through a verified Pushover receipt."))
        # A group member without a mapping proves receipt, not NOC responsibility.
    elif code == "cancelled":
        m.receipt_state = "cancelled"
    elif status and status.expired:
        m.receipt_state = "expired"
    elif code == "missing" or m.expires_at and utc(m.expires_at) + timedelta(days=1) < now:
        m.receipt_state = "unknown"
    else:
        return
    m.next_poll_at = None
    audit(db, m.acknowledged_by, "pushover_receipt_" + m.receipt_state, delivery_id=delivery_id)
