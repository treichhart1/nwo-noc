"""Real migrated disposable PostgreSQL tests; synthetic licensed records only."""

import io
import json
import zipfile
from datetime import date
from uuid import uuid4
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from app.core.config import settings
from app.models.entities import User
from app.signup import crypto
from app.bdc import service as s, specs
from app.bdc.contracts import (
    CompanyInput,
    PeriodInput,
    Review,
    PeriodChange,
    SubscriberInput,
    ChallengeInput,
)
from app.bdc.models import Fabric, Period, Snapshot, Event, Tract, Location
from test_bdc import fabric
from test_rf_postgres_integration import postgres_db


@pytest.fixture
def bdc(postgres_db, tmp_path, monkeypatch):
    db = postgres_db
    key = tmp_path / "bdc.key"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    monkeypatch.setattr(settings, "signup_pii_key_file", str(key))
    monkeypatch.setattr(settings, "app_env", "staging")
    monkeypatch.setattr(settings, "offline_mode", True)
    monkeypatch.setattr(settings, "synthetic_monitoring_enabled", True)
    u = User(
        username="bdc-" + uuid4().hex,
        email=uuid4().hex + "@example.invalid",
        password_hash="synthetic-unused",
        role="admin",
        is_active=True,
    )
    db.add(u)
    db.flush()
    c = CompanyInput(
        operation_key=uuid4(),
        reason="Reviewed synthetic company only",
        name="Synthetic Broadband",
        brand="Synthetic",
        frn="0000000000",
        provider_id="131425",
        contact_name="Synthetic officer",
        contact_email="officer@example.invalid",
        officer="Synthetic officer",
        engineer="Synthetic engineer",
        engineer_qualification="degree_and_seven_years",
    )
    company = s.company(db, u, c)
    b = fabric(synthetic=True, version="test-" + uuid4().hex)
    b.preview_digest = s.fabric_preview(b)["digest"]
    f = s.fabric_import(db, u, b)
    db.flush()
    db.get(Fabric, f["id"]).complete = True
    out = s.create_period(
        db,
        u,
        PeriodInput(
            operation_key=uuid4(),
            reason="Reviewed synthetic filing only",
            as_of=b.as_of,
            format="locations",
            company_id=company["id"],
            fabric_id=f["id"],
        ),
    )
    p = db.get(Period, out["id"])
    s.review_period(
        db,
        p,
        Review(
            operation_key=uuid4(),
            reason="Reviewed current official sources",
            expected_revision=p.revision,
            current_sources_reviewed=True,
            fabric_period_verified=True,
            reference="Synthetic review of pinned official FCC sources",
            subscription_scope="mass_market_broadband_2026",
        ),
    )
    db.flush()
    return db, u, p, b


def test_licensed_import_encryption_complete_and_exact_preview(bdc):
    db, u, p, b = bdc
    row = db.scalar(select(Location).where(Location.fabric_id == p.fabric_id))
    assert "Example Test Lane" not in row.pii_ciphertext
    assert crypto.unseal(row, row.pii_ciphertext)["address"] == "Example Test Lane"
    with pytest.raises(ValueError):
        s.fabric_import(db, u, b.model_copy(update={"content": b.content + "\n"}))
    with pytest.raises(ValueError):
        s.fabric_import(db, u, b)


def test_missing_ambiguous_matches_never_autoapprove(bdc):
    from app.bdc.contracts import Candidate

    db, u, p, b = bdc
    a = s.candidates(
        db, Candidate(fabric_id=p.fabric_id, address="Example Test Lane", unit="A")
    )
    assert len(a["items"]) == 1 and a["automatic_approval"] is False
    assert (
        s.candidates(
            db, Candidate(fabric_id=p.fabric_id, address="missing synthetic address")
        )["state"]
        == "missing"
    )
    assert (
        s.candidates(
            db, Candidate(fabric_id=p.fabric_id, address="Example Test Lane", unit="B")
        )["state"]
        == "missing"
    )


def test_subscription_review_counts_services_and_excludes_inactive(bdc):
    db, u, p, b = bdc
    db.add(
        Tract(
            code="39039000100",
            vintage="2020",
            source_reference="Synthetic Census registry",
            synthetic=True,
        )
    )
    db.flush()
    content = (
        ",".join(s.SUB_SOURCE)
        + "\n"
        + "first,,39039000100,70,100,20,1,active,1,2026-06-30\nsecond,,39039000100,70,100,20,0,active,1,2026-06-30\nthird,,39039000100,70,100,20,1,disconnected,1,2026-06-30\n"
    )
    request = SubscriberInput(
        operation_key=uuid4(),
        reason="Synthetic complete source review",
        expected_revision=p.revision,
        csv_text=content,
        source_reference="Synthetic reviewed source CSV",
        snapshot_complete=True,
    )
    preview = s.subscriptions_preview(db, p, request)
    assert (preview["included"], preview["excluded"]) == (2, 1)
    request.preview_digest = preview["digest"]
    s.subscriptions_import(db, u, p, request)
    db.flush()
    from app.bdc.models import Subscription

    rows = s.aggregate(
        db.scalars(select(Subscription).where(Subscription.period_id == p.id))
    )
    assert rows[0]["total_connections"] == 2 and rows[0]["consumer_connections"] == 1
    with pytest.raises(ValueError):
        s.subscriptions_import(db, u, p, request)
    with pytest.raises(ValueError):
        s.subscriptions_preview(
            db,
            p,
            request.model_copy(
                update={"csv_text": content + content.splitlines()[1] + "\n"}
            ),
        )


def test_invalid_snapshot_is_preserved_but_official_export_blocked(bdc):
    db, u, p, b = bdc
    change = PeriodChange(
        operation_key=uuid4(),
        reason="Preserve synthetic review snapshot",
        expected_revision=p.revision,
    )
    result = s.freeze(db, u, p, change)
    db.flush()
    snap = db.get(Snapshot, result["id"])
    assert s.digest(crypto.unseal(snap, snap.pii_ciphertext)) == snap.digest
    package = s.package(db, u, snap.id, snap.digest)
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        assert "review-only-NOT-FOR-FCC/availability.csv" in z.namelist()
        assert not any("official-upload" in n for n in z.namelist())
        assert b"Example Test Lane" not in b"".join(z.read(n) for n in z.namelist())
        assert (
            json.loads(z.read("internal-review/validation.json"))["fcc_accepted"]
            is False
        )
    with pytest.raises(ValueError):
        s.package(db, u, snap.id, snap.digest, True)
    with pytest.raises(ValueError):
        s.package(db, u, snap.id, "f" * 64)


@pytest.mark.parametrize(
    "table,assign",
    [
        ("bdc_snapshots", "digest='broken'"),
        ("bdc_periods", "state='draft'"),
        ("bdc_fabric_versions", "frozen=false"),
        ("bdc_fabric_locations", "location_id='1000000999'"),
    ],
)
def test_frozen_history_rejects_direct_database_mutation(bdc, table, assign):
    db, u, p, b = bdc
    s.freeze(
        db,
        u,
        p,
        PeriodChange(
            operation_key=uuid4(),
            reason="Freeze synthetic immutable history",
            expected_revision=p.revision,
        ),
    )
    db.flush()
    # Identifiers are fixed parametrized test literals, not imported SQL.
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("UPDATE " + table + " SET " + assign))


def test_idempotent_intent_and_cross_worker_lock(bdc):
    db, u, p, b = bdc
    change = PeriodChange(
        operation_key=uuid4(),
        reason="Synthetic idempotency review",
        expected_revision=p.revision,
    )
    a = s.transaction(db, u, change, "test", lambda: {"count": 1}, p.id)
    db.flush()
    assert (
        s.transaction(
            db, u, change, "test", lambda: pytest.fail("duplicate executed"), p.id
        )
        == a
    )
    with pytest.raises(ValueError):
        s.transaction(
            db,
            u,
            change.model_copy(update={"reason": "Changed approval intent"}),
            "test",
            lambda: {},
            p.id,
        )
    with db.get_bind().engine.connect() as other:
        assert not other.execute(
            text("SELECT pg_try_advisory_xact_lock(1360001)")
        ).scalar()


def test_challenge_deadlines_require_verified_rule_and_confirmed_date(bdc):
    db, u, p, b = bdc
    request = ChallengeInput(
        operation_key=uuid4(),
        reason="Review synthetic challenge notice",
        external_reference="SYNTHETIC-" + uuid4().hex,
        kind="availability",
        confirmed_notification=date(2026, 10, 1),
        rule_verified=True,
        rule_reference=specs.SOURCES["challenge"],
        notes="Synthetic challenge; no FCC action",
    )
    result = s.challenge_create(db, u, request)
    assert result["deadline"] == "2026-11-30"
    request = request.model_copy(
        update={"external_reference": uuid4().hex, "rule_verified": False}
    )
    assert s.challenge_create(db, u, request)["deadline"] is None


def test_license_expiry_quarantines_locations_and_snapshot_export(bdc):
    db, u, p, b = bdc
    f = db.get(Fabric, p.fabric_id)
    f.retention_until = date(2020, 1, 1)
    db.flush()
    with pytest.raises(PermissionError):
        s.accessible_fabric(db, f.id)
