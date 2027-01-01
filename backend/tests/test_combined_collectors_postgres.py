"""Every collector kind and every background workload at once, on one PostgreSQL.

1,000 synthetic devices on 40 sites. The network is replaced by fixed latencies;
the scheduler, leases, receipts, history, Customer Health, LibreQoS import,
Powercode import, tickets, message queue, dashboard API and database are real.
This is a completeness and isolation check. It does not replace or change the
qualified benchmark profiles, and its times are not performance acceptance.
"""
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.core.database import Base
from app.customers import powercode_native as native
from app.customers.models import CustomerService
from app.customers.powercode_models import PowercodeConnection
from app.customer_health.models import HealthServer
from app.integrations.imports import import_inventory as import_uisp
from app.integrations.uisp import get_integration
from app.models.entities import Device, Incident, MonitoringAttempt, MonitoringJob, MonitoringReceipt, Site, TelemetrySample, User
from app.monitoring_companion import Companion
from app.notifications.worker import run_batch
from app.services import monitoring_scheduler as scheduler
from powercode_native_fixtures import inventory
from test_monitoring_mixed_capacity_postgres import Mixed
from test_uisp_servers import TOKENS, payload as uisp_payload
from test_mikrotik_contention_postgres import drive, receipts

LATENCY = {"mikrotik": .2, "snmp": .05, "reachability": .05, "radio": .05, "microwave": .05}
KINDS = {"mikrotik": 20, "snmp": 200, "reachability": 400, "radio": 360, "microwave": 20}


@pytest.fixture
def world(monkeypatch, tmp_path):
    url = os.getenv("RF_INTEGRATION_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL URL required")
    engine = create_engine(url, pool_size=10, max_overflow=20)
    schema = "noc92_bench_" + uuid.uuid4().hex[:12]
    with engine.begin() as c:
        c.execute(CreateSchema(schema))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    Base.metadata.create_all(scoped)
    key = tmp_path / "vault"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    for name, value in {"offline_mode": True, "app_env": "staging", "synthetic_monitoring_enabled": True, "integrations_admin_approved": True, "rf_scheduler_enabled": True,
                        "rf_scheduler_spool_dir": str(tmp_path / "spool"), "rf_scheduler_concurrency": 8, "rf_scheduler_batch_size": 32,
                        "notifications_vault_key_file": str(key), "sms_callback_key_file": str(key), "signup_pii_key_file": str(key),
                        "customer_pii_encryption_enabled": True}.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(scheduler, "configured", lambda db: None)
    try:
        yield sessionmaker(scoped, expire_on_commit=False)
    finally:
        with engine.begin() as c:
            c.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def loop(stop, errors, counts, name, step, pause):
    while not stop.is_set():
        try:
            step()
            counts[name] = counts.get(name, 0) + 1
        except Exception as error:  # recorded and failed below, never swallowed
            errors.append((name, type(error).__name__, str(error)[:200]))
            return
        stop.wait(pause)


def test_all_collectors_and_background_work_together(world):
    now = datetime.now(timezone.utc)
    with world.begin() as db:
        sites = [Site(name=f"Combined POP {i}", latitude=41, longitude=-84) for i in range(40)]
        db.add_all(sites)
        db.flush()
        devices = [Device(source="synthetic", external_id=f"combined-{i}", name=f"Combined {i}", enabled=True, authorized=True,
                          wisp_site_id=sites[i % 40].id) for i in range(1000)]
        user = User(username="combined-owner", email="combined-owner@example.invalid", password_hash="synthetic", role="admin")
        db.add_all([*devices, user])
        db.flush()
        index = 0
        for kind, amount in KINDS.items():
            for _ in range(amount):
                db.add(MonitoringJob(key=f"{kind}:{devices[index].id}", device_id=devices[index].id, kind=kind, interval_seconds=300,
                                     next_due_at=now - timedelta(seconds=1)))
                index += 1
        assert index == 1000
        connection = PowercodeConnection(id=1, updated_by=user.id, source_key=str(uuid.uuid4()), native_options={
            # No reviewed status mapping: imported services stay "unknown", so the companion's own 1,000 still reconcile.
            "reviewed_billing_status": {}, "configured_unit": "kbps", "maxin_direction": "download"})
        db.add(connection)
        incident = Incident(title="Synthetic combined notice", site_id=sites[0].id)
        db.add(incident)
        db.flush()
        user_id = user.id
    source = inventory()
    companion = Companion(1000)
    companion.start(world, now)
    with world.begin() as db:  # The bulk LibreQoS read must fall inside the measured round.
        db.get(HealthServer, companion.server).last_attempt_at = None
    stop, errors, counts = threading.Event(), [], {}

    def powercode():
        with world.begin() as db:
            native.apply_candidate(db, db.get(PowercodeConnection, 1), source, source["tickets"][:20])

    def uisp():
        with world.begin() as db:
            for name in ("east", "west"):
                get_integration(db, "uisp:" + name)
                imported, skipped, conflicts = import_uisp(db, uisp_payload(name), datetime.now(timezone.utc), (TOKENS[name],), source="uisp:" + name)
                assert (imported, conflicts) == (1, 0), (name, imported, skipped, conflicts)

    def queue():
        with world() as db:
            run_batch(db)
            db.commit()

    background = [threading.Thread(target=loop, args=(stop, errors, counts, name, step, pause), name=name)
                  for name, step, pause in (("powercode", powercode, 5), ("uisp", uisp, 3), ("notifications", queue, 1), ("dashboard", companion.cycle, 2))]
    collector = Mixed(LATENCY)
    runner = scheduler.Runner("combined", session_factory=world, collector=collector)
    started = time.monotonic()
    try:
        for t in background:
            t.start()
        done = drive([runner], lambda: len(receipts(world)) == 1000, seconds=90)
        elapsed = time.monotonic() - started
    finally:
        stop.set()
        for t in background:
            t.join(timeout=60)
        runner.close()
        result = companion.stop()
    print("COMBINED " + json.dumps({"round_seconds": round(elapsed, 3), "background_cycles": counts, "receipts": sum(receipts(world).values()),
                                     "scope": "synthetic latencies, unqualified host, not performance acceptance"}))
    assert done, len(receipts(world))
    assert errors == [] and not result.get("errors")
    assert all(counts.get(n, 0) >= 1 for n in ("powercode", "uisp", "notifications", "dashboard")), counts
    # Complete samples and exactly one receipt per device, whatever else ran.
    assert set(receipts(world).values()) == {1} and collector.overlaps == [] and collector.peak["mikrotik"] == 1
    with world() as db:
        assert db.scalar(select(func.count()).select_from(TelemetrySample)) == 1000
        assert db.scalar(select(func.count()).select_from(Device).where(Device.source.like("uisp:%"))) == 2
        assert any(r["collected_circuits"] == 1000 for r in companion.records[1:])
        assert db.scalar(select(func.count(func.distinct(MonitoringReceipt.sample_id)))) == 1000
        assert not list(db.scalars(select(MonitoringJob).where(MonitoringJob.failures > 0)))
        assert not list(db.scalars(select(MonitoringAttempt).where(MonitoringAttempt.result.not_in(("success", "lock_deferred")))))
        assert db.scalar(select(func.count()).select_from(CustomerService)) >= 1000 + 400
