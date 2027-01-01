"""Durable, fenced PostgreSQL polling with private replayable normalized outbox."""

import time, uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from sqlalchemy import select, text, or_, and_, case, func, cast, BigInteger, bindparam
from sqlalchemy.orm import aliased
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import (
    Device,
    MonitoringJob as Job,
    MonitoringAttempt as Attempt,
    MonitoringReceipt as Receipt,
    AuditLog,
)
from app.services.monitoring_policy import JobSpec, ReliabilityPolicy, backoff
from app.services.monitoring_collectors import collect, stage, Envelope
from app.services import monitoring_spool as spool
from app.services.monitoring_alerts import process, update_alert, vectors
from app.services.monitoring_alerts import history_receipt_snapshot
from app.integrations.read_only import IntegrationFailure
from app.services.rf_analytics_queries import utc

CODES = {
    "success",
    "timeout",
    "unavailable",
    "invalid_response",
    "disabled",
    "configuration_invalid",
    "endpoint_denied",
    "rate_limited",
    "overlap_skipped",
    "collector_failed",
    "authentication_failed",
    "operation_denied",
    "unsupported",
    "response_too_large",
    "limit_exceeded",
    "spool_unavailable",
    "stale_telemetry",
    "no_telemetry",
    "duplicate_telemetry",
    "lease_expired",
}

# RouterOS reads run in a bounded number of lanes, one by default. Losing the
# race for a lane is not a collection result: no request was sent to the router.
DEFERRED = "lock_deferred"
DEFER_SECONDS = 1
ROUTER_LANE = 860002
ROUTER_LANES = 860010


def audit(db, action, key, now, details=None):
    db.add(
        AuditLog(
            action="monitoring." + action,
            entity_type="monitoring_job",
            entity_id=key,
            created_at=now,
            details=details or {},
        )
    )


def enroll(db, spec, *, now=None):
    spec = JobSpec.model_validate(spec) if isinstance(spec, dict) else spec
    now = now or datetime.now(timezone.utc)
    d = db.get(Device, spec.device_id)
    if d is None or not d.enabled:
        raise ValueError("Enabled inventory device required")
    if spec.kind == "synthetic" and not (
        d.source == "synthetic"
        and settings.offline_mode
        and settings.app_env == "staging"
        and settings.synthetic_monitoring_enabled
    ):
        raise ValueError("Synthetic polling requires isolated synthetic staging")
    if spec.kind != "synthetic" and (
        settings.offline_mode or not settings.integrations_admin_approved
    ):
        raise ValueError(
            "Live read-only enrollment requires explicit administrator configuration"
        )
    key = f"{spec.kind}:{d.id}"
    row = db.get(Job, key)
    if row is None:
        row = Job(
            key=key, device_id=d.id, kind=spec.kind, next_due_at=now, updated_at=now
        )
        db.add(row)
    row.enabled = True
    row.interval_seconds = spec.interval_seconds
    row.timeout_seconds = spec.timeout_seconds
    row.lease_seconds = spec.lease_seconds
    row.fixture = spec.fixture.model_dump()
    db.flush()
    audit(
        db,
        "job_configured",
        key,
        now,
        {
            "kind": spec.kind,
            "interval_seconds": spec.interval_seconds,
            "read_only": True,
        },
    )
    return row


LIMITED = "limit_exceeded"
QUALIFIED_INTERVAL = 30  # Capacity is measured with one poll per device every 30 seconds.


def within_limit(specs, polled):
    """Device ids this host may poll one by one; devices already polled keep their place.

    Shorter intervals or several collectors on one device use more of the same capacity.
    """
    load = {}
    for spec in specs:
        load[spec.device_id] = load.get(spec.device_id, 0) + QUALIFIED_INTERVAL / spec.interval_seconds
    admitted, used = set(), 0.0
    for device_id in sorted(load, key=lambda ident: ident not in polled):
        if len(admitted) < settings.rf_scheduler_max_devices and used + load[device_id] <= settings.rf_scheduler_max_devices + 1e-6:
            admitted.add(device_id)
            used += load[device_id]
    return admitted


def configured(db):
    if settings.offline_mode:
        return
    from app.radio_poll import private_json

    entries = (
        private_json(settings.rf_scheduler_manifest_file, max_bytes=262144)
        if settings.rf_scheduler_manifest_file
        else []
    )
    if not isinstance(entries, list) or len(entries) > 1000:
        raise ValueError(
            "Private monitoring manifest must contain at most 1000 explicit entries"
        )
    specs = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {
            "kind",
            "device_id",
            "config_file",
            "interval_seconds",
            "timeout_seconds",
            "lease_seconds",
        }:
            raise ValueError("Invalid monitoring manifest")
        if entry.get("kind") not in {"radio", "microwave", "snmp", "reachability"}:
            raise ValueError("Only explicit read-only RF configurations are allowed")
        specs.append(JobSpec(**{k: v for k, v in entry.items() if k != "config_file"}))
    if settings.mikrotik_enabled and settings.mikrotik_native_registry_file:
        from app.integrations.mikrotik_registry import NativeRegistry
        registry = NativeRegistry.model_validate(private_json(settings.mikrotik_native_registry_file, max_bytes=1048576))
        specs.extend(JobSpec(kind="mikrotik", device_id=device.device_id,
                             interval_seconds=max(device.min_interval_seconds, settings.mikrotik_sync_interval_seconds),
                             timeout_seconds=40) for device in registry.devices)
    elif settings.mikrotik_enabled and settings.mikrotik_device_id:
        specs.append(
            JobSpec(
                kind="mikrotik",
                device_id=settings.mikrotik_device_id,
                interval_seconds=max(60, settings.mikrotik_sync_interval_seconds),
                timeout_seconds=40,
            )
        )
    wanted = {f"{s.kind}:{s.device_id}" for s in specs}
    if len(wanted) != len(specs):
        raise ValueError("Duplicate explicit monitoring enrollment")
    rows = list(db.scalars(select(Job).where(Job.kind != "synthetic")))
    admitted = within_limit(specs, {row.device_id for row in rows if row.enabled})
    for row in rows:
        if row.key not in wanted:
            row.enabled = False
            if row.last_error == LIMITED:
                row.last_error = None
    for s in specs:
        key = f"{s.kind}:{s.device_id}"
        row = db.get(Job, key)
        if s.device_id not in admitted:
            # Keep polling the others and keep the refusal visible; never drop it silently.
            if row is None or row.enabled or row.last_error != LIMITED:
                row = row or enroll(db, s)
                row.enabled = False
                row.last_error = LIMITED
                audit(db, "device_limit_refused", key, datetime.now(timezone.utc),
                      {"limit": settings.rf_scheduler_max_devices})
            continue
        if row is not None and row.last_error == LIMITED:
            row.last_error = None
        if (
            row is None
            or row.interval_seconds != s.interval_seconds
            or row.timeout_seconds != s.timeout_seconds
            or row.lease_seconds != s.lease_seconds
            or not row.enabled
        ):
            enroll(db, s)


def claim(db, worker_id, *, now=None, limit=32, router_slots=None, busy_devices=()):
    """Lease due jobs, oldest first. router_slots bounds new RouterOS leases.

    Routers left out stay due and keep their place; no lease or attempt is spent
    on work that cannot start. Other collectors use the remaining capacity.
    Jobs of a device that is already being read wait the same way, because the
    per-device lock admits one collector at a time.
    """
    from app.services.integration_interlock import disabled
    if disabled():return []
    now = now or datetime.now(timezone.utc)
    due = and_(
        Job.enabled.is_(True),
        Job.next_due_at <= now,
        or_(Job.state != "leased", Job.lease_until <= now),
    )
    lane = []
    if router_slots is not None:
        lane = [Job.kind != "mikrotik"]
        if router_slots:
            router = aliased(Job)
            waiting = (
                select(router.key)
                .where(
                    router.kind == "mikrotik",
                    router.enabled.is_(True),
                    router.next_due_at <= now,
                    or_(router.state != "leased", router.lease_until <= now),
                    router.device_id.not_in(sorted(busy_devices)),
                )
                .order_by(router.next_due_at, router.key)
                .limit(router_slots)
            )
            lane = [or_(*lane, Job.key == waiting.scalar_subquery() if router_slots == 1 else Job.key.in_(waiting))]
    if busy_devices:
        lane.append(Job.device_id.not_in(sorted(busy_devices)))
    rows = list(
        db.scalars(
            select(Job)
            .where(due, *lane)
            .order_by(Job.next_due_at, Job.key)
            .limit(min(100, limit))
            .with_for_update(skip_locked=True)
        )
    )
    claims = []
    reading = set()
    for row in rows:
        if router_slots is not None:
            if row.device_id in reading:
                continue  # Still due and first in line once this device is free.
            reading.add(row.device_id)
        if row.state == "leased" and row.lease_token:
            prior = db.get(Attempt, row.lease_token)
            if prior and prior.result == "running":
                prior.result = "abandoned"
                prior.finished_at = now
            audit(db, "lease_recovered", row.key, now, {"prior_token": row.lease_token})
        row.slot_at = row.slot_at or now
        row.lease_token = str(uuid.uuid4())
        row.lease_until = now + timedelta(seconds=row.lease_seconds)
        row.state = "leased"
        row.updated_at = now
        db.add(
            Attempt(
                token=row.lease_token,
                job_key=row.key,
                worker_id=worker_id,
                started_at=now,
            )
        )
        claims.append((row.key, row.lease_token))
    db.flush()
    return claims


def router_lane(db):
    """Take one RouterOS lane until this transaction ends.

    One lane is the original exclusive lock. With more, each poll holds that
    lock shared plus its own lane, so an exclusive holder (an older worker, the
    REST collector or source configuration) still excludes every lane.
    """
    lanes = settings.rf_scheduler_router_lanes
    if lanes == 1:
        return db.scalar(text("SELECT pg_try_advisory_xact_lock(860002)"))
    if not db.scalar(select(func.pg_try_advisory_xact_lock_shared(ROUTER_LANE))):
        return False
    return any(
        db.scalar(select(func.pg_try_advisory_xact_lock(ROUTER_LANES + i))) for i in range(lanes)
    )


def _poll_snapshot_statement():
    key = bindparam('poll_job_key', type_=Job.key.type)
    token = bindparam('poll_token', type_=Job.lease_token.type)
    now = bindparam('poll_now', type_=Job.lease_until.type)
    locked = select(Job).where(Job.key == key).with_for_update(
        of=Job, skip_locked=True,
    ).cte('locked_monitoring_job').prefix_with('MATERIALIZED')
    job = aliased(Job, locked)
    device_locked = case((and_(
        job.state == 'leased', job.lease_token == token, job.enabled.is_(True),
        job.lease_until.is_not(None), job.lease_until >= now,
    ), func.pg_try_advisory_xact_lock(cast(job.device_id, BigInteger) + 871000)), else_=None)
    return (select(job, Attempt, Receipt, Device, device_locked)
        .outerjoin(Attempt, and_(Attempt.token == token, Attempt.job_key == job.key))
        .outerjoin(Receipt, and_(Receipt.job_key == job.key, Receipt.slot_at == job.slot_at))
        .outerjoin(Device, Device.id == job.device_id))


# Immutable SQL structure only: every execution supplies fresh parameters and
# acquires fresh database locks/rows. No monitoring data or decisions are cached.
POLL_SNAPSHOT = _poll_snapshot_statement()


def execute(
    db,
    key,
    token,
    *,
    now=None,
    collector=collect,
    spool_dir=None,
    crash_after_spool=False,
):
    frozen = now is not None
    now = now or datetime.now(timezone.utc)
    root = spool_dir or settings.rf_scheduler_spool_dir
    policy = ReliabilityPolicy(**settings.rf_reliability_policy)
    # One indexed snapshot replaces separate job/attempt/slot-receipt reads.
    # Lock ONLY the job (nullable outer joins must never widen FOR UPDATE).
    # The original device/global advisory locks and receipt uniqueness remain.
    # Materialize the row lock BEFORE evaluating the device advisory lock.
    # A plain SELECT lock expression could run on a row skipped by SKIP LOCKED.
    snapshot = db.execute(POLL_SNAPSHOT, {
        'poll_job_key': key, 'poll_token': token, 'poll_now': now,
    }).first()
    if snapshot is None:
        return {"result": "fenced", "network_requests": 0}
    row, attempt, existing, device, device_locked = snapshot
    if row.state != "leased" or row.lease_token != token:
        return {"result": "fenced", "network_requests": 0}
    if not row.enabled:
        return {"result": "disabled", "network_requests": 0}
    if row.lease_until is None or utc(row.lease_until) < now:
        return fail(db, row, "lease_expired", now, policy)
    if row.kind == "mikrotik":
        if not device_locked or not router_lane(db):
            return defer(db, row, now, policy)
    elif not device_locked and row.kind in {"snmp", "reachability"}:
        return defer(db, row, now, policy)
    elif not device_locked:
        return fail(db, row, "overlap_skipped", now, policy)
    if attempt is None:
        return {"result": "fenced", "network_requests": 0}
    if existing:
        # Receipt and job advancement commit atomically; this also tolerates a
        # manual retry after an uncertain client acknowledgment.
        attempt.result = "duplicate_receipt"
        attempt.finished_at = now
        attempt.duration_ms = 0
        slot = utc(row.slot_at)
        advance(row, now, "success", policy)
        row.slot_at = None
        return {
            "result": "duplicate_receipt",
            "sample_id": existing.sample_id,
            "spool_key": key,
            "spool_slot": slot,
        }
    # Keep the same inventory object alive through collection/staging. SQLAlchemy's
    # identity map uses weak references; releasing the collector's only reference
    # caused a second SELECT for the same device in this transaction.
    # Inventory is retained from the same locked snapshot; collectors/staging
    # reuse its identity-map entry instead of a second database round trip.
    # Attempt was loaded before mutation in the locked snapshot, avoiding a
    # partial autoflush UPDATE before final atomic job advancement.
    started = time.perf_counter()
    replayed = False
    try:
        delivery = spool.pending(root, key, utc(row.slot_at))
        replayed = delivery is not None
        if delivery is None:
            try:
                from app.services.integration_interlock import disabled
                if disabled():raise IntegrationFailure("disabled")
                observation = Envelope.model_validate(collector(db, row, now))
            except (SQLAlchemyError, IntegrationFailure):
                raise
            except Exception:
                raise IntegrationFailure("sync_failed") from None
            if observation.device_id != row.device_id:
                raise IntegrationFailure("endpoint_denied")
            delivery = spool.put(
                root,
                spool.Delivery(
                    job_key=key, slot_at=utc(row.slot_at), observation=observation
                ),
            )
        if crash_after_spool:
            raise SystemExit("Simulated worker interruption after durable handoff")
        with db.begin_nested():
            sample = stage(db, device, delivery.observation)
            if sample is None:
                raise IntegrationFailure("invalid_response")
            completed = now if frozen else datetime.now(timezone.utc)
            age = (completed - delivery.observation.sampled_at).total_seconds()
            sample_vectors = vectors(sample)
            usable = any(
                any(v is not None for k, v in point["metrics"].items() if k != "uptime")
                or point.get("ethernet_status") in {"up", "down"}
                or point.get("radio_status") in {"up", "down", "degraded"}
                for point in sample_vectors
            )
            code = (
                "stale_telemetry"
                if not 0 <= age <= policy.stale_seconds
                else "success" if usable else "no_telemetry"
            )
            history_rows, duplicate = history_receipt_snapshot(
                db, row.device_id, key, sample.id, now=completed,
            )
            if duplicate:
                code = "duplicate_telemetry"
            receipt = Receipt(
                job_key=key,
                slot_at=row.slot_at,
                sample_id=sample.id,
                accepted_at=completed,
                replayed=replayed,
            )
            db.add(receipt)
            alerts = process(db, row.device_id, now=completed, policy=policy, history_rows=history_rows)
            if code == "success":
                row.successes += 1
                row.failures = 0
                row.last_success_at = completed
                row.last_valid_sample_at = delivery.observation.sampled_at
            else:
                row.failures += 1
                row.successes = 0
            event = update_alert(
                db,
                row.device_id,
                "collector",
                "collection_failure",
                (
                    "clear"
                    if code == "success" and row.successes >= policy.clear_samples
                    else (
                        "unknown"
                        if code == "success"
                        else (
                            "active"
                            if row.failures >= policy.consecutive
                            else "unknown"
                        )
                    )
                ),
                now=completed,
                cache=alerts,
                category="monitoring",
                severity="warning",
                evidence={
                    "code": code,
                    "root_cause": "collection_or_data_quality_not_RF_outage",
                },
            )
            attempt.result = code
            attempt.finished_at = completed
            attempt.duration_ms = (time.perf_counter() - started) * 1000
            if replayed:
                audit(db, "spool_replayed", key, completed, {"sample_id": sample.id})
            if code == "success" and event == "cleared":
                audit(
                    db,
                    "collector_recovered",
                    key,
                    completed,
                    {"validated_successes": row.successes, "sample_id": sample.id},
                )
            poll_audit(db, row, code, completed)
            slot = utc(row.slot_at)
            advance(row, completed, code, policy)
            row.slot_at = None
            db.flush()
            # Caller commits BEFORE acknowledging the spool. A crash here leaves
            # replayable data and a unique receipt, never a lost queue slot.
            return {
                "result": code,
                "sample_id": sample.id,
                "spool_key": key,
                "spool_slot": slot,
                "replayed": replayed,
            }
    except IntegrationFailure as exc:
        return fail(
            db,
            row,
            exc.code,
            now,
            policy,
            duration=(time.perf_counter() - started) * 1000,
        )
    except (ValueError, OSError, TimeoutError):
        return fail(
            db,
            row,
            (
                "spool_unavailable"
                if isinstance(__import__("sys").exc_info()[1], OSError)
                else "invalid_response"
            ),
            now,
            policy,
        )


def poll_audit(db, row, code, now):
    if row.kind in {"radio", "microwave"}:
        db.add(
            AuditLog(
                action=(
                    "rf.read_only_poll"
                    if row.kind == "radio"
                    else "microwave.read_only_poll"
                ),
                entity_type="device",
                entity_id=str(row.device_id),
                created_at=now,
                details={"result": code, "read_only": True, "scheduled": True},
            )
        )


def advance(row, now, code, policy):
    row.state = "ready" if code == "success" else "backoff"
    row.last_error = None if code == "success" else code
    row.next_due_at = now + timedelta(
        seconds=(
            row.interval_seconds
            if code == "success"
            else max(
                row.interval_seconds if row.kind != "synthetic" else 0,
                backoff(row.failures, policy),
            )
        )
    )
    row.lease_token = None
    row.lease_until = None
    row.updated_at = now


def defer(db, row, now, policy):
    """Return an unstarted RouterOS poll to the queue with its slot unchanged.

    Failure/success counts, alerts and the last error keep their real meaning.
    A lock that stays busy for a whole interval is a fault, not contention, and
    is still reported as a collection failure.
    """
    finished = func.max(Attempt.started_at).filter(
        Attempt.result.not_in((DEFERRED, "running"))
    )
    previous = db.scalar(select(finished).where(Attempt.job_key == row.key))
    waiting = select(func.min(Attempt.started_at)).where(
        Attempt.job_key == row.key, Attempt.result == DEFERRED,
    )
    if previous is not None:
        waiting = waiting.where(Attempt.started_at > previous)
    since = db.scalar(waiting)
    if since and (now - utc(since)).total_seconds() >= row.interval_seconds:
        return fail(db, row, "overlap_skipped", now, policy)
    attempt = db.get(Attempt, row.lease_token)
    if attempt:
        attempt.result = DEFERRED
        attempt.finished_at = now
    row.state = "backoff" if row.failures else "ready"
    row.next_due_at = now + timedelta(seconds=DEFER_SECONDS)
    row.lease_token = None
    row.lease_until = None
    row.updated_at = now
    db.flush()
    return {"result": DEFERRED, "network_requests": 0}


def fail(db, row, code, now, policy, duration=None):
    code = code if code in CODES else "collector_failed"
    token = row.lease_token
    row.failures += 1
    row.successes = 0
    attempt = db.get(Attempt, token)
    if attempt:
        attempt.result = code
        attempt.finished_at = now
        attempt.duration_ms = duration
    audit(
        db,
        "collector_failed",
        row.key,
        now,
        {"code": code, "consecutive_failures": row.failures},
    )
    poll_audit(db, row, code, now)
    alerts = process(db, row.device_id, now=now, policy=policy)
    update_alert(
        db,
        row.device_id,
        "collector",
        "collection_failure",
        "active" if row.failures >= policy.consecutive else "unknown",
        now=now,
        cache=alerts,
        category="monitoring",
        evidence={"code": code, "root_cause": "collection_failure_not_RF_outage"},
    )
    advance(row, now, code, policy)
    db.flush()
    return {"result": code}


def run_batch(
    *,
    worker_id,
    session_factory=SessionLocal,
    collector=collect,
    progress=None,
    now=None,
    spool_dir=None,
):
    if not settings.rf_scheduler_enabled:
        return {"enabled": False, "claimed": 0}
    root = spool_dir or settings.rf_scheduler_spool_dir
    with session_factory() as db:
        spool.reconcile(root, db)
        configured(db)
        jobs = claim(
            db, worker_id, now=now, limit=settings.rf_scheduler_batch_size,
            router_slots=settings.rf_scheduler_router_lanes,
        )
        db.commit()

    def one(pair):
        with session_factory() as db:
            try:
                result = execute(
                    db, *pair, now=now, collector=collector, spool_dir=root
                )
                db.commit()
                if result.get("spool_slot"):
                    spool.acknowledge(root, result["spool_key"], result["spool_slot"])
                return result["result"]
            except Exception:
                db.rollback()
                return "database_or_delivery_failure"  # Static; never log source/configuration/credentials.

    outcomes = []
    with ThreadPoolExecutor(max_workers=settings.rf_scheduler_concurrency) as pool:
        pending = {pool.submit(one, pair) for pair in jobs}
        while pending:
            done, pending = wait(pending, timeout=2, return_when=FIRST_COMPLETED)
            outcomes.extend(f.result() for f in done)
            if progress:
                progress()
    return {
        "enabled": True,
        "claimed": len(jobs),
        "success": outcomes.count("success"),
        "results": outcomes,
    }


class Runner:
    """Persistent bounded executor: one slow collector never stalls the fleet."""

    def __init__(
        self,
        worker_id,
        *,
        session_factory=SessionLocal,
        collector=collect,
        spool_dir=None,
    ):
        self.worker_id = worker_id
        self.factory = session_factory
        self.collector = collector
        self.root = spool_dir or settings.rf_scheduler_spool_dir
        self.pool = ThreadPoolExecutor(max_workers=settings.rf_scheduler_concurrency)
        self.pending = {}
        self.completed = deque(maxlen=1000)
        self.router_retry_at = 0.0

    def one(self, pair):
        with self.factory() as db:
            try:
                result = execute(
                    db, *pair, collector=self.collector, spool_dir=self.root
                )
                db.commit()
                if result.get("spool_slot"):
                    spool.acknowledge(
                        self.root, result["spool_key"], result["spool_slot"]
                    )
                return result["result"]
            except Exception:
                db.rollback()
                return "database_or_delivery_failure"

    def tick(self):
        if not settings.rf_scheduler_enabled:
            return 0
        for future in list(self.pending):
            if future.done():
                try:
                    outcome = future.result()
                    self.completed.append(outcome)
                    if outcome == DEFERRED and self.pending[future][0].startswith("mikrotik:"):
                        # Another process holds the lane: probe once per delay,
                        # not once per waiting router.
                        self.router_retry_at = time.monotonic() + DEFER_SECONDS
                except Exception:
                    self.completed.append("collector_failed")
                del self.pending[future]
        capacity = settings.rf_scheduler_concurrency - len(self.pending)
        if capacity <= 0:
            return 0
        # In-process state, not database leases, decides whether the lane is free:
        # a crashed worker's unexpired lease must never stall the other routers.
        running = [key for key, _ in self.pending.values()]
        router_slots = 0 if time.monotonic() < self.router_retry_at else max(
            0, settings.rf_scheduler_router_lanes - sum(k.startswith("mikrotik:") for k in running)
        )
        busy = {int(key.rsplit(":", 1)[1]) for key in running if key.rsplit(":", 1)[1].isdigit()}
        with self.factory() as db:
            spool.reconcile(self.root, db)
            configured(db)
            claimed = claim(
                db,
                self.worker_id,
                limit=min(capacity, settings.rf_scheduler_batch_size),
                router_slots=router_slots,
                busy_devices=busy,
            )
            db.commit()
        for pair in claimed:
            self.pending[self.pool.submit(self.one, pair)] = pair
        return len(claimed)

    def close(self):
        self.pool.shutdown(wait=True)
