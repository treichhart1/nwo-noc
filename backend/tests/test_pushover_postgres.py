"""Pushover on the canonical queue: real PostgreSQL, mocked HTTP, nothing sent."""
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models.entities import AuditLog, IncidentNote, User
from app.notifications import pushover_service as service, slack_sources
from app.notifications.controls import NotificationControl, emergency_disable
from app.notifications.models import NotificationAttempt as Attempt, NotificationCredential as Credential, NotificationDelivery as Delivery
from app.notifications.pushover_models import PushoverIntegration, PushoverMessage
from app.notifications.sms_service import recover_claims
from test_notifications import NOW, api, network
from test_powercode_customers import imported, inventory
from test_pushover_native import RECEIPT, REQUEST, TOKEN, config
from test_rf_postgres_integration import postgres_db

KEYS = {"noc": "n" * 30, "chief": "c" * 30}


@pytest.fixture
def native(network, tmp_path, monkeypatch):
    x = network
    key = tmp_path / "vault"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    for name, value in {"notifications_vault_key_file": str(key), "offline_mode": False, "pushover_native_transport_enabled": True,
                        "pushover_egress_approved": True, "rf_scheduler_spool_dir": str(tmp_path / "spool")}.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(service, "clock", lambda: NOW)
    monkeypatch.setattr(slack_sources, "clock", lambda: NOW)
    x.row = PushoverIntegration(id=1, config=service_config(x), revision=1, live_authorized=False)
    x.db.add(x.row)
    x.db.flush()
    service.store_credentials(x.db, TOKEN, KEYS, x.admin.id)
    x.row.live_authorized, x.row.authorization_reference = True, "SYN-AUTHORIZED"
    x.db.flush()
    x.factory = lambda: Session(bind=x.db.connection(), join_transaction_mode="create_savepoint")

    def release(**kwargs):
        plan = service.prepare(x.db, "incident", str(x.incident.id), x.admin.id)
        delivery = service.approve(x.db, plan.id, x.admin.id, "SYN-EVENT", plan.fingerprint, **kwargs)
        x.db.commit()
        return delivery.id

    x.release = release
    x.sent = []

    def handle(request):
        x.sent.append(request)
        return x.answer(request) if x.answer else accepted(request)

    x.answer = None
    x.transport = httpx.MockTransport(handle)
    x.run = lambda now=NOW, **kw: service.run_batch(x.factory, transport=x.transport, now=now, **kw)
    x.follow = lambda now: service.follow(x.factory, transport=x.transport, now=now)

    def state(ident):
        x.db.expire_all()
        return x.db.get(Delivery, ident), x.db.get(PushoverMessage, ident)

    x.state = state
    x.db.commit()
    return x


def service_config(x):
    from app.notifications.pushover_contracts import PushoverConfig
    return PushoverConfig(**config(recipients={"noc": {}, "chief": {"user_id": x.admin.id}}, on_call_enabled=True)).model_dump()


def accepted(request, **values):
    return httpx.Response(200, json={"status": 1, "request": REQUEST, "receipt": RECEIPT, **values}, headers={"X-Limit-App-Remaining": "9000"})


def test_emergency_is_submitted_once_with_private_evidence_only(native):
    x = native
    ident = x.release()
    assert x.run()["processed"] == 1
    delivery, message = x.state(ident)
    assert delivery.state == "accepted" and delivery.provider_receipt == REQUEST and message.receipt_state == "waiting" and message.priority == 2
    form = {k: v[0] for k, v in parse_qs(x.sent[0].content.decode()).items()}
    assert form["user"] == KEYS["chief"] and form["priority"] == "2" and form["retry"] == "60" and form["url"].startswith("https://noc.example.invalid/")
    text = form["title"] + form["message"]
    assert all(private not in text for private in (x.account.name, x.account.phone or "none-recorded", x.account.email or "none-recorded"))
    assert x.run(NOW + timedelta(hours=2))["processed"] == 0 and len(x.sent) == 1
    assert x.db.get(PushoverIntegration, 1).quota_remaining == 9000


def test_claim_is_committed_before_the_request(native):
    x = native
    ident = x.release()

    def answer(request):
        with x.factory() as observer:
            attempt = observer.scalar(select(Attempt).where(Attempt.delivery_id == ident))
            assert attempt.acceptance == "pending" and attempt.claim_token and attempt.lease_expires_at
        return accepted(request)

    x.answer = answer
    x.run()
    assert x.state(ident)[0].state == "accepted"


@pytest.mark.parametrize("answer,state,acceptance,resend", [
    (httpx.Response(500), "reconciliation_required", "unknown", False),
    (httpx.Response(200, text="?"), "reconciliation_required", "unknown", False),
    (httpx.Response(400, json={"status": 0}), "dead_letter", "not_accepted", False),
    (httpx.ReadTimeout("x"), "reconciliation_required", "unknown", False),
    (httpx.ConnectError("x"), "retry", "not_accepted", True),
])
def test_only_a_proven_non_submission_is_retried(native, answer, state, acceptance, resend):
    x = native
    ident = x.release()

    def respond(_):
        if isinstance(answer, Exception):
            raise answer
        return answer

    x.answer = respond
    x.run()
    delivery, _ = x.state(ident)
    attempt = x.db.scalar(select(Attempt).where(Attempt.delivery_id == ident))
    assert (delivery.state, attempt.acceptance) == (state, acceptance)
    x.answer = None
    x.run(NOW + timedelta(minutes=20))
    assert (len(x.sent) == 2) is resend


def test_monthly_quota_blocks_the_provider_until_its_reset(native):
    x = native
    ident = x.release()
    reset = int((NOW + timedelta(days=3)).timestamp())
    x.answer = lambda _: httpx.Response(429, json={"status": 0}, headers={"X-Limit-App-Reset": str(reset)})
    x.run()
    assert x.state(ident)[0].state == "retry"
    x.answer = None
    assert x.run(NOW + timedelta(days=2))["processed"] == 0 and len(x.sent) == 1


def test_interrupted_worker_is_quarantined_not_resent(native):
    x = native
    ident = x.release()
    with x.factory() as db:
        assert service.reserve(db, NOW)
        db.commit()
    assert x.run(NOW + timedelta(minutes=5))["processed"] == 0
    assert x.state(ident)[0].state == "reconciliation_required" and not x.sent


@pytest.mark.parametrize("control", ["paused", "emergency_disabled"])
def test_shared_controls_stop_pushover(native, control):
    x = native
    x.release()
    if control == "paused":
        row = x.db.get(NotificationControl, 1) or NotificationControl(id=1)
        row.paused = True
        x.db.add(row)
        x.db.commit()
    else:
        emergency_disable()
    assert x.run()["processed"] == 0 and not x.sent


@pytest.mark.parametrize("change", ["revision", "recovered", "revoked", "administrator"])
def test_approval_is_void_after_any_reviewed_fact_changes(native, change):
    x = native
    ident = x.release()
    if change == "revision":
        x.row.revision += 1
    elif change == "recovered":
        x.incident.severity = "warning"
    elif change == "revoked":
        x.row.live_authorized = False
    else:
        x.admin.is_active = False
    x.db.commit()
    x.run()
    assert x.state(ident)[0].state == "suppressed" and not x.sent


def submitted(x):
    ident = x.release()
    x.run()
    x.sent.clear()
    return ident


def test_mapped_acknowledgement_acknowledges_the_canonical_incident(native):
    x = native
    ident = submitted(x)
    at = (NOW + timedelta(minutes=2)).replace(microsecond=0)
    x.answer = lambda r: accepted(r, acknowledged=1, acknowledged_at=int(at.timestamp()), acknowledged_by=KEYS["chief"], expired=0)
    assert x.follow(NOW + timedelta(seconds=5))["processed"] == 0  # Not due: at most one lookup in 30 seconds.
    assert x.follow(at + timedelta(seconds=1))["processed"] == 1
    _, message = x.state(ident)
    assert (message.receipt_state, message.acknowledged_by, message.acknowledged_at) == ("acknowledged", x.admin.id, at)
    assert x.incident.status == "acknowledged" and x.incident.acknowledged_at == at
    assert x.db.scalar(select(IncidentNote.body).where(IncidentNote.incident_id == x.incident.id)).startswith("Acknowledged through")
    assert x.follow(at + timedelta(hours=1))["processed"] == 0


def test_unmapped_group_acknowledgement_never_assumes_responsibility(native):
    x = native
    ident = submitted(x)
    x.answer = lambda r: accepted(r, acknowledged=1, acknowledged_at=int(NOW.timestamp()), acknowledged_by="z" * 30, expired=0)
    x.follow(NOW + timedelta(minutes=1))
    _, message = x.state(ident)
    assert message.receipt_state == "acknowledged" and message.acknowledged_by is None and x.incident.acknowledged_at is None


@pytest.mark.parametrize("why", ["acknowledged_elsewhere", "resolved", "operator"])
def test_alarm_is_cancelled_when_it_no_longer_applies(native, why):
    x = native
    ident = submitted(x)
    if why == "acknowledged_elsewhere":
        x.incident.acknowledged_at = NOW
    elif why == "resolved":
        x.incident.status = "resolved"
    else:
        service.request_cancel(x.db, ident, x.admin.id, "SYN-CANCEL")
    x.db.commit()
    x.answer = lambda r: accepted(r, acknowledged=0, acknowledged_at=0, expired=0)
    x.follow(NOW + timedelta(minutes=1))
    assert x.state(ident)[1].receipt_state == "cancelled"
    assert [r.url.path.rsplit("/", 1)[1] for r in x.sent] == [RECEIPT + ".json", "cancel.json"]


@pytest.mark.parametrize("answer,at,state", [
    (httpx.Response(200, json={"status": 1, "acknowledged": 0, "expired": 1}), timedelta(minutes=31), "expired"),
    (httpx.Response(404, json={"status": 0}), timedelta(minutes=1), "unknown"),
    (httpx.Response(503), timedelta(minutes=1), "waiting"),
])
def test_receipt_endings_and_outages(native, answer, at, state):
    x = native
    ident = submitted(x)
    x.answer = lambda _: answer
    x.follow(NOW + at)
    assert x.state(ident)[1].receipt_state == state and x.incident.acknowledged_at is None


def test_on_call_staff_route_and_unmapped_staff(native):
    x = native
    assert x.state(x.release(staff_id=x.admin.id))[0].recipient_key == "chief"
    other = User(username="syn-tech", email="syn-tech@example.invalid", password_hash=hash_password("synthetic-only-tech"), role="technician", is_active=True)
    x.db.add(other)
    x.db.flush()
    plan = service.prepare(x.db, "incident", str(x.incident.id), x.admin.id)
    with pytest.raises(ValueError):
        service.approve(x.db, plan.id, x.admin.id, "SYN", plan.fingerprint, staff_id=other.id)


def test_other_provider_recovery_does_not_touch_pushover_claims(native):
    x = native
    ident = x.release()
    with x.factory() as db:
        service.reserve(db, NOW)
        db.commit()
    with x.factory() as db:
        recover_claims(db, NOW + timedelta(minutes=10))
        db.commit()
    assert x.state(ident)[0].state == "submitted"


def test_credentials_are_sealed_and_rotation_waits_for_open_alarms(native):
    x = native
    row = x.db.get(Credential, service.PROVIDER)
    assert TOKEN not in str(row.ciphertext) and KEYS["noc"] not in str(row.ciphertext)
    submitted(x)
    with pytest.raises(ValueError, match="emergency receipts"):
        service.store_credentials(x.db, TOKEN, KEYS, x.admin.id)


def test_administration_api_end_to_end_without_secrets(native):
    from fastapi.testclient import TestClient
    from app.core.database import get_db
    from app.main import app
    x = native
    app.dependency_overrides[get_db] = lambda: x.db
    h = {"Authorization": "Bearer " + create_access_token(x.admin.username, user_id=x.admin.id)}
    base = "/api/notifications/pushover"
    try:
        with TestClient(app) as client:
            body = service_config(x) | {"minimum_severity": "critical"}
            assert client.put(base + "/configuration", json=body, headers=h).json()["live_authorized"] is False
            source = {"kind": "incident", "identifier": str(x.incident.id)}
            preview = client.post(base + "/preview", json=source, headers=h)
            assert preview.status_code == 200, preview.text
            keys = client.put(base + "/credentials", json={"application_token": TOKEN, "recipient_keys": KEYS}, headers=h)
            assert keys.status_code == 200 and TOKEN not in keys.text
            assert client.post(base + "/authorize", json={"confirm": True, "reference": "SYN-GO"}, headers=h).json()["live_authorized"] is True
            text = client.get(base, headers=h).text + client.get(base + "/deliveries", headers=h).text + preview.text
            assert TOKEN not in text and KEYS["noc"] not in text and "ciphertext" not in text
            assert client.post(base + "/disable", headers=h).json()["live_authorized"] is False
            for role in ("operator", "technician", "viewer"):
                user = User(username=f"po-{role}", email=f"po-{role}@example.invalid", password_hash=hash_password("synthetic-only-role"), role=role, is_active=True)
                x.db.add(user)
                x.db.commit()
                other = {"Authorization": "Bearer " + create_access_token(user.username, user_id=user.id)}
                for method, path in (("GET", ""), ("PUT", "/configuration"), ("PUT", "/credentials"), ("POST", "/authorize"), ("POST", "/disable"), ("GET", "/deliveries")):
                    assert client.request(method, base + path, headers=other, json=None if method == "GET" else {}).status_code == 403
            assert client.get(base).status_code == 401
    finally:
        app.dependency_overrides.clear()
    actions = set(x.db.scalars(select(AuditLog.action).where(AuditLog.action.like("%pushover%"))))
    assert len(actions) >= 4 and not x.sent
