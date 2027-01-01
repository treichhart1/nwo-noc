"""NOC-142 RouterOS poll contention: real PostgreSQL locks, synthetic collectors only.

Several enrolled routers become due at the same instant. The one-at-a-time
RouterOS read lane is deliberate and must stay; losing a race for it must not
cost a router its polling interval or be recorded as a collection failure.
"""
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, select, text, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.core.database import Base
from app.integrations.mikrotik_native import NativeClient, normalize_native
from app.integrations.read_only import IntegrationFailure
from app.models.entities import (
    AuditLog, Device, MonitoringAlert, MonitoringAttempt, MonitoringJob,
    MonitoringReceipt, TelemetrySample,
)
from app.services import monitoring_scheduler as scheduler
from app.services.monitoring_health import health
from test_mikrotik_native import payload

ROUTER_LANE = 860002
DEVICE_LOCK = 871000


@pytest.fixture
def factory():
    """Independent committed connections: advisory locks need real concurrency."""
    url = os.getenv("RF_INTEGRATION_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL URL required")
    engine = create_engine(url, pool_size=10, max_overflow=20)
    with engine.connect() as db:
        if db.scalar(text("SELECT current_database()")) != "nwo_noc":
            pytest.fail("Disposable nwo_noc database required")
    schema = "noc142_lane_" + uuid.uuid4().hex[:12]
    with engine.begin() as db:
        db.execute(CreateSchema(schema))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    Base.metadata.create_all(scoped)
    try:
        yield sessionmaker(scoped)
    finally:
        with engine.begin() as db:
            db.execute(DropSchema(schema, cascade=True))
        engine.dispose()


class Reads:
    """Records synthetic RouterOS reads; proves how many ever ran at once."""

    def __init__(self, latency=0.05):
        self.latency, self.guard = latency, threading.Lock()
        self.order, self.active, self.peak, self.rejected = [], 0, 0, set()

    def __call__(self, client):
        with self.guard:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.order.append(client.config.device_id)
        try:
            time.sleep(self.latency)
            if client.config.device_id in self.rejected:
                raise IntegrationFailure("timeout")
            return normalize_native(payload("7.20.2"))
        finally:
            with self.guard:
                self.active -= 1


@pytest.fixture
def fleet(factory, monkeypatch, tmp_path):
    """Enroll through the reviewed registry and the real `configured` path."""
    reads = Reads()
    monkeypatch.setattr(NativeClient, "collect", lambda client: reads(client))

    def build(count):
        secret = tmp_path / "reader.json"
        secret.write_text(json.dumps({"username": "fixture-reader", "password": "synthetic-only"}))
        secret.chmod(0o600)
        with factory() as db:
            devices = [Device(name=f"Synthetic router {i}", source="synthetic", external_id=f"lane-{i}",
                              vendor="MikroTik", ip_address=f"192.0.2.{i + 1}", enabled=True, authorized=True)
                       for i in range(count)]
            db.add_all(devices)
            db.commit()
            ids = [d.id for d in devices]
        registry = tmp_path / "fleet.json"
        registry.write_text(json.dumps({"format": 1, "devices": [
            {"device_id": ident, "enabled": True, "admin_approved": True, "address": f"192.0.2.{i + 1}",
             "allowed_addresses": [f"192.0.2.{i + 1}"], "ca_file": "/synthetic/ca.pem",
             "credentials_file": str(secret)} for i, ident in enumerate(ids)]}))
        registry.chmod(0o600)
        for key, value in {
            "offline_mode": False, "integrations_admin_approved": True, "mikrotik_enabled": True,
            "rf_scheduler_enabled": True, "mikrotik_device_id": None, "mikrotik_native_config_file": "",
            "mikrotik_native_registry_file": str(registry), "mikrotik_sync_interval_seconds": 60,
            "rf_scheduler_spool_dir": str(tmp_path / "spool"),
        }.items():
            monkeypatch.setattr(settings, key, value)
        with factory() as db:
            scheduler.configured(db)
            db.commit()
        due_together(factory)
        return ids

    build.reads = reads
    return build


def due_together(factory):
    """Every job becomes due at the same past instant, as after a restart."""
    with factory() as db:
        db.execute(update(MonitoringJob).values(next_due_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        db.commit()


def receipts(factory):
    with factory() as db:
        return dict(db.execute(select(MonitoringReceipt.job_key, func.count()).group_by(MonitoringReceipt.job_key)).all())


def drive(runners, done, *, seconds=20):
    """The worker loop, bounded well inside one 60-second polling interval."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for runner in runners:
            runner.tick()
        if done():
            return True
        time.sleep(0.02)
    return False


def rows(factory, model):
    with factory() as db:
        return list(db.scalars(select(model)))


def assert_no_failure_evidence(factory):
    jobs = rows(factory, MonitoringJob)
    assert [(j.key, j.failures, j.last_error) for j in jobs if j.failures or j.last_error] == []
    assert not [a for a in rows(factory, MonitoringAttempt) if a.result == "overlap_skipped"]
    assert not [a for a in rows(factory, AuditLog) if a.action == "monitoring.collector_failed"]
    assert not [a for a in rows(factory, MonitoringAlert) if a.rule == "collection_failure" and a.state == "active"]
    with factory() as db:
        assert health(db)["failures_24h"] == 0


@pytest.mark.parametrize("count", [2, 12])
def test_routers_due_together_each_collect_within_one_interval(factory, fleet, count):
    ids = fleet(count)
    runner = scheduler.Runner("lane-worker", session_factory=factory)
    try:
        assert drive([runner], lambda: len(receipts(factory)) == count), receipts(factory)
    finally:
        runner.close()
    assert sorted(fleet.reads.order) == ids and fleet.reads.peak == 1
    assert_no_failure_evidence(factory)
    assert all(j.successes == 1 and j.state == "ready" for j in rows(factory, MonitoringJob))


def test_repeated_simultaneous_cycles_keep_every_router_on_schedule(factory, fleet):
    fleet(5)
    runner = scheduler.Runner("lane-worker", session_factory=factory)
    try:
        for cycle in range(1, 4):
            assert drive([runner], lambda: list(receipts(factory).values()) == [cycle] * 5), receipts(factory)
            due_together(factory)
    finally:
        runner.close()
    assert_no_failure_evidence(factory)
    assert all(j.successes >= 3 for j in rows(factory, MonitoringJob)) and fleet.reads.peak == 1


def test_direct_concurrent_leases_defer_the_losers_and_retry_the_same_slot(factory, fleet):
    """Leases already issued together (e.g. two workers) still cannot fail."""
    fleet(4)
    fleet.reads.latency = 1.0  # All losers must arrive while the lane is held.
    with factory() as db:
        pairs = scheduler.claim(db, "burst", limit=8)
        db.commit()
    assert len(pairs) == 4
    runner = scheduler.Runner("burst", session_factory=factory)
    try:
        results = list(runner.pool.map(runner.one, pairs))
        assert results.count("success") == 1 and results.count("lock_deferred") == 3
        slots = {j.key: j.slot_at for j in rows(factory, MonitoringJob) if j.slot_at}
        assert len(slots) == 3
        assert_no_failure_evidence(factory)
        assert drive([runner], lambda: len(receipts(factory)) == 4)
    finally:
        runner.close()
    accepted = {r.job_key: r.slot_at for r in rows(factory, MonitoringReceipt)}
    assert {key: accepted[key] for key in slots} == slots
    assert_no_failure_evidence(factory)


def test_external_lane_holder_defers_without_failure_then_recovers(factory, fleet):
    ids = fleet(3)
    runner = scheduler.Runner("lane-worker", session_factory=factory)
    holder = factory()
    try:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert not drive([runner], lambda: bool(receipts(factory)), seconds=2.5)
        assert fleet.reads.order == []  # Contention never sends a device request.
        assert_no_failure_evidence(factory)
        deferred = [a for a in rows(factory, MonitoringAttempt) if a.result == "lock_deferred"]
        # One bounded probe per delay for the whole fleet, never a tight loop.
        assert 1 <= len(deferred) <= 4
        with factory() as db:
            assert health(db)["deferrals_24h"] == len(deferred)
        assert max(j.next_due_at for j in rows(factory, MonitoringJob)) < datetime.now(timezone.utc) + timedelta(seconds=2)
        holder.rollback()
        assert drive([runner], lambda: len(receipts(factory)) == 3)
    finally:
        holder.close()
        runner.close()
    assert sorted(fleet.reads.order) == ids
    assert_no_failure_evidence(factory)


def one_poll(factory, root, at, collector=scheduler.collect):
    with factory() as db:
        pairs = scheduler.claim(db, "manual-clock", now=at, router_slots=1)
        db.commit()
    assert len(pairs) == 1
    with factory() as db:
        result = scheduler.execute(db, *pairs[0], now=at, collector=collector, spool_dir=root)
        db.commit()
    return result["result"]


def test_lane_blocked_for_whole_interval_is_still_a_reported_failure(factory, fleet, tmp_path):
    """Deferral must not hide a permanently stuck lock from operators."""
    fleet(1)
    at = datetime.now(timezone.utc)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert one_poll(factory, tmp_path, at) == "lock_deferred"
        assert one_poll(factory, tmp_path, at + timedelta(seconds=59)) == "lock_deferred"
        for expected in (1, 2, 3):
            at += timedelta(seconds=60)
            assert one_poll(factory, tmp_path, at) == "overlap_skipped"
            job, = rows(factory, MonitoringJob)
            assert job.failures == expected and job.next_due_at == at + timedelta(seconds=60)
            at = job.next_due_at
            assert one_poll(factory, tmp_path, at) == "lock_deferred"
        alert, = [a for a in rows(factory, MonitoringAlert) if a.rule == "collection_failure"]
        assert alert.state == "active" and alert.evidence["code"] == "overlap_skipped"
        holder.rollback()


@pytest.mark.parametrize("before", ["success", "timeout"])
def test_deferral_preserves_real_success_and_failure_history(factory, fleet, tmp_path, before):
    ids = fleet(1)
    if before == "timeout":
        fleet.reads.rejected.add(ids[0])
    at = datetime.now(timezone.utc)
    for _ in range(2):
        assert one_poll(factory, tmp_path, at) == before
        at += timedelta(seconds=61)
    prior, = rows(factory, MonitoringJob)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert one_poll(factory, tmp_path, at) == "lock_deferred"
        holder.rollback()
    after, = rows(factory, MonitoringJob)
    for name in ("failures", "successes", "last_error", "last_success_at", "last_valid_sample_at"):
        assert getattr(after, name) == getattr(prior, name)
    assert after.state == ("ready" if before == "success" else "backoff")
    assert after.lease_token is None and after.next_due_at == at + timedelta(seconds=1)
    if before == "timeout":
        # The next genuine failure still completes the original three-strike alert.
        assert one_poll(factory, tmp_path, after.next_due_at) == "timeout"
        alert, = [a for a in rows(factory, MonitoringAlert) if a.rule == "collection_failure"]
        assert alert.state == "active"


def test_slow_failing_router_cannot_starve_or_delay_the_rest_a_full_interval(factory, fleet):
    ids = fleet(6)
    fleet.reads.latency = 0.2
    fleet.reads.rejected.add(ids[0])
    runner = scheduler.Runner("lane-worker", session_factory=factory)
    try:
        assert drive([runner], lambda: len(receipts(factory)) == 5)
    finally:
        runner.close()
    # Oldest-due order with stable ties; every router reached exactly once.
    assert fleet.reads.order == [int(k.split(":")[1]) for k in sorted(f"mikrotik:{i}" for i in ids)]
    jobs = {j.device_id: j for j in rows(factory, MonitoringJob)}
    assert jobs[ids[0]].failures == 1 and jobs[ids[0]].last_error == "timeout"
    assert all(jobs[i].failures == 0 and jobs[i].successes == 1 for i in ids[1:])


def test_deferred_router_goes_ahead_of_already_collected_routers(factory, fleet, tmp_path):
    fleet(3)
    at = datetime.now(timezone.utc)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert one_poll(factory, tmp_path, at) == "lock_deferred"
        holder.rollback()
    at += timedelta(seconds=1)
    for _ in range(3):
        assert one_poll(factory, tmp_path, at) == "success"
    assert len(set(fleet.reads.order)) == 3


def test_waiting_routers_leave_capacity_for_other_collectors(factory, fleet, monkeypatch):
    ids = fleet(6)
    monkeypatch.setattr(settings, "rf_scheduler_concurrency", 2)
    monkeypatch.setattr(scheduler, "configured", lambda db: None)
    with factory() as db:
        # Later-due non-RouterOS work sorts behind every waiting router.
        for ident in ids[:3]:
            db.add(MonitoringJob(key=f"radio:{ident + 1000}", device_id=ident, kind="radio",
                                 next_due_at=datetime.now(timezone.utc) - timedelta(milliseconds=100)))
        db.commit()
    seen, release = [], threading.Event()

    def collector(db, job, now):
        if job.kind == "radio":
            seen.append(job.key)
        else:
            release.wait(10)
        raise IntegrationFailure("unavailable")

    runner = scheduler.Runner("lane-worker", session_factory=factory, collector=collector)
    try:
        # The first router's device lock legitimately blocks only its own radio job.
        assert drive([runner], lambda: len(seen) == 2, seconds=5)
        assert sum(j.kind == "mikrotik" and j.state == "leased" for j in rows(factory, MonitoringJob)) == 1
    finally:
        release.set()
        runner.close()


def test_non_router_device_overlap_keeps_its_existing_result(factory, fleet, tmp_path):
    ident, = fleet(1)
    now = datetime.now(timezone.utc)
    with factory() as db:
        db.execute(update(MonitoringJob).values(next_due_at=now + timedelta(hours=1)))
        db.add(MonitoringJob(key=f"radio:{ident}", device_id=ident, kind="radio", next_due_at=now))
        db.commit()
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(DEVICE_LOCK + ident)))
        assert one_poll(factory, tmp_path, now) == "overlap_skipped"
        with factory() as db:
            db.execute(update(MonitoringJob).where(MonitoringJob.kind == "mikrotik").values(next_due_at=now))
            db.commit()
        # A busy device lock (e.g. UISP evidence for the same device) defers a router.
        assert one_poll(factory, tmp_path, now) == "lock_deferred"
        holder.rollback()
    assert fleet.reads.order == []


def test_two_workers_share_the_lane_with_exactly_once_receipts(factory, fleet):
    ids = fleet(8)
    runners = [scheduler.Runner(f"worker-{n}", session_factory=factory) for n in range(2)]
    try:
        assert drive(runners, lambda: len(receipts(factory)) == 8), receipts(factory)
    finally:
        for runner in runners:
            runner.close()
    assert fleet.reads.peak == 1 and sorted(fleet.reads.order) == ids
    assert set(receipts(factory).values()) == {1}
    assert len(rows(factory, TelemetrySample)) == 8
    assert_no_failure_evidence(factory)


def test_crashed_worker_lease_does_not_stall_other_routers_and_replays_once(factory, fleet):
    ids = fleet(4)
    root = settings.rf_scheduler_spool_dir
    with factory() as db:
        pair, = scheduler.claim(db, "crashed", router_slots=1)
        db.commit()
    with factory() as db:
        with pytest.raises(SystemExit):
            scheduler.execute(db, *pair, spool_dir=root, crash_after_spool=True)
        db.rollback()  # The lost connection releases both advisory locks.
    crashed = int(pair[0].split(":")[1])
    assert fleet.reads.order == [crashed]
    runner = scheduler.Runner("replacement", session_factory=factory)
    try:
        assert drive([runner], lambda: len(receipts(factory)) == 3, seconds=10)
        assert pair[0] not in receipts(factory)  # Unexpired lease remains fenced.
        with factory() as db:
            job = db.get(MonitoringJob, pair[0])
            slot = job.slot_at
            job.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        assert drive([runner], lambda: len(receipts(factory)) == 4, seconds=10)
    finally:
        runner.close()
    recovered = next(r for r in rows(factory, MonitoringReceipt) if r.job_key == pair[0])
    assert recovered.replayed and recovered.slot_at == slot
    assert sorted(fleet.reads.order) == ids  # Durable observation reused, not re-read.
    attempts = [a.result for a in rows(factory, MonitoringAttempt) if a.job_key == pair[0]]
    assert sorted(attempts) == ["abandoned", "success"]


def test_deferral_keeps_a_pending_spooled_observation(factory, fleet):
    fleet(1)
    root = settings.rf_scheduler_spool_dir
    at = datetime.now(timezone.utc)
    with factory() as db:
        pair, = scheduler.claim(db, "crashed", now=at, router_slots=1)
        db.commit()
    with factory() as db:
        with pytest.raises(SystemExit):
            scheduler.execute(db, *pair, now=at, spool_dir=root, crash_after_spool=True)
        db.rollback()
    at += timedelta(seconds=121)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert one_poll(factory, root, at) == "lock_deferred"
        holder.rollback()
    assert one_poll(factory, root, at + timedelta(seconds=1)) == "success"
    receipt, = rows(factory, MonitoringReceipt)
    assert receipt.replayed and len(fleet.reads.order) == 1


def test_operator_stop_blocks_waiting_routers(factory, fleet):
    from app.services.integration_interlock import activate
    fleet(3)
    activate()
    runner = scheduler.Runner("lane-worker", session_factory=factory)
    try:
        assert not drive([runner], lambda: bool(fleet.reads.order), seconds=0.5)
    finally:
        runner.close()
    assert receipts(factory) == {} and rows(factory, MonitoringAttempt) == []
