"""Actual PostgreSQL ticket lifecycle, role isolation and deterministic schedules."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy import select, text
from fastapi import HTTPException
from app.customer_support import workspace
from app.customer_support.models import Ticket, TicketActivity, now
from app.customer_support.channel_contracts import SupportConfig, ServiceHours
from app.customer_support.availability import availability
from app.customer_support.contracts import Message
from app.signup import crypto
from test_support_conversations import context, pg_database as base_pg_database


@pytest.fixture
def pg_database():
    yield from base_pg_database.__wrapped__()


@pytest.fixture
def ticket(context):
    f, ids, _ = context
    with f.begin() as db:
        from app.models.entities import User

        user = db.get(User, ids["user"])
        row = Ticket(
            submission_key=str(uuid4()),
            digest="synthetic",
            reference="NWO-" + uuid4().hex,
            customer_id=ids["customer"],
            service_id=ids["service"],
            status="open",
            priority="normal",
        )
        crypto.initialize(
            row, {"issue": "No internet", "notes": "Synthetic private customer notes"}
        )
        db.add(row)
        db.flush()
        ref = row.reference
    return f, ids, ref


def test_full_lifecycle_idempotency_and_immutable_history(ticket):
    f, ids, ref = ticket
    from app.models.entities import User

    with f.begin() as db:
        user = db.get(User, ids["user"])
        r = workspace.scope(db, ref, user, lock=True)
        for state in [
            "assigned",
            "in_progress",
            "waiting_customer",
            "waiting_technician",
            "scheduled_service_visit",
            "resolved",
            "closed",
            "reopened",
        ]:
            b = workspace.Review(
                revision=r.revision,
                status=state,
                assigned_to=user.id,
                note="Synthetic reviewed transition",
                resolution_category="other",
                visit_at=now() + timedelta(days=1),
            )
            workspace.review(db, r, b, user)
            db.flush()
            revision = r.revision
            workspace.review(db, r, b, user)
            assert r.revision == revision
        assert r.closed_at is None and r.status == "reopened"
        assert (
            len(
                list(
                    db.scalars(
                        select(TicketActivity).where(TicketActivity.reference == ref)
                    )
                )
            )
            == 8
        )
        assert "Synthetic reviewed transition" not in db.scalar(
            text(
                "SELECT ciphertext FROM support_ticket_activity WHERE reference=:r LIMIT 1"
            ),
            {"r": ref},
        )
        with pytest.raises(Exception):
            with db.begin_nested():
                db.execute(
                    text(
                        "UPDATE support_ticket_activity SET kind='tampered' WHERE reference=:r"
                    ),
                    {"r": ref},
                )


def test_revision_and_assignee_and_resolution_validation(ticket):
    f, ids, ref = ticket
    from app.models.entities import User

    with f.begin() as db:
        u = db.get(User, ids["user"])
        r = workspace.scope(db, ref, u, lock=True)
        for body, code in [
            ({"revision": 99, "status": "assigned", "assigned_to": u.id}, 409),
            ({"revision": 1, "status": "assigned"}, 422),
            ({"revision": 1, "status": "resolved"}, 422),
            ({"revision": 1, "status": "reopened"}, 409),
        ]:
            with pytest.raises(HTTPException) as e:
                workspace.review(
                    db, r, workspace.Review(note="Synthetic reviewed action", **body), u
                )
            assert e.value.status_code == code


@pytest.mark.parametrize("role", ["viewer", "technician"])
def test_unassigned_ticket_cannot_be_read_by_unprivileged_user(ticket, role):
    from types import SimpleNamespace

    f, ids, ref = ticket
    with f() as db:
        with pytest.raises(HTTPException):
            workspace.scope(db, ref, SimpleNamespace(id=99999, role=role))


def test_customer_confirm_and_reopen_same_canonical_ticket(ticket):
    from types import SimpleNamespace

    f, ids, ref = ticket
    with f.begin() as db:
        r = db.scalar(select(Ticket).where(Ticket.reference == ref))
        r.status = "resolved"
        r.resolved_at = now()
        db.flush()
        c = SimpleNamespace(
            ticket_reference=ref, customer_id=r.customer_id, service_id=r.service_id
        )
        b = Message(
            request_key=uuid4(),
            topic="No internet",
            text="It works",
            ticket_feedback="confirmed",
            satisfaction=5,
        )
        assert "recorded" in workspace.customer_feedback(db, c, b)
        b = Message(
            request_key=uuid4(),
            topic="No internet",
            text="Still not fixed",
            ticket_feedback="unresolved",
        )
        assert "reopened" in workspace.customer_feedback(db, c, b)
        db.flush()
        assert (
            r.status == "reopened"
            and db.scalar(
                select(Ticket.reference).where(
                    Ticket.service_id == r.service_id, Ticket.closed_at.is_(None)
                )
            )
            == ref
        )
        c.customer_id = -1
        assert "No verified ticket" in workspace.customer_feedback(db, c, b)


@pytest.mark.parametrize(
    "day,expected",
    [
        (datetime(2026, 12, 7, 15, tzinfo=timezone.utc), True),
        (datetime(2026, 12, 6, 15, tzinfo=timezone.utc), False),
        (datetime(2026, 12, 25, 15, tzinfo=timezone.utc), False),
    ],
)
def test_business_holidays_weekends(day, expected):
    from datetime import date

    cfg = SupportConfig(schedule_enabled=True, holidays=[date(2026, 12, 25)])
    state = availability(cfg, day)
    assert (
        state["human_office_hours"] == expected
        and state["response_time_promised"] is False
    )


def test_invalid_schedule_and_unsafe_message_rejected():
    with pytest.raises(ValueError):
        ServiceHours(start=20, end=8)
    with pytest.raises(ValueError):
        SupportConfig(after_hours_message="Contact router at 10.0.0.1")


def test_workspace_api_metrics_and_technician_scope(ticket, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import current_user
    from app.core.database import get_db
    from app.models.entities import User
    from types import SimpleNamespace

    f, ids, ref = ticket

    def sessions():
        with f() as db:
            yield db

    with f() as db:
        user = db.get(User, ids["user"])
        db.expunge(user)
    monkeypatch.setitem(app.dependency_overrides, get_db, sessions)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: user)
    with TestClient(app) as client:
        r = client.get("/api/customer-support/workspace")
        assert r.status_code == 200, r.text
        assert any(t["reference"] == ref for t in r.json()["tickets"])
        r = client.get("/api/customer-support/workspace/analytics")
        assert r.status_code == 200, r.text
        assert (
            r.json()["average_first_staff_response_seconds"] is None
            and r.json()["ai_confirmed_resolutions"] is None
        )
        detail = client.get("/api/customer-support/workspace/tickets/" + ref)
        assert detail.status_code == 200, detail.text
    monkeypatch.setitem(
        app.dependency_overrides,
        current_user,
        lambda: SimpleNamespace(
            id=99999, role="technician", username="synthetic-unassigned"
        ),
    )
    with TestClient(app) as client:
        assert (
            client.get("/api/customer-support/workspace/tickets/" + ref).status_code
            == 404
        )
        assert (
            client.get("/api/customer-support/workspace/analytics").json()[
                "open_requests"
            ]
            == 0
        )
        assert client.get("/api/customer-support/workspace").json()["tickets"] == []


def test_support_slack_draft_carries_no_customer_data(ticket):
    import json
    from app.notifications import slack_sources, slack_service
    from app.notifications.models import NotificationDelivery

    f, ids, ref = ticket
    with f.begin() as db:
        fields = slack_sources.snapshot(db, "support_ticket", ref)
        assert fields["event"] == "support_unresolved"
        value = json.dumps(fields)
        assert (
            "Synthetic private customer" not in value
            and "notes" not in value
            and "10.254." not in value
        )
        plan = slack_service.prepare(db, "support_ticket", ref, ids["user"])
        db.flush()
        assert plan.status == "draft" and plan.approved_by is None
        assert (
            db.scalar(
                select(NotificationDelivery.id).where(
                    NotificationDelivery.plan_id == plan.id
                )
            )
            is None
        )
        assert (
            slack_service.prepare(db, "support_ticket", ref, ids["user"]).id == plan.id
        )


def test_after_hours_followup_keeps_outage_authority(context):
    from app.customer_support.availability import apply_availability
    from app.customer_support.channel_models import SupportPolicy
    from app.customer_support.models import Conversation

    f, ids, _ = context
    with f.begin() as db:
        db.add(
            SupportPolicy(
                id=1,
                revision=1,
                config=SupportConfig(schedule_enabled=True, weekly_hours={}).model_dump(
                    mode="json"
                ),
            )
        )
        c = db.get(Conversation, ids["conversation"])
        answer = apply_availability(
            db,
            c,
            {
                "text": "Confirmed incident. No approved restoration time.",
                "step": "known_outage",
                "ai_status": "not_requested",
            },
            now(),
        )
        assert answer["step"] == "known_outage" and answer["text"].startswith(
            "Confirmed incident."
        )
        from app.customer_support.engine import operator_data

        assert operator_data(c)["follow_up"]["status"] == "prepared_not_sent"


def test_public_metadata_function_has_no_customer_or_secret_access(context):
    f, ids, _ = context
    with f.begin() as db:
        result = db.scalar(text("SELECT public.noc_support_public_options()"))
        assert set(result) <= {
            "contact",
            "support_number",
            "after_hours_message",
            "emergency_instructions",
        }
        assert not db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure('public.noc_support_public_options()') AND a.grantee=0 AND a.privilege_type='EXECUTE')"
            )
        )


@pytest.mark.parametrize(
    "phrase,topic",
    [
        ("My connection is crawling", "Slow speeds"),
        ("The WiFi has stopped working", "Wi-Fi problems"),
        ("It cuts out every evening", "Connection keeps dropping"),
        ("Can a person help me?", "Human"),
        ("Question about my invoice", "Billing"),
    ],
)
def test_customer_language_variations(phrase, topic):
    from app.customer_support.channels import classify

    assert classify(phrase) == topic


from test_support_channels import configured


@pytest.mark.parametrize("provider", ["sendgrid", "smtp"])
@pytest.mark.parametrize("withdraw", ["none", "withdraw", "ticket_revision"])
def test_reviewed_email_followup_rechecks_separate_permission(
    configured, provider, withdraw, monkeypatch
):
    import json, httpx
    from app.core.config import settings
    from app.customer_support.models import Conversation
    from app.customer_support.channel_models import SupportPolicy, SupportEnvelope
    from app.customer_support import channels, delivery
    from app.notifications.email_models import EmailProvider, EmailPreference
    from app.notifications.email_service import identity
    from app.notifications.models import (
        NotificationCredential,
        NotificationPlan,
        NotificationDelivery,
    )
    from app.notifications.secrets import seal
    from app.models.entities import User
    from app.customer_support.routes import HumanReply, human_reply
    from test_support_conversations import verify_fixture
    from test_email_native import SMTPFixture

    f, ids = configured
    verify_fixture(f, ids)
    monkeypatch.setattr(settings, "customer_support_delivery_fixture", True)
    with f.begin() as db:
        p = db.get(SupportPolicy, 1)
        p.config = {**p.config, "email_replies": True, "email_provider": provider}
        db.add(
            EmailProvider(
                name=provider,
                config={
                    "enabled": True,
                    "sender": "cs@example.invalid",
                    "sender_name": "Synthetic NOC",
                    "reply_to": "cs@example.invalid",
                    "smtp_host": "smtp.example.invalid",
                    "smtp_port": 587,
                    "smtp_tls": "starttls",
                    "purposes": ["support"],
                    "recipient_hashes": [identity("verified@example.invalid")],
                    "currency": "USD",
                    "estimated_cost_microunits": 1,
                    "daily_budget_microunits": 1000,
                    "monthly_budget_microunits": 10000,
                    "daily_messages": 1000,
                    "monthly_messages": 10000,
                    "per_minute": 10,
                },
            )
        )
        db.add(
            NotificationCredential(
                provider="email.native." + provider,
                ciphertext=seal(
                    settings.notifications_vault_key_file,
                    json.dumps(
                        {
                            "api_key": "synthetic-only",
                            "username": "synthetic",
                            "password": "synthetic-only",
                        }
                    ),
                ),
            )
        )
        c = db.get(Conversation, ids["conversation"])
        c.takeover = True
        with pytest.raises(ValueError):
            channels.email_followup_destination(db, c)
        pref = EmailPreference(
            subject_key="customer:" + str(ids["customer"]),
            customer_id=ids["customer"],
            purpose="support",
            contact_hash=identity("verified@example.invalid"),
            granted=True,
            reference="Synthetic independently verified email support permission",
            verified_by=ids["user"],
        )
        db.add(pref)
        db.flush()
        source_ticket = Ticket(
            submission_key=str(uuid4()),
            digest="synthetic-followup",
            reference="NWO-" + uuid4().hex,
            customer_id=c.customer_id,
            service_id=c.service_id,
            status="resolved",
            priority="normal",
            resolved_at=now(),
        )
        crypto.initialize(source_ticket, {"issue": "No internet"})
        db.add(source_ticket)
        db.flush()
        c.ticket_reference = source_ticket.reference
        message = "A support team member reviewed your request. Please confirm whether your indoor connection now works."
        with pytest.raises(HTTPException) as rejected:
            human_reply(
                c.id,
                HumanReply(
                    text=message,
                    send_email=True,
                    review_fingerprint=crypto.digest(
                        "support_manual", c.id + ":" + message
                    ),
                ),
                db,
                db.get(User, ids["user"]),
            )
        assert rejected.value.status_code == 409

        human_reply(
            c.id,
            HumanReply(
                text=message,
                send_email=True,
                review_fingerprint=crypto.digest(
                    "support_manual_email", c.id + ":" + message
                ),
            ),
            db,
            db.get(User, ids["user"]),
        )
    with f.begin() as db:
        e = db.scalar(
            select(SupportEnvelope).where(
                SupportEnvelope.conversation_id == ids["conversation"],
                SupportEnvelope.purpose == "human",
            )
        )
        did = e.delivery_id
        assert (
            message
            not in db.get(
                NotificationPlan, db.get(NotificationDelivery, did).plan_id
            ).message
        )
        if withdraw == "withdraw":
            pref = db.scalar(
                select(EmailPreference).where(
                    EmailPreference.customer_id == ids["customer"],
                    EmailPreference.purpose == "support",
                )
            )
            pref.granted = False
        elif withdraw == "ticket_revision":
            ticket = db.scalar(
                select(Ticket).where(Ticket.reference == source_ticket.reference)
            )
            ticket.revision += 1

    def response(request):
        return httpx.Response(202, headers={"X-Message-Id": "synthetic-support-email"})

    delivery.run_one(
        f,
        fixture=True,
        transports={"sendgrid": httpx.MockTransport(response)}
        if provider == "sendgrid"
        else {},
        smtp_factory=SMTPFixture if provider == "smtp" else None,
    )
    with f() as db:
        d = db.get(NotificationDelivery, did)
        assert d.state == ("simulated" if withdraw == "none" else "suppressed")


def test_real_technician_token_keeps_boundary_and_assignment(ticket, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import get_db
    from app.core.security import create_access_token
    from app.models.entities import User
    from app.api.deps import current_user

    f, ids, ref = ticket
    with f.begin() as db:
        tech = User(
            username="synthetic-tech-" + uuid4().hex,
            email=uuid4().hex + "@example.invalid",
            password_hash="synthetic-test-hash",
            role="technician",
        )
        db.add(tech)
        db.flush()
        token = create_access_token(tech.username, user_id=tech.id)
        tech_id = tech.id

    def sessions():
        with f() as db:
            yield db

    monkeypatch.delitem(app.dependency_overrides, current_user, raising=False)
    monkeypatch.setitem(app.dependency_overrides, get_db, sessions)
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer " + token}
        assert (
            client.get("/api/customer-support/workspace", headers=headers).status_code
            == 200
        )
        assert (
            client.get(
                "/api/customer-support/workspace/tickets/" + ref, headers=headers
            ).status_code
            == 404
        )
        assert (
            client.get("/api/customer-support/settings", headers=headers).status_code
            == 403
        )
        assert (
            client.post(
                "/api/customer-support/workspace/operator-notice",
                headers=headers,
                json={"kind": "support_ticket", "identifier": ref},
            ).status_code
            == 403
        )
        with f.begin() as db:
            r = db.scalar(select(Ticket).where(Ticket.reference == ref))
            r.assigned_to = tech_id
        response = client.get(
            "/api/customer-support/workspace/tickets/" + ref, headers=headers
        )
        assert response.status_code == 200, response.text
        response = client.patch(
            "/api/customer-support/workspace/tickets/" + ref,
            headers=headers,
            json={
                "request_key": str(uuid4()),
                "revision": 1,
                "status": "in_progress",
                "assigned_to": tech_id,
                "note": "Assigned technician reviewed existing evidence",
            },
        )
        assert response.status_code == 200, response.text
        response = client.patch(
            "/api/customer-support/workspace/tickets/" + ref,
            headers=headers,
            json={
                "request_key": str(uuid4()),
                "revision": 2,
                "status": "closed",
                "assigned_to": tech_id,
                "note": "Not authorized technician closure",
                "resolution_category": "administrative",
            },
        )
        assert response.status_code == 403


def test_matched_comparison_preserves_slow_rounds_and_rejects_unmatched_inputs():
    import importlib.util, copy
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "support_comparison",
        Path(__file__).resolve().parents[2]
        / "scripts/support/performance_comparison.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    base = {
        key: "unit-fixture-only"
        for key in [
            "backend",
            "postgres",
            "limits",
            "volume_filesystems",
            "postgres_settings",
            "source_commit",
            "source_tree",
            "backend_source_sha256",
        ]
    }
    base.update(
        mature_diagnostic=True,
        records=[
            {
                "seed_samples_per_device": depth,
                "samples_and_unique_receipts": 6000,
                "total_retained_samples_and_receipts": depth * 1000 + 6000,
                "rounds": [
                    {"elapsed_seconds": value} for value in [10, 11, 12, 13, 14, 16]
                ],
            }
            for depth in [0, 60, 100, 1000, 2000]
        ],
    )
    loaded = copy.deepcopy(base)
    loaded.update(support_load_limits={"cpus": 0.25}, support_load={"status": "PASS"})
    loaded["support_load_profiles"] = [
        {
            "depth": d,
            "result": {
                "status": "PASS",
                "verified_workload_required": True,
                "requests": 6,
                "inbound_outcomes": {"message_retained": 6},
            },
        }
        for d in [0, 60, 100, 1000, 2000]
    ]
    result = module.compare(base, loaded)
    assert result["decision"] == "NO-GO" and result["qualification"] == "NOT TESTED"
    assert result["profiles"][0]["support_enabled"]["rounds_over_15_seconds"] == 1
    assert (
        result["profiles"][0]["support_enabled"]["all_rounds"][-1]["elapsed_seconds"]
        == 16
    )
    for field in [
        "limits",
        "postgres_settings",
        "source_commit",
        "backend_source_sha256",
    ]:
        bad = copy.deepcopy(loaded)
        bad[field] = "different"
        with pytest.raises(ValueError):
            module.compare(base, bad)
    for defect in ["missing_window", "expired"]:
        bad = copy.deepcopy(loaded)
        if defect == "missing_window":
            bad["support_load_profiles"].pop()
        else:
            bad["support_load_profiles"][0]["result"]["inbound_outcomes"] = {
                "verification_required": 6
            }
        with pytest.raises(ValueError):
            module.compare(base, bad)
    bad = copy.deepcopy(loaded)
    bad["records"][0]["samples_and_unique_receipts"] = 5999
    with pytest.raises(ValueError):
        module.compare(base, bad)


def test_old_message_fingerprint_survives_additive_feedback_fields():
    import json

    body = Message(
        request_key=uuid4(), topic="No internet", text="Retained pre-upgrade message"
    )
    old = {
        k: v
        for k, v in body.model_dump(mode="json").items()
        if k not in {"ticket_feedback", "satisfaction"}
    }
    assert json.dumps(body.fingerprint_payload(), sort_keys=True) == json.dumps(
        old, sort_keys=True
    )
    updated = body.model_copy(
        update={"ticket_feedback": "confirmed", "satisfaction": 4}
    )
    assert updated.fingerprint_payload()["ticket_feedback"] == "confirmed"
    assert updated.fingerprint_payload()["satisfaction"] == 4
    with pytest.raises(ValueError):
        Message(
            request_key=uuid4(),
            topic="No internet",
            text="Not a resolution",
            satisfaction=5,
        )


def test_sms_feedback_uses_verified_canonical_engine(configured):
    from test_support_channels import inbound
    from test_support_conversations import verify_fixture
    from app.customer_support import channels, engine
    from app.customer_support.models import Conversation, Event
    from sqlalchemy import func

    f, ids = configured
    verify_fixture(f, ids)
    with f.begin() as db:
        c = db.get(Conversation, ids["conversation"])
        from app.customer_support.channel_models import SupportBinding
        from app.notifications.sms_identity import contact_hash

        db.add(
            SupportBinding(
                provider="twilio",
                number="+14195550103",
                contact_hash=contact_hash("+14195550100"),
                conversation_id=c.id,
                ciphertext=channels.protected({"peer": "+14195550100"}),
            )
        )
        row = Ticket(
            submission_key=str(uuid4()),
            digest="synthetic-sms-feedback",
            reference="NWO-" + uuid4().hex,
            customer_id=c.customer_id,
            service_id=c.service_id,
            status="resolved",
            priority="normal",
            resolved_at=now(),
        )
        crypto.initialize(row, {"issue": "No internet"})
        db.add(row)
        db.flush()
        ref = row.reference
        c.ticket_reference = ref
    for command, state in [
        ("CONFIRM RESOLUTION", "resolved"),
        ("REOPEN TICKET", "reopened"),
    ]:
        inbound(f, command)
        with f.begin() as db:
            assert channels.process_inbound(db)
            assert engine.process_one(db)
            db.flush()
            row = db.scalar(select(Ticket).where(Ticket.reference == ref))
            assert row.status == state
    with f() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(Ticket.service_id == ids["service"])
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(TicketActivity)
                .where(TicketActivity.reference == ref)
            )
            == 2
        )


def test_history_pages_preserve_all_encrypted_events(ticket):
    f, ids, ref = ticket
    with f.begin() as db:
        row = db.scalar(select(Ticket).where(Ticket.reference == ref))
        for i in range(52):
            db.add(
                TicketActivity(
                    reference=ref,
                    request_key=str(uuid4()),
                    kind="fixture_history",
                    ciphertext=crypto.seal(row, {"index": i}),
                )
            )
        db.flush()
        first = workspace.ticket_view(db, row, detail=True)
        last = workspace.ticket_view(
            db, row, detail=True, history_offset=first["next_history_offset"]
        )
        assert len(first["history"]) == 50 and len(last["history"]) == 2
        assert [v["index"] for v in first["history"] + last["history"]] == list(
            range(52)
        )
        assert (
            last["next_history_offset"] is None
            and "staff_history" not in first["details"]
        )


def test_unreadable_ciphertext_is_preserved_and_fails_closed(ticket):
    f, ids, ref = ticket
    with f.begin() as db:
        row = db.scalar(select(Ticket).where(Ticket.reference == ref))
        row.pii_ciphertext = "synthetic-corrupt-ciphertext"
        assert "unavailable" in workspace.ticket_view(db, row)["issue"].lower()
        with pytest.raises(HTTPException) as e:
            workspace.ticket_view(db, row, detail=True)
        assert (
            e.value.status_code == 503
            and row.pii_ciphertext == "synthetic-corrupt-ciphertext"
        )


def test_stale_customer_source_cannot_reopen_through_worker(context):
    from app.customer_support import engine
    from app.customer_support.models import Conversation, Event
    from app.customers.models import CustomerAccount
    from test_support_conversations import verify_fixture

    f, ids, _ = context
    verify_fixture(f, ids)
    with f.begin() as db:
        c = db.get(Conversation, ids["conversation"])
        row = Ticket(
            submission_key=str(uuid4()),
            digest="synthetic-stale-source",
            reference="NWO-" + uuid4().hex,
            customer_id=c.customer_id,
            service_id=c.service_id,
            status="closed",
            priority="normal",
            closed_at=now(),
        )
        crypto.initialize(row, {"issue": "No internet"})
        db.add(row)
        db.flush()
        c.ticket_reference = row.reference
        db.get(CustomerAccount, c.customer_id).source_deleted_at = now()
        message = Message(
            request_key=uuid4(),
            topic="No internet",
            text="Reopen please",
            ticket_feedback="unresolved",
        )
        db.add(
            Event(
                conversation_id=c.id,
                request_key=str(message.request_key),
                kind="message",
                ciphertext=crypto.seal(c, message.model_dump(mode="json")),
            )
        )
        c.pending = True
        ref = row.reference
    with f.begin() as db:
        assert engine.process_one(db)
        assert (
            db.scalar(select(Ticket).where(Ticket.reference == ref)).status == "closed"
        )


def test_fifth_successful_verification_is_not_a_failure_alert(context):
    from app.customer_support.models import Conversation
    from app.notifications.slack_sources import snapshot

    f, ids, _ = context
    with f.begin() as db:
        c = db.get(Conversation, ids["conversation"])
        c.verification_attempts = 5
        c.verified_at = now()
        c.state = "verified"
        db.flush()
        with pytest.raises(LookupError):
            snapshot(db, "support_conversation", c.id)
        c.verified_at = None
        c.state = "verification_pending"
        db.flush()
        assert (
            snapshot(db, "support_conversation", c.id)["event"]
            == "support_verification_failed"
        )


@pytest.mark.parametrize("channel", ["sms", "email"])
def test_staff_notice_review_reuses_plans_but_cannot_submit_without_recipient_contract(
    ticket, channel, monkeypatch, tmp_path
):
    import json
    from app.core.config import settings
    from app.customer_support.workspace_routes import OperatorNotice, operator_notice
    from app.notifications.models import NotificationPlan, NotificationDelivery
    from app.notifications import service
    from app.models.entities import User

    f, ids, ref = ticket
    monkeypatch.setattr(
        settings, "rf_scheduler_spool_dir", str(tmp_path / "private-spool")
    )
    with f() as db:
        result = operator_notice(
            OperatorNotice(kind="support_ticket", identifier=ref, channel=channel),
            db,
            db.get(User, ids["user"]),
        )
        duplicate = operator_notice(
            OperatorNotice(kind="support_ticket", identifier=ref, channel=channel),
            db,
            db.get(User, ids["user"]),
        )
        assert (
            result["plan_id"] == duplicate["plan_id"]
            and result["delivery_authorized"] is False
        )
    with f.begin() as db:
        plan = db.get(NotificationPlan, result["plan_id"])
        assert (
            plan.status == "draft"
            and "Synthetic private customer" not in json.dumps(plan.snapshot)
        )
        with pytest.raises(ValueError, match="Staff recipient"):
            service.approve(db, plan.id, ids["user"])
        assert (
            db.scalar(
                select(NotificationDelivery.id).where(
                    NotificationDelivery.plan_id == plan.id
                )
            )
            is None
        )


def test_human_only_hours_prevent_ai_calls_with_a_positive_control(configured):
    from test_support_conversations import verify_fixture
    from app.customer_support import engine
    from app.customer_support.channel_models import SupportPolicy, SupportKnowledge
    from app.customer_support.models import Conversation, Event

    f, ids = configured
    verify_fixture(f, ids)

    class Model:
        called = False

        def choose(self, choices):
            self.called = True
            return choices[0]["id"]

    model = Model()
    with f.begin() as db:
        p = db.get(SupportPolicy, 1)
        p.config = {
            **p.config,
            "ai_enabled": True,
            "ai_provider": "local_ollama",
            "ai_cost_per_call_microunits": 1,
            "ai_daily_budget_microunits": 10000,
            "schedule_enabled": False,
        }
        db.add(
            SupportKnowledge(
                topic="wired",
                text="If safe, compare your indoor Ethernet connection with Wi-Fi. Never change equipment settings.",
                source="Synthetic reviewed office support document",
                approved_by=ids["user"],
            )
        )

    def queue():
        with f.begin() as db:
            c = db.get(Conversation, ids["conversation"])
            m = Message(
                request_key=uuid4(),
                topic="Slow speeds",
                text="All devices are slow",
                answer="all_devices",
            )
            db.add(
                Event(
                    conversation_id=c.id,
                    request_key=str(m.request_key),
                    kind="message",
                    ciphertext=crypto.seal(c, m.model_dump(mode="json")),
                )
            )
            c.pending = True

    queue()
    with f.begin() as db:
        assert engine.process_one(db, language_provider=model)
    assert model.called is True
    model.called = False
    with f.begin() as db:
        p = db.get(SupportPolicy, 1)
        p.config = {
            **p.config,
            "schedule_enabled": True,
            "weekly_hours": {},
            "after_hours": "human_review",
        }
    queue()
    with f.begin() as db:
        assert engine.process_one(db, language_provider=model)
        c = db.get(Conversation, ids["conversation"])
        assert c.state == "human_requested"
        assert engine.operator_data(c)["follow_up"]["status"] == "prepared_not_sent"
    assert model.called is False


def test_pre_status_legacy_closure_survives_real_additive_upgrade(
    monkeypatch, tmp_path
):
    import os, sys, subprocess, secrets
    from pathlib import Path
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from cryptography.fernet import Fernet
    from types import SimpleNamespace
    from app.core.config import settings

    url = os.environ.get("SUPPORT_INTEGRATION_DB_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL controller required")
    base = make_url(url)
    name = "support04_upgrade_" + uuid4().hex
    control = create_engine(base, isolation_level="AUTOCOMMIT", hide_parameters=True)
    target = base.set(database=name)
    engine = None
    key = tmp_path / "legacy-key"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    monkeypatch.setattr(settings, "signup_pii_key_file", str(key))
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "DATABASE_URL": target.render_as_string(hide_password=False),
        "SECRET_KEY": secrets.token_urlsafe(40),
        "ADMIN_PASSWORD": secrets.token_urlsafe(32),
    }
    try:
        with control.connect() as db:
            db.execute(text('CREATE DATABASE "' + name + '"'))
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "0041_support_channels"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr[-1000:]
        engine = create_engine(target, hide_parameters=True)
        holder = SimpleNamespace()
        crypto.initialize(
            holder, {"notes": "Synthetic legacy closed-ticket encrypted history"}
        )
        closed = now() - timedelta(days=1)
        created = closed - timedelta(days=1)
        ref = "NWO-" + uuid4().hex
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO customer_support_tickets(submission_key,digest,reference,wrapped_key,pii_ciphertext,created_at,closed_at,status,priority) VALUES(:key,:digest,:ref,:wrapped,:pii,:created,:closed,'open','normal')"
                ),
                {
                    "key": str(uuid4()),
                    "digest": "synthetic-upgrade",
                    "ref": ref,
                    "wrapped": holder.wrapped_key,
                    "pii": holder.pii_ciphertext,
                    "created": created,
                    "closed": closed,
                },
            )
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr[-1000:]
        with engine.connect() as db:
            row = db.execute(
                text(
                    "SELECT status,created_at,closed_at,wrapped_key,pii_ciphertext,resolved_at FROM customer_support_tickets WHERE reference=:r"
                ),
                {"r": ref},
            ).one()
            assert (
                row.status == "closed"
                and row.closed_at == closed
                and row.created_at == created
                and row.resolved_at is None
            )
            assert (
                row.pii_ciphertext == holder.pii_ciphertext
                and crypto.unseal(row, row.pii_ciphertext)["notes"]
                == "Synthetic legacy closed-ticket encrypted history"
            )
    finally:
        if engine:
            engine.dispose()
        with control.connect() as db:
            db.execute(text('DROP DATABASE IF EXISTS "' + name + '" WITH (FORCE)'))
        control.dispose()
