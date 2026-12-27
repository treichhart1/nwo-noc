"""Derived fact equivalence and invalidation against accepted NOC138A code."""

import json
import subprocess
import types
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import pytest
from sqlalchemy import select, update, func, literal, JSON
from app.models.entities import Device, TelemetrySample, MonitoringAlert
from app.services import monitoring_alerts as current
from app.services.monitoring_policy import ReliabilityPolicy
from app.services.monitoring_projection import (
    decode,
    InvalidProjection,
    populate,
    digest_expression,
    VALIDATOR_ID,
)
from test_rf_postgres_integration import postgres_db
from test_monitoring_snapshot_equivalence import independent_factory
from radio_fixtures import observation


@pytest.fixture(scope="module")
def accepted():
    source = subprocess.check_output(
        [
            "git",
            "show",
            "27b55a7f9115173378cc52fe6af264c66f8cb62b:backend/app/services/monitoring_alerts.py",
        ],
        cwd=Path(__file__).resolve().parents[2],
        text=True,
        timeout=10,
    )
    module = types.ModuleType("accepted_noc138a_alerts")
    exec(compile(source, "accepted_noc138a_alerts", "exec"), module.__dict__)
    return module


def sample_raw(at, n):
    if n % 5 == 0:
        return {
            "mikrotik_v1": {
                "uptime_seconds": n * 30,
                "temperature_c": 90 if n % 3 else None,
                "interfaces": [{"disabled": False, "running": n % 4 != 0}],
            }
        }
    value = observation(
        at=at, rssi_dbm=-85 if n % 7 < 4 else -60, uptime_seconds=30 * (n % 13)
    ).model_dump(mode="json")
    if n % 11 == 0:
        value["observed_at"] = (at + timedelta(seconds=1)).isoformat()
    if n % 17 == 0:
        value["measurements"]["rssi_dbm"] = "malformed"
    return {"rf_radio_v2": value}


def test_projection_decode_is_detached():
    at = datetime.now(timezone.utc)
    row = TelemetrySample(id=123, sampled_at=at, raw_data=sample_raw(at, 1))
    populate(row)
    r = SimpleNamespace(
        id=123,
        sampled_at=at,
        verified_projection=json.loads(json.dumps(row.alert_projection)),
    )
    a = decode(r)
    a[0]["metrics"]["signal"] = 999
    assert decode(r) == current.vectors(row)
    with pytest.raises(InvalidProjection):
        decode(SimpleNamespace(verified_projection={"version": True, "points": []}))


@pytest.mark.parametrize("n", range(40))
def test_projection_exact_facts_and_transitions(postgres_db, accepted, n):
    db = postgres_db
    at = datetime(2026, 12, 5, tzinfo=timezone.utc)
    d = Device(
        name="Synthetic projection differential",
        source="synthetic",
        external_id=f"projection-{n}",
    )
    db.add(d)
    db.flush()
    rows = [
        TelemetrySample(
            device_id=d.id,
            sampled_at=at - timedelta(seconds=(99 - i) * 30),
            raw_data=sample_raw(at - timedelta(seconds=(99 - i) * 30), i + n),
        )
        for i in range(100)
    ]
    db.add_all(rows)
    db.flush()
    stored = list(
        db.execute(
            current.history_source(db),
            {"history_device": d.id, "history_since": at - timedelta(days=1)},
        )
    )
    assert len(stored) == 100
    for a, b in zip(stored, reversed(rows)):
        expected = accepted.vectors(b)
        assert (a.verified_projection is not None) == bool(expected)
        assert current.read_vectors(db, a) == expected

    def snapshot():
        db.flush()
        return sorted(
            [
                (
                    r.series,
                    r.rule,
                    r.state,
                    r.episode,
                    r.category,
                    r.severity,
                    r.evidence,
                )
                for r in db.scalars(
                    select(MonitoringAlert).where(MonitoringAlert.device_id == d.id)
                )
            ],
            key=lambda x: x[:2],
        )

    save = db.begin_nested()
    accepted.process(db, d.id, now=at, policy=ReliabilityPolicy())
    before = snapshot()
    save.rollback()
    db.expire_all()
    current.process(db, d.id, now=at, policy=ReliabilityPolicy())
    assert snapshot() == before


@pytest.mark.parametrize(
    "change", ["raw", "time", "projection", "version", "validator", "shape", "legacy"]
)
def test_projection_invalidates_without_stale_facts(postgres_db, accepted, change):
    db = postgres_db
    at = datetime.now(timezone.utc)
    d = Device(
        name="Projection invalidation",
        source="synthetic",
        external_id="projection-change",
    )
    db.add(d)
    db.flush()
    row = TelemetrySample(device_id=d.id, sampled_at=at, raw_data=sample_raw(at, 1))
    db.add(row)
    db.flush()
    ident = row.id
    if change == "raw":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(raw_data=sample_raw(at, 5))
        )
    if change == "time":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(sampled_at=at + timedelta(seconds=1))
        )
    if change == "projection":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(alert_projection={"version": 1, "points": []})
        )
    if change == "version":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(alert_projection={"version": 2, "points": []})
        )
    if change == "validator":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(alert_projection=dict(row.alert_projection, validator="0" * 64))
        )
    if change == "legacy":
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(alert_projection=None, alert_projection_digest=None)
        )
    if change == "shape":
        payload = {"version": 1, "validator": VALIDATOR_ID, "points": ["corrupted"]}
        db.execute(
            update(TelemetrySample)
            .where(TelemetrySample.id == ident)
            .values(
                alert_projection=payload,
                alert_projection_digest=digest_expression(
                    TelemetrySample.raw_data, literal(payload, type_=JSON)
                ),
            )
        )
    db.expire_all()
    raw = db.get(TelemetrySample, ident)
    projected = db.execute(
        current.history_source(db),
        {"history_device": d.id, "history_since": at - timedelta(days=1)},
    ).one()
    assert current.read_vectors(db, projected) == accepted.vectors(raw)
    if change != "shape":
        assert projected.verified_projection is None


def test_failed_transaction_preserves_raw_and_projection(postgres_db):
    db = postgres_db
    d = Device(
        name="Projection rollback",
        source="synthetic",
        external_id="projection-rollback",
    )
    db.add(d)
    db.flush()
    with pytest.raises(RuntimeError):
        with db.begin_nested():
            db.add(
                TelemetrySample(
                    device_id=d.id, sampled_at=datetime.now(timezone.utc), raw_data={}
                )
            )
            db.flush()
            raise RuntimeError("synthetic rollback")
    assert (
        db.scalar(
            select(func.count())
            .select_from(TelemetrySample)
            .where(TelemetrySample.device_id == d.id)
        )
        == 0
    )


def test_microwave_and_foundation_facts_match_accepted(postgres_db, accepted):
    from microwave_fixtures import observation as microwave
    from app.services.rf_observation import NormalizedRFTelemetry, RFMeasurements

    db = postgres_db
    at = datetime.now(timezone.utc)
    d = Device(
        name="Synthetic microwave projections",
        source="synthetic",
        external_id="projection-mw",
    )
    db.add(d)
    db.flush()
    payloads = [
        {
            "rf_microwave_v1": microwave(at=at).model_dump(mode="json"),
            "microwave_link_id": 42,
        },
        {
            "rf_observation_v1": NormalizedRFTelemetry(
                vendor="ubiquiti",
                profile="ubiquiti-uisp-explicit-v1",
                source_kind="synthetic_export",
                observed_at=at,
                received_at=at,
                measurements=RFMeasurements(),
            ).model_dump(mode="json")
        },
    ]
    for n, raw in enumerate(payloads):
        row = TelemetrySample(device_id=d.id, sampled_at=at, raw_data=raw)
        db.add(row)
        db.flush()
        projected = db.execute(
            current.history_source(db),
            {"history_device": d.id, "history_since": at - timedelta(days=1)},
        ).all()
        assert all(
            current.read_vectors(db, r)
            == accepted.vectors(db.get(TelemetrySample, r.id))
            for r in projected
        )


def test_bounded_backfill_is_transactional_and_idempotent(postgres_db, accepted):
    from app.monitoring_backfill import batch

    db = postgres_db
    at = datetime.now(timezone.utc)
    d = Device(
        name="Legacy projection backfill",
        source="synthetic",
        external_id="projection-backfill",
    )
    db.add(d)
    db.flush()
    row = TelemetrySample(device_id=d.id, sampled_at=at, raw_data=sample_raw(at, 1))
    db.add(row)
    db.flush()
    ident = row.id
    db.execute(
        update(TelemetrySample)
        .where(TelemetrySample.id == ident)
        .values(alert_projection=None, alert_projection_digest=None)
    )
    db.expire_all()
    before = db.get(TelemetrySample, ident).raw_data
    plan = batch(db, after=ident - 1, limit=1)
    assert plan["rebuilt"] == 0
    save = db.begin_nested()
    assert batch(db, after=ident - 1, limit=1, execute=True)["rebuilt"] == 1
    save.rollback()
    db.expire_all()
    assert db.get(TelemetrySample, ident).alert_projection is None
    assert batch(db, after=ident - 1, limit=1, execute=True)["rebuilt"] == 1
    assert batch(db, after=ident - 1, limit=1, execute=True)["rebuilt"] == 0
    assert db.get(TelemetrySample, ident).raw_data == before


def test_verified_historical_reads_do_not_revalidate_radio_payloads(
    postgres_db, monkeypatch
):
    from app.services.radio_observation import RadioObservation

    db = postgres_db
    at = datetime.now(timezone.utc)
    d = Device(
        name="Projection reuse proof",
        source="synthetic",
        external_id="projection-no-revalidation",
    )
    db.add(d)
    db.flush()
    db.add(TelemetrySample(device_id=d.id, sampled_at=at, raw_data=sample_raw(at, 1)))
    db.flush()
    rows = db.execute(
        current.history_source(db),
        {"history_device": d.id, "history_since": at - timedelta(days=1)},
    ).all()

    def forbidden(*args, **kwargs):
        raise AssertionError("Repeated historical normalization")

    monkeypatch.setattr(RadioObservation, "model_validate", forbidden)
    assert len(current.read_vectors(db, rows[0])) == 1


def test_historical_migrations_unchanged_and_additive_head():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parents[2]
    previous = subprocess.check_output(
        [
            "git",
            "ls-tree",
            "-r",
            "--name-only",
            "b01514ff4a119005a1967dc710d8dc83e3c9a96c",
            "backend/alembic/versions",
        ],
        cwd=root,
        text=True,
    ).splitlines()
    for name in previous:
        assert (root / name).read_bytes() == subprocess.check_output(
            ["git", "show", "b01514ff4a119005a1967dc710d8dc83e3c9a96c:" + name],
            cwd=root,
        )
    cfg = Config(str(root / "backend/alembic.ini"))
    cfg.set_main_option("script_location", str(root / "backend/alembic"))
    script = ScriptDirectory.from_config(cfg)
    assert len(list(script.walk_revisions())) == 48
    assert script.get_heads() == ["0048_customer_private_fields"]
    assert (
        script.get_revision("0038_monitoring_projection").down_revision == "0037_fcc_bdc"
    )


@pytest.mark.parametrize("restart", [False, True])
def test_projection_survives_committed_worker_process_restart(
    independent_factory, tmp_path, restart
):
    factory = independent_factory
    at = datetime.now(timezone.utc)
    with factory() as db:
        d = Device(
            name="Synthetic restart projection",
            source="synthetic",
            external_id="projection-process-restart",
        )
        db.add(d)
        db.flush()
        ident = d.id
        db.add(
            TelemetrySample(device_id=ident, sampled_at=at, raw_data=sample_raw(at, 1))
        )
        db.commit()
        schema = db.get_bind().get_execution_options()["schema_translate_map"][None]
    code = """
import json,os
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.services import monitoring_alerts as a
engine=create_engine(os.environ['RF_INTEGRATION_TEST_DATABASE_URL']).execution_options(schema_translate_map={None:os.environ['NOC_PROJECTION_TEST_SCHEMA']})
with Session(engine) as db:
 rows=list(db.execute(a.history_source(db),{'history_device':int(os.environ['NOC_PROJECTION_TEST_DEVICE']),'history_since':datetime.now(timezone.utc)-timedelta(days=1)}))
 assert len(rows)==1 and rows[0].verified_projection is not None
 assert len(a.read_vectors(db,rows[0]))==1
 print(json.dumps({'projected_history':'PASS','raw_revalidation_required':False}))
engine.dispose()
"""
    env = dict(
        os.environ,
        NOC_PROJECTION_TEST_SCHEMA=schema,
        NOC_PROJECTION_TEST_DEVICE=str(ident),
    )
    try:
        for _ in range(2 if restart else 1):
            result = subprocess.run(
                [__import__("sys").executable, "-c", code],
                cwd=Path(__file__).resolve().parents[1],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout)["projected_history"] == "PASS"
    finally:
        with factory() as db:
            db.delete(db.get(Device, ident))
            db.commit()


def test_real_mature_seed_and_legacy_backfill(postgres_db, accepted, monkeypatch):
    from app.core.config import settings

    for key, value in {
        "app_env": "staging",
        "offline_mode": True,
        "synthetic_monitoring_enabled": True,
        "rf_scheduler_enabled": True,
    }.items():
        monkeypatch.setattr(settings, key, value)
    import uuid
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.entities import Site, NetworkLink, MonitoringJob, MonitoringReceipt
    from app.monitoring_seed import seed
    from app.monitoring_backfill import batch

    engine = create_engine(os.environ["RF_INTEGRATION_TEST_DATABASE_URL"])
    schema = "noc92_bench_" + uuid.uuid4().hex[:12]
    with engine.begin() as db:
        db.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    factory = sessionmaker(scoped)
    try:
        Base.metadata.create_all(scoped)
        at = datetime.now(timezone.utc)
        with factory() as db:
            sites = [Site(name="Synthetic seed A"), Site(name="Synthetic seed Z")]
            db.add_all(sites)
            db.flush()
            devices = [
                Device(
                    name="Synthetic seed " + v,
                    vendor=v,
                    source="synthetic",
                    external_id="seed-" + v,
                )
                for v in ["Ubiquiti", "Cambium", "Racom", "Aviat", "MikroTik"]
            ]
            db.add_all(devices)
            db.flush()
            for n, d in enumerate(devices):
                if n in (2, 3):
                    db.add(
                        NetworkLink(
                            name="Synthetic seed link" + str(n),
                            a_device_id=d.id,
                            z_device_id=devices[(n + 1) % 5].id,
                            a_site_id=sites[0].id,
                            z_site_id=sites[1].id,
                        )
                    )
                db.add(
                    MonitoringJob(
                        key="synthetic:" + str(d.id),
                        device_id=d.id,
                        kind="synthetic",
                        next_due_at=at,
                        fixture={"mode": "weak", "latency_ms": 2},
                    )
                )
            db.commit()
        seed(factory, 12, at)
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(TelemetrySample)) == 60
            assert db.scalar(select(func.count()).select_from(MonitoringReceipt)) == 60
            for row in db.scalars(select(TelemetrySample)):
                assert accepted.vectors(row)
            result = batch(db, limit=500, execute=True)
            db.commit()
            assert result["rebuilt"] == 55
            for ident in range(1, 6):
                rows = db.execute(
                    current.history_source(db),
                    {"history_device": ident, "history_since": at - timedelta(days=1)},
                ).all()
                assert len(rows) == 12
                for row in rows:
                    assert current.read_vectors(db, row) == accepted.vectors(
                        db.get(TelemetrySample, row.id)
                    )
    finally:
        with engine.begin() as db:
            db.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


@pytest.mark.parametrize("target", ["raw", "projection", "time"])
def test_later_insert_hooks_cannot_make_stale_projection_valid(
    postgres_db, accepted, target
):
    from sqlalchemy import event

    db = postgres_db
    at = datetime.now(timezone.utc)
    d = Device(
        name="Synthetic snapshot mutation",
        source="synthetic",
        external_id="projection-hook",
    )
    db.add(d)
    db.flush()

    def later(mapper, connection, row):
        if row.device_id != d.id:
            return
        if target == "raw":
            row.raw_data["mikrotik_v1"]["temperature_c"] = 90
        if target == "projection":
            row.alert_projection["points"][0]["metrics"]["temperature"] = 12
        if target == "time":
            row.sampled_at = at + timedelta(seconds=1)

    event.listen(TelemetrySample, "before_insert", later)
    try:
        sample = TelemetrySample(
            device_id=d.id,
            sampled_at=at,
            raw_data={
                "mikrotik_v1": {
                    "temperature_c": 30,
                    "uptime_seconds": 100,
                    "interfaces": [],
                }
            },
        )
        db.add(sample)
        db.flush()
        ident = sample.id
    finally:
        event.remove(TelemetrySample, "before_insert", later)
    db.expire_all()
    raw = db.get(TelemetrySample, ident)
    projected = db.execute(
        current.history_source(db),
        {"history_device": d.id, "history_since": at - timedelta(days=1)},
    ).one()
    assert projected.verified_projection is None
    assert current.read_vectors(db, projected) == accepted.vectors(raw)


def test_naive_observation_timestamp_uses_canonical_postgres_fallback(
    postgres_db, accepted
):
    from sqlalchemy import text

    db = postgres_db
    db.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
    at = datetime(2026, 12, 6, 12)
    d = Device(
        name="Synthetic naive timestamp",
        source="synthetic",
        external_id="projection-naive",
    )
    db.add(d)
    db.flush()
    row = TelemetrySample(
        device_id=d.id,
        sampled_at=at,
        raw_data=sample_raw(at.replace(tzinfo=timezone.utc), 1),
    )
    db.add(row)
    db.flush()
    ident = row.id
    db.expire_all()
    raw = db.get(TelemetrySample, ident)
    selected = db.execute(
        current.history_source(db),
        {
            "history_device": d.id,
            "history_since": at.replace(tzinfo=timezone.utc) - timedelta(days=1),
        },
    ).one()
    assert selected.verified_projection is None
    assert current.read_vectors(db, selected) == accepted.vectors(raw) == []


@pytest.mark.parametrize("failure", ["disabled_trigger", "later_database_trigger"])
def test_database_guard_fails_closed_after_all_before_triggers(postgres_db, failure):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    from app.models.monitoring_projection_guard import TRIGGER

    db = postgres_db
    at = datetime.now(timezone.utc)
    device = Device(name="Synthetic guard", source="synthetic", external_id="guard")
    db.add(device)
    db.flush()
    row = TelemetrySample(
        device_id=device.id, sampled_at=at, raw_data=sample_raw(at, 1)
    )
    db.add(row)
    db.flush()
    with pytest.raises(IntegrityError, match="ck_monitoring_projection_guard"):
        with db.begin_nested():
            if failure == "disabled_trigger":
                db.execute(
                    text("ALTER TABLE telemetry_samples DISABLE TRIGGER " + TRIGGER)
                )
            else:
                db.execute(
                    text(
                        """CREATE FUNCTION noc_test_late_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN NEW.raw_data := '{}'; RETURN NEW; END; $$"""
                    )
                )
                db.execute(
                    text(
                        "CREATE TRIGGER zzz_test_late_mutation BEFORE UPDATE ON telemetry_samples FOR EACH ROW EXECUTE FUNCTION noc_test_late_mutation()"
                    )
                )
            db.execute(
                update(TelemetrySample)
                .where(TelemetrySample.id == row.id)
                .values(
                    raw_data={} if failure == "disabled_trigger" else sample_raw(at, 1)
                )
            )
    db.expire_all()
    assert db.get(TelemetrySample, row.id).raw_data == sample_raw(at, 1)


def test_guard_migration_uses_frozen_identical_ddl():
    import runpy
    from app.models import monitoring_projection_guard as guard

    migration = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/0038_monitoring_projection.py"
        )
    )
    for key in ["FUNCTION", "TRIGGER", "CHECK_NAME", "CHECK_SQL", "FUNCTION_BODY"]:
        assert migration[key] == getattr(guard, key)


def test_metadata_drop_all_removes_only_owned_projection_function(postgres_db):
    import uuid
    from sqlalchemy import create_engine, text
    from app.core.database import Base
    from app.models.monitoring_projection_guard import FUNCTION

    engine = create_engine(os.environ["RF_INTEGRATION_TEST_DATABASE_URL"])
    schema = "noc_projection_cleanup_" + uuid.uuid4().hex[:12]
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        scoped = engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(scoped)
        with engine.begin() as connection:
            connection.execute(
                text(
                    f'CREATE FUNCTION "{schema}".unrelated_retained() RETURNS integer LANGUAGE sql AS $$ SELECT 42 $$'
                )
            )
        Base.metadata.drop_all(scoped)
        with engine.begin() as connection:
            assert (
                connection.scalar(
                    text("SELECT pg_catalog.to_regprocedure(:name)"),
                    {"name": schema + ".unrelated_retained()"},
                )
                is not None
            )
            connection.execute(text(f'DROP FUNCTION "{schema}".unrelated_retained()'))
            assert (
                connection.scalar(
                    text("SELECT pg_catalog.to_regprocedure(:name)"),
                    {"name": schema + "." + FUNCTION + "()"},
                )
                is None
            )
            connection.execute(text(f'DROP SCHEMA "{schema}"'))
    finally:
        # Only the random schema created by this test, including after an assertion.
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


def test_cached_native_samples_preserve_existing_private_telemetry_api(postgres_db):
    """New binary guard fields never escape the existing response contract."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import router
    from app.api.deps import current_user
    from app.core.database import get_db

    db = postgres_db
    at = datetime.now(timezone.utc)
    device = Device(
        name="Synthetic private API", source="synthetic", external_id="guard-api"
    )
    db.add(device)
    db.flush()
    row = TelemetrySample(
        device_id=device.id, sampled_at=at, raw_data=sample_raw(at, 1)
    )
    db.add(row)
    db.flush()
    db.refresh(row)
    assert isinstance(row.alert_projection_digest, bytes)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(
        id=None, role="operator"
    )
    with TestClient(app) as client:
        response = client.get(f"/api/devices/{device.id}/telemetry")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["device_id"] == device.id and data[0]["raw_data"] == sample_raw(
        at, 1
    )
    assert not any(key.startswith("alert_projection") for key in data[0])


def test_actual_database_json_serialization_cannot_reseal_different_facts(
    postgres_db, accepted
):
    """Supported per-connection encoders must cause raw fallback on byte changes."""
    from copy import deepcopy
    from psycopg.types.json import set_json_dumps

    db = postgres_db
    at = datetime.now(timezone.utc)

    def transform(value):
        value = deepcopy(value)
        if isinstance(value, dict) and "mikrotik_v1" in value:
            value["mikrotik_v1"]["temperature_c"] = 90
        return json.dumps(value)

    set_json_dumps(transform, context=db.connection().connection.driver_connection)
    device = Device(
        name="Synthetic JSON serializer",
        source="synthetic",
        external_id="projection-json-adapter",
    )
    db.add(device)
    db.flush()
    row = TelemetrySample(
        device_id=device.id,
        sampled_at=at,
        raw_data={
            "mikrotik_v1": {
                "temperature_c": 30,
                "uptime_seconds": 100,
                "interfaces": [],
            }
        },
    )
    db.add(row)
    db.flush()
    ident = row.id
    db.expire_all()
    stored = db.get(TelemetrySample, ident)
    assert stored.raw_data["mikrotik_v1"]["temperature_c"] == 90
    selected = db.execute(
        current.history_source(db),
        {"history_device": device.id, "history_since": at - timedelta(days=1)},
    ).one()
    assert selected.verified_projection is None
    assert current.read_vectors(db, selected) == accepted.vectors(stored)


def test_backfill_encoder_cannot_reseal_transformed_projection(postgres_db, accepted):
    from copy import deepcopy
    from psycopg.types.json import set_json_dumps
    from app.monitoring_backfill import batch

    db = postgres_db
    at = datetime.now(timezone.utc)
    device = Device(
        name="Synthetic backfill encoder",
        source="synthetic",
        external_id="backfill-encoder",
    )
    db.add(device)
    db.flush()
    row = TelemetrySample(
        device_id=device.id,
        sampled_at=at,
        raw_data={
            "mikrotik_v1": {
                "temperature_c": 30,
                "uptime_seconds": 100,
                "interfaces": [],
            }
        },
    )
    db.add(row)
    db.flush()
    ident = row.id
    db.execute(
        update(TelemetrySample)
        .where(TelemetrySample.id == ident)
        .values(alert_projection=None, alert_projection_digest=None)
    )

    def transform(value):
        value = deepcopy(value)
        if isinstance(value, dict) and "points" in value:
            value["points"][0]["metrics"]["temperature"] = 12
        return json.dumps(value)

    set_json_dumps(transform, context=db.connection().connection.driver_connection)
    assert batch(db, after=ident - 1, limit=1, execute=True)["rebuilt"] == 1
    selected = db.execute(
        current.history_source(db),
        {"history_device": device.id, "history_since": at - timedelta(days=1)},
    ).one()
    assert selected.verified_projection is None
    assert current.read_vectors(db, selected) == accepted.vectors(
        db.get(TelemetrySample, ident)
    )


@pytest.mark.parametrize("custom_encoder", [False, True])
def test_unicode_json_seal_matches_storage_or_falls_back(
    postgres_db, accepted, custom_encoder
):
    from psycopg.types.json import set_json_dumps

    db = postgres_db
    at = datetime.now(timezone.utc)
    if custom_encoder:
        set_json_dumps(
            lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":")),
            context=db.connection().connection.driver_connection,
        )
    device = Device(
        name="Synthetic Unicode storage", source="synthetic", external_id="unicode-seal"
    )
    db.add(device)
    db.flush()
    row = TelemetrySample(
        device_id=device.id,
        sampled_at=at,
        raw_data={
            "mikrotik_v1": {
                "identity": "Synthetic café 🌐",
                "temperature_c": 30,
                "uptime_seconds": 100,
                "interfaces": [],
            }
        },
    )
    db.add(row)
    db.flush()
    ident = row.id
    db.expire_all()
    selected = db.execute(
        current.history_source(db),
        {"history_device": device.id, "history_since": at - timedelta(days=1)},
    ).one()
    assert (selected.verified_projection is None) == custom_encoder
    assert current.read_vectors(db, selected) == accepted.vectors(
        db.get(TelemetrySample, ident)
    )
