"""Mixed RouterOS, SNMP, ICMP and radio load on real PostgreSQL.

Synthetic latencies replace the network; leases, locks, receipts, history and
the worker loop are real. The original 1,000-device benchmark is untouched.
"""
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.config import Settings, settings
from app.integrations.icmp_reachability import snapshot
from app.models.entities import Device, MonitoringAttempt, MonitoringJob, MonitoringReceipt, TelemetrySample
from app.services import monitoring_scheduler as scheduler
from app.services.monitoring_collectors import Envelope
from test_mikrotik_contention_postgres import (DEVICE_LOCK, ROUTER_LANE, Reads, assert_no_failure_evidence, drive, due_together, factory,
                                              fleet, one_poll, receipts, rows)


class Mixed:
    """Synthetic collectors with a latency per kind and an overlap detector."""

    def __init__(self, latency, slow=()):
        self.latency, self.slow, self.guard = latency, dict(slow), threading.Lock()
        self.devices, self.kinds, self.peak, self.overlaps, self.finished = Counter(), Counter(), Counter(), [], {}

    def __call__(self, db, job, now):
        with self.guard:
            self.devices[job.device_id] += 1
            self.kinds[job.kind] += 1
            self.peak[job.kind] = max(self.peak[job.kind], self.kinds[job.kind])
            if self.devices[job.device_id] > 1:
                self.overlaps.append(job.device_id)
        try:
            time.sleep(self.slow.get(job.device_id, self.latency[job.kind]) if job.kind == "mikrotik" else self.latency[job.kind])
            at = datetime.now(timezone.utc)
            return Envelope(device_id=job.device_id, format="reachability", sampled_at=at, payload=snapshot(5, [10.0] * 5).model_dump(mode="json"))
        finally:
            with self.guard:
                self.devices[job.device_id] -= 1
                self.kinds[job.kind] -= 1
                self.finished[job.key] = time.monotonic()


def enroll(factory, monkeypatch, routers, others, both=True):
    """Routers with SNMP and ICMP on the same device, plus unrelated devices."""
    monkeypatch.setattr(scheduler, "configured", lambda db: None)
    due = datetime.now(timezone.utc) - timedelta(seconds=1)
    with factory() as db:
        devices = [Device(name=f"Mixed {i}", source="synthetic", external_id=f"mixed-{i}", enabled=True, authorized=True) for i in range(routers + others)]
        db.add_all(devices)
        db.flush()
        for i, d in enumerate(devices):
            kinds = ["mikrotik", *(["snmp", "reachability"] if both else [])] if i < routers else ["snmp", "reachability"]
            for kind in kinds:
                db.add(MonitoringJob(key=f"{kind}:{d.id}", device_id=d.id, kind=kind, interval_seconds=60, next_due_at=due))
        ids = [d.id for d in devices]
        db.commit()
    return ids[:routers], ids[routers:]


def run(factory, collector, expected, *, seconds, workers=1):
    runners = [scheduler.Runner(f"mixed-{n}", session_factory=factory, collector=collector) for n in range(workers)]
    started = time.monotonic()
    try:
        done = drive(runners, lambda: len(receipts(factory)) == expected, seconds=seconds)
    finally:
        for r in runners:
            r.close()
    return done, started


LATENCY = {"mikrotik": .2, "snmp": .05, "reachability": .05}


@pytest.fixture
def host(monkeypatch, tmp_path):
    for name, value in {"offline_mode": False, "integrations_admin_approved": True, "rf_scheduler_enabled": True,
                        "rf_scheduler_spool_dir": str(tmp_path / "mixed-spool"), "rf_scheduler_concurrency": 8, "rf_scheduler_batch_size": 32}.items():
        monkeypatch.setattr(settings, name, value)


def test_mixed_round_completes_once_per_job_without_device_overlap(factory, host, monkeypatch):
    routers, others = enroll(factory, monkeypatch, 10, 30)
    collector = Mixed(LATENCY)
    done, started = run(factory, collector, 90, seconds=45)
    assert done, len(receipts(factory))
    assert set(receipts(factory).values()) == {1} and collector.overlaps == [] and collector.peak["mikrotik"] == 1
    assert_no_failure_evidence(factory)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(TelemetrySample)) == 90
        # Waiting for a busy device is scheduling, not a recorded attempt.
        assert db.scalar(select(func.count()).select_from(MonitoringAttempt)) <= 95


def test_slow_router_delays_neither_other_collectors_nor_their_receipts(factory, host, monkeypatch):
    routers, others = enroll(factory, monkeypatch, 4, 20)
    collector = Mixed(LATENCY, slow=[(routers[0], 6)])
    runner = scheduler.Runner("mixed-slow", session_factory=factory, collector=collector)
    try:
        expected = {f"{k}:{i}" for i in others for k in ("snmp", "reachability")}
        started = time.monotonic()
        assert drive([runner], lambda: expected <= set(receipts(factory)), seconds=30)
        assert f"mikrotik:{routers[0]}" not in receipts(factory), time.monotonic() - started
        assert drive([runner], lambda: len(receipts(factory)) == 52, seconds=30)
    finally:
        runner.close()
    assert collector.overlaps == []


@pytest.mark.parametrize("lanes", [1, 3])
def test_bounded_lanes_shorten_the_wait_behind_a_slow_router(factory, host, monkeypatch, lanes):
    monkeypatch.setattr(settings, "rf_scheduler_router_lanes", lanes)
    routers, _ = enroll(factory, monkeypatch, 7, 0, both=False)
    collector = Mixed(LATENCY, slow=[(routers[0], 4)])
    done, started = run(factory, collector, 7, seconds=30)
    assert done and collector.peak["mikrotik"] <= lanes and collector.overlaps == []
    last = max(collector.finished[f"mikrotik:{i}"] for i in routers[1:]) - started
    # The measured difference, not a performance claim for production hardware.
    assert (last < 4) if lanes == 3 else (last >= 4)
    assert_no_failure_evidence(factory)


def test_lanes_are_shared_between_workers_and_stay_exactly_once(factory, host, monkeypatch):
    monkeypatch.setattr(settings, "rf_scheduler_router_lanes", 2)
    routers, _ = enroll(factory, monkeypatch, 12, 0, both=False)
    collector = Mixed(LATENCY)
    done, _ = run(factory, collector, 12, seconds=40, workers=3)
    assert done and collector.peak["mikrotik"] <= 2 and set(receipts(factory).values()) == {1}
    assert_no_failure_evidence(factory)


def test_exclusive_holder_still_excludes_every_lane(factory, fleet, tmp_path, monkeypatch):
    """The REST collector and an older worker take the original exclusive lock."""
    monkeypatch.setattr(settings, "rf_scheduler_router_lanes", 3)
    fleet(1)
    now = datetime.now(timezone.utc)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(ROUTER_LANE)))
        assert one_poll(factory, tmp_path, now) == "lock_deferred"
        holder.rollback()
        holder.execute(select(func.pg_advisory_xact_lock_shared(ROUTER_LANE)))
        assert one_poll(factory, tmp_path, now + timedelta(seconds=1)) == "success"
        holder.rollback()


def test_one_router_is_never_read_twice_at_once_with_free_lanes(factory, fleet, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "rf_scheduler_router_lanes", 4)
    ident, = fleet(1)
    with factory() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(DEVICE_LOCK + ident)))
        assert one_poll(factory, tmp_path, datetime.now(timezone.utc)) == "lock_deferred"
        holder.rollback()
    assert fleet.reads.order == []


def test_lanes_default_to_the_original_single_lane_and_are_bounded():
    field = Settings.model_fields["rf_scheduler_router_lanes"]
    assert field.default == 1 and {type(m).__name__: m for m in field.metadata}["Le"].le == 4
