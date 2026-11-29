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
        contact_email="officer@example.com",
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
        + "first,,39039000100,70,100,20,1,active,1,2026-06-30\nsecond,,39039000100,70,100.0,20.000,0,active,1,2026-06-30\nthird,,39039000100,70,100,20,1,disconnected,1,2026-06-30\n"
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


def engineering_fixture(db, u):
    from app.models.entities import Site, Sector, NetworkLink
    from app.maintenance_ops.models import Category, Document, Version

    key = uuid4().hex
    a = Site(name="BDC synthetic " + key)
    z = Site(name="BDC synthetic remote " + key)
    category = Category(code="bdc-" + key, name="BDC synthetic " + key)
    db.add_all([a, z, category])
    db.flush()
    sector = Sector(name="BDC sector " + key, site_id=a.id)
    fiber = NetworkLink(
        name="BDC fiber " + key,
        a_site_id=a.id,
        z_site_id=z.id,
        link_type="fiber",
        status="active",
    )
    document = Document(
        site_id=a.id,
        category_id=category.id,
        title="Synthetic engineering evidence",
        approved_revision=1,
        created_by=u.id,
    )
    db.add_all([sector, fiber, document])
    db.flush()
    version = Version(
        document_id=document.id,
        number=1,
        filename="synthetic.txt",
        media_type="text/plain",
        storage_key="a" * 64,
        sha256="b" * 64,
        size=20,
        scan_state="clean",
        scan_source="synthetic-fixture",
        uploaded_by=u.id,
        change_description="Synthetic approval fixture",
    )
    db.add(version)
    db.flush()
    return a, sector, fiber, document


def test_wireless_fiber_eligibility_planned_resale_capacity_and_duplicates(bdc):
    from app.bdc.contracts import Claim, Evidence, SupportInput

    db, u, p, b = bdc
    site, sector, fiber, doc = engineering_fixture(db, u)
    proof = Evidence(
        method="field_verified",
        site_id=site.id,
        sector_id=sector.id,
        document_ids=[doc.id],
        source_reference="Synthetic surveyed installation evidence",
        observed_on=date(2026, 6, 1),
        operational_as_of=date(2026, 6, 1),
        facilities_based=True,
        arrangement="facilities_based_fixed",
        standard_installation=True,
        installation_business_days=7,
        network_extension_required=False,
        capacity_mbps=1000,
    )
    body = Claim(
        operation_key=uuid4(),
        reason="Review synthetic wireless availability",
        expected_revision=p.revision,
        location_id="1000000121",
        technology=70,
        down=100,
        up=20,
        low_latency=1,
        category="R",
        evidence=proof,
    )
    for changed in [
        {"arrangement": "cellular_resale"},
        {"standard_installation": False},
        {"installation_business_days": 11},
        {"network_extension_required": True},
        {"capacity_mbps": 20},
    ]:
        with pytest.raises(ValueError):
            s.claim(
                db,
                u,
                p,
                body.model_copy(update={"evidence": proof.model_copy(update=changed)}),
            )
    assert s.claim(db, u, p, body)["reported_to_fcc"] is False
    with pytest.raises(ValueError):
        s.claim(db, u, p, body)
    support = SupportInput(
        operation_key=uuid4(),
        reason="Review synthetic engineering methodology",
        expected_revision=p.revision,
        technology=70,
        methodology="Synthetic independent engineering methodology",
        explanation="Synthetic supporting evidence; never real filing data",
        source_reference="Synthetic engineering reference",
        document_ids=[doc.id],
    )
    s.support(db, u, p, support)
    fiber_proof = proof.model_copy(
        update={
            "method": "constructed_fiber",
            "fiber_link_id": fiber.id,
            "route_feet": 1000,
            "drop_feet": 100,
        }
    )
    fb = body.model_copy(update={"technology": 50, "evidence": fiber_proof})
    fiber.status = "planned"
    db.flush()
    with pytest.raises(ValueError):
        s.claim(db, u, p, fb)
    fiber.status = "active"
    db.flush()
    assert s.claim(db, u, p, fb)["id"]
    with pytest.raises(ValueError):
        s.claim(
            db,
            u,
            p,
            fb.model_copy(
                update={
                    "evidence": fiber_proof.model_copy(update={"route_feet": 196001})
                }
            ),
        )


def test_missing_scan_and_official_support_tables_block_readiness(bdc):
    from app.bdc.contracts import SupportInput
    from app.maintenance_ops.models import Version

    db, u, p, b = bdc
    site, sector, fiber, doc = engineering_fixture(db, u)
    s.documents(db, [doc.id])
    db.scalar(
        select(Version).where(Version.document_id == doc.id)
    ).scan_state = "quarantined"
    db.flush()
    with pytest.raises(ValueError):
        s.documents(db, [doc.id])
    assert any(
        x["code"] == "AVAILABILITY_MISSING" for x in s.validation(db, p)["errors"]
    )
    from app.bdc.rehearsal import supporting

    files = supporting()
    assert len(s.validate_support_files(files)["budgets"]) == 2
    files["models"] = files["models"].replace("receiver_height", "incorrect_header")
    with pytest.raises(ValueError):
        s.validate_support_files(files)


def test_snapshot_comparison_preserves_previous_period(bdc):
    from app.bdc.contracts import PeriodInput

    db, u, p, b = bdc
    s.freeze(db, u, p, None)
    db.flush()
    result = s.create_period(
        db,
        u,
        PeriodInput(
            operation_key=uuid4(),
            reason="Reviewed synthetic filing revision",
            as_of=p.as_of,
            format="polygons",
            company_id=p.company_id,
            fabric_id=p.fabric_id,
            previous_id=p.id,
        ),
    )
    new = db.get(Period, result["id"])
    s.freeze(db, u, new, None)
    db.flush()
    comparison = s.comparison(db, p.id, new.id)
    assert comparison["added_claims"] == comparison["removed_claims"] == 0
    assert comparison["fabric_comparable"]["comparable"] is True
    assert db.get(Period, p.id).state == "frozen"


def test_restricted_wordpress_role_cannot_read_or_write_fcc_tables(bdc):
    from app.customer_status.public_role import install

    db, u, p, b = bdc
    install(db, "a" * 64)
    for table in [
        "bdc_companies",
        "bdc_fabric_locations",
        "bdc_periods",
        "bdc_snapshots",
        "bdc_subscriptions",
        "bdc_challenges",
    ]:
        assert not db.scalar(
            text(
                "SELECT has_table_privilege('noc_status_public',:name,'SELECT,INSERT,UPDATE,DELETE')"
            ),
            {"name": "public." + table},
        )


def test_existing_unified_fiber_edge_without_legacy_duplicate(bdc):
    from app.unified.models import Node, Edge
    from app.models.entities import Site, NetworkLink
    from app.bdc.contracts import Claim, Evidence

    db, u, p, b = bdc
    site, sector, legacy, doc = engineering_fixture(db, u)
    remote = db.get(Site, legacy.z_site_id)
    a = Node(kind="tower", site_id=site.id, state="installed")
    z = Node(kind="tower", site_id=remote.id, state="installed")
    db.add_all([a, z])
    db.flush()
    edge = Edge(
        label="Existing synthetic installed fiber",
        a_id=a.id,
        z_id=z.id,
        layer="physical",
        relation="transport",
        technology="fiber",
        state="installed",
        evidence="Synthetic approved constructed route",
    )
    db.add(edge)
    db.flush()
    assert edge.network_link_id is None
    proof = Evidence(
        method="constructed_fiber",
        fiber_edge_id=edge.id,
        document_ids=[doc.id],
        source_reference="Synthetic independent as-built review",
        observed_on=date(2026, 6, 1),
        operational_as_of=date(2026, 6, 1),
        facilities_based=True,
        arrangement="facilities_based_fixed",
        standard_installation=True,
        installation_business_days=7,
        network_extension_required=False,
        capacity_mbps=1000,
        route_feet=1000,
        drop_feet=100,
    )
    body = Claim(
        operation_key=uuid4(),
        reason="Review existing unified fiber reference",
        expected_revision=p.revision,
        location_id="1000000121",
        technology=50,
        down=100,
        up=20,
        low_latency=1,
        category="R",
        evidence=proof,
    )
    edge.state = "planned"
    db.flush()
    with pytest.raises(ValueError):
        s.claim(db, u, p, body)
    edge.state = "installed"
    db.flush()
    assert s.claim(db, u, p, body)["id"]
    assert edge.network_link_id is None


def test_approved_evidence_versions_are_pinned_and_drift_blocks_filing(bdc):
    db, u, p, b = bdc
    site, sector, fiber, doc = engineering_fixture(db, u)
    from app.maintenance_ops.models import Version
    from app.bdc.contracts import Claim, Evidence
    from app.bdc.models import Availability

    proof = Evidence(
        method="field_verified",
        site_id=site.id,
        sector_id=sector.id,
        document_ids=[doc.id],
        source_reference="Synthetic exact-version engineering review",
        observed_on=date(2026, 6, 1),
        operational_as_of=date(2026, 6, 1),
        facilities_based=True,
        arrangement="facilities_based_fixed",
        standard_installation=True,
        installation_business_days=7,
        network_extension_required=False,
        capacity_mbps=1000,
    )
    request = Claim(
        operation_key=uuid4(),
        reason="Approve exact synthetic evidence revision",
        expected_revision=p.revision,
        location_id="1000000121",
        technology=70,
        down=100,
        up=20,
        low_latency=1,
        category="R",
        evidence=proof,
    )
    result = s.claim(db, u, p, request)
    record = db.get(Availability, result["id"])
    assert record.evidence["document_revisions"] == [
        {"document_id": doc.id, "revision": 1, "sha256": "b" * 64}
    ]
    assert not any(
        x["code"] == "CLAIM_EVIDENCE_CHANGED" for x in s.validation(db, p)["errors"]
    )
    # The original document guard must reject content rewrites. Do not weaken
    # it to manufacture drift; approve a distinct immutable revision instead.
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.scalar(
                select(Version).where(
                    Version.document_id == doc.id, Version.number == 1
                )
            ).sha256 = "c" * 64
            db.flush()
    db.add(
        Version(
            document_id=doc.id,
            number=2,
            filename="synthetic-reviewed-v2.txt",
            media_type="text/plain",
            storage_key="d" * 64,
            sha256="c" * 64,
            size=25,
            scan_state="clean",
            scan_source="synthetic-fixture",
            uploaded_by=u.id,
            change_description="Synthetic new approved evidence revision",
        )
    )
    db.flush()
    doc.approved_revision = 2
    db.flush()
    assert (
        db.scalar(
            select(Version.sha256).where(
                Version.document_id == doc.id, Version.number == 1
            )
        )
        == "b" * 64
    )
    assert any(
        x["code"] == "CLAIM_EVIDENCE_CHANGED" for x in s.validation(db, p)["errors"]
    )
    snapshot = s.freeze(db, u, p, None)
    db.flush()
    with pytest.raises(ValueError):
        s.package(db, u, snapshot["id"], snapshot["digest"], True)


def test_unknown_historical_regulatory_profile_fails_closed_without_rewriting_history(
    bdc,
):
    from app.bdc.models import Regulation

    db, u, p, b = bdc
    db.add(
        Regulation(
            version="synthetic-unsupported-profile",
            facts={"version": "synthetic-unsupported-profile"},
            digest="d" * 64,
        )
    )
    db.flush()
    p.spec_version = "synthetic-unsupported-profile"
    db.flush()
    report = s.validation(db, p)
    assert any(e["code"] == "REGULATORY_PROFILE_UNSUPPORTED" for e in report["errors"])
    assert report["spec_version"] == "synthetic-unsupported-profile"
    assert report["validator_version"] == specs.SPEC["version"]
