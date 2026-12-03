"""Real PostgreSQL/concurrent polling benchmark; synthetic transport only."""

import json, time, uuid, tempfile, os
from contextlib import ExitStack
from unittest.mock import patch
from app.services.monitoring_spool import directory as private_spool_directory
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, text, select, func, update, event
from threading import Lock
from sqlalchemy.orm import sessionmaker, Session
from app.services.monitoring_profile import PollProfile
from app.services import monitoring_scheduler as scheduler
from app.services import monitoring_alerts, monitoring_spool
from app.core.config import settings
from app.core.database import Base
from app.models.entities import (
    Device,
    Site,
    NetworkLink,
    MonitoringJob,
    MonitoringAlert,
    MonitoringReceipt,
    TelemetrySample,
)
from app.services.monitoring_scheduler import run_batch
from app.services.monitoring_health import health
from app.services.process_resources import (
    snapshot as resource_snapshot,
    elapsed as resource_elapsed,
)


def measure(size, *, sustained=False):
    if not (
        settings.offline_mode
        and settings.app_env == "staging"
        and settings.synthetic_monitoring_enabled
        and settings.rf_scheduler_enabled
    ):
        raise ValueError("Explicit isolated synthetic scheduler required")
    if size not in (250, 500, 1000):
        raise ValueError("Unsupported benchmark size")
    round_count = 60 if sustained else 6
    if sustained and size != 1000:
        raise ValueError("Sustained acceptance requires 1,000 devices")
    engine = create_engine(settings.database_url, pool_size=10, max_overflow=0)
    with engine.connect() as c:
        if c.scalar(text("SELECT current_database()")) != "nwo_noc":
            raise ValueError("Disposable nwo_noc database required")
    schema = "noc92_bench_" + uuid.uuid4().hex[:12]
    with engine.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    profile = PollProfile()

    class ProfiledSession(Session):
        def commit(self):
            with profile.measure('transaction.commit'):
                return super().commit()

    # Keep the existing benchmark autoflush/defaults and resource profile.
    factory = sessionmaker(scoped, class_=ProfiledSession)
    base = datetime.now(timezone.utc)
    rounds = []
    # Bounded statement categories only; never SQL text, parameters or credentials.
    sql_counts = {}
    sql_lock = Lock()

    def count_sql(conn, cursor, statement, params, context, executemany):
        verb = statement.lstrip().split(None, 1)[0].upper()
        if verb not in {"SELECT", "INSERT", "UPDATE", "DELETE", "SAVEPOINT", "RELEASE"}:
            verb = "OTHER"
        with sql_lock:
            sql_counts[verb] = sql_counts.get(verb, 0) + 1

    def sql_start(conn, cursor, statement, params, context, executemany):
        context._noc121_started = time.perf_counter_ns()
        context._noc121_phase = profile.phase

    def sql_end(conn, cursor, statement, params, context, executemany):
        verb = statement.lstrip().split(None, 1)[0].upper()
        if verb not in {'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'SAVEPOINT', 'RELEASE'}:
            verb = 'OTHER'
        profile.record('sql.' + context._noc121_phase + '.' + verb,
                       time.perf_counter_ns() - context._noc121_started)

    instrumentation = ExitStack()
    for module, name, label in (
        (scheduler, 'claim', 'scheduler.claim'),
        (scheduler, 'execute', 'scheduler.execute'),
        (scheduler, 'stage', 'storage.stage'),
        (scheduler, 'process', 'alerts.process'),
        (scheduler, 'vectors', 'alerts.current_vector'),
        (monitoring_alerts, 'vectors', 'alerts.history_vector'),
        (monitoring_alerts, 'rules', 'alerts.rules'),
        (monitoring_spool, 'pending', 'outbox.read'),
        (monitoring_spool, 'put', 'outbox.put'),
        (monitoring_spool, 'acknowledge', 'outbox.acknowledge'),
        (monitoring_spool, 'reconcile', 'outbox.reconcile'),
    ):
        instrumentation.enter_context(patch.object(module, name, profile.wrap(label, getattr(module, name))))
    instrumentation.enter_context(patch.object(os, 'fsync', profile.wrap('durability.fsync', os.fsync)))
    measured_collector = profile.wrap('collector', scheduler.collect)
    event.listen(engine, "before_cursor_execute", count_sql)
    event.listen(engine, "before_cursor_execute", sql_start)
    event.listen(engine, "after_cursor_execute", sql_end)
    try:
        Base.metadata.create_all(scoped)
        with factory() as db:
            sites = [
                Site(name=f"Synthetic POP {i}", site_type="pop") for i in range(40)
            ]
            db.add_all(sites)
            db.flush()
            vendors = ["Ubiquiti", "Cambium", "Racom", "Aviat", "MikroTik"]
            devices = [
                Device(
                    source="synthetic",
                    external_id=f"noc92-{i}",
                    name=f"Synthetic device {i}",
                    vendor=vendors[i % 5],
                    wisp_site_id=sites[i % 40].id,
                    enabled=True,
                )
                for i in range(size)
            ]
            db.add_all(devices)
            db.flush()
            for i, d in enumerate(devices):
                if i % 5 in (2, 3):
                    db.add(
                        NetworkLink(
                            name=f"Synthetic microwave {i}",
                            a_device_id=d.id,
                            z_device_id=devices[(i + 1) % size].id,
                            a_site_id=sites[i % 40].id,
                            z_site_id=sites[(i + 1) % 40].id,
                        )
                    )
                db.add(
                    MonitoringJob(
                        key=f"synthetic:{d.id}",
                        device_id=d.id,
                        kind="synthetic",
                        interval_seconds=15,
                        timeout_seconds=1,
                        lease_seconds=120,
                        next_due_at=base,
                        fixture={"mode": "weak", "latency_ms": 2},
                    )
                )
            db.commit()
        spool_parent = os.environ.get("NOC_BENCHMARK_SPOOL_ROOT")
        if sustained and not spool_parent:
            raise ValueError("Sustained acceptance requires explicit persistent spool")
        if spool_parent:
            private_spool_directory(spool_parent)
        with tempfile.TemporaryDirectory(prefix="noc92-spool-", dir=spool_parent) as root:
            soak_started = time.monotonic()
            for n in range(round_count):
                if sustained:
                    time.sleep(max(0, soak_started + n * 30 - time.monotonic()))
                cycle = n % 6
                at = base + timedelta(seconds=n * 30)
                if n == 3 or (sustained and cycle in (0, 3)):
                    with factory() as db:
                        db.execute(
                            update(MonitoringJob).values(
                                fixture={"mode": "normal" if cycle == 3 else "weak", "latency_ms": 2}
                            )
                        )
                        db.commit()
                profile.reset()
                sql_before = dict(sql_counts)
                resources_start = resource_snapshot()
                started = time.perf_counter()
                accepted = 0
                while True:
                    r = run_batch(
                        worker_id="benchmark",
                        collector=measured_collector,
                        session_factory=factory,
                        now=at,
                        spool_dir=root,
                    )
                    accepted += r.get("success", 0)
                    if not r["claimed"]:
                        break
                    if r["success"] != r["claimed"]:
                        raise ValueError("Incomplete monitoring batch")
                elapsed = time.perf_counter() - started
                if accepted != size:
                    raise ValueError("Missing accepted monitoring samples")
                with factory() as db:
                    active = db.scalar(
                        select(func.count(MonitoringAlert.id)).where(
                            MonitoringAlert.state == "active"
                        )
                    )
                if cycle == 2 and active <= 0:
                    raise ValueError("Degradation evidence failed to raise alert")
                if cycle == 5 and active != 0:
                    raise ValueError("Verified recovery failed to clear alert")
                rounds.append(
                    {
                        "round": n + 1,
                        "sql_statements": {k: v - sql_before.get(k, 0) for k, v in sql_counts.items()},
                        "samples": accepted,
                        "phase_profile_inclusive": profile.snapshot(),
                        "elapsed_seconds": round(elapsed, 3),
                        "polls_per_second": round(size / elapsed, 2),
                        "active_alerts": active,
                        "resources": resource_elapsed(resources_start, elapsed),
                    }
                )
                if sustained:
                    # Outside the timed round; retain every measurement even if later rounds fail.
                    journal = os.path.join(spool_parent, "soak-progress.jsonl")
                    with open(journal, "a", encoding="utf8") as stream:
                        stream.write(json.dumps(rounds[-1]) + "\n")
                        stream.flush()
                        os.fsync(stream.fileno())
                    fd = os.open(spool_parent, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
            wall_seconds = time.monotonic() - soak_started
        with factory() as db:
            started = time.perf_counter()
            snapshot = health(db, now=base + timedelta(seconds=(round_count - 1) * 30))
            health_ms = (time.perf_counter() - started) * 1000
            if db.scalar(select(func.count(MonitoringReceipt.id))) != size * round_count:
                raise ValueError("Missing or duplicate durable monitoring receipts")
            if db.scalar(select(func.count(TelemetrySample.id))) != size * round_count:
                raise ValueError("Monitoring sample count mismatch")
            if snapshot["failures_24h"] != 0:
                raise ValueError("Monitoring failures during acceptance")
            latency = db.execute(
                text(
                    f'SELECT avg(duration_ms),max(duration_ms) FROM "{schema}".monitoring_attempts'
                )
            ).one()
            return {
                "devices": size,
                "spool_parent": "explicit_private_volume" if spool_parent else "temporary_storage_not_durable_acceptance",
                "sites": 40,
                "concurrency": settings.rf_scheduler_concurrency,
                "rounds": rounds,
                "samples_and_unique_receipts": size * round_count,
                "sustained": sustained,
                "wall_seconds": round(wall_seconds, 3),
                "scheduled_interval_seconds": 30 if sustained else None,
                "health_query_ms": round(health_ms, 2),
                "source_history_bytes": int(
                    db.scalar(
                        text(
                            "SELECT sum(pg_total_relation_size(quote_ident(:schema)||'.'||quote_ident(tablename))) FROM pg_tables WHERE schemaname=:schema AND tablename IN ('telemetry_samples','monitoring_jobs','monitoring_attempts','monitoring_alerts','monitoring_receipts')"
                        ),
                        {"schema": schema},
                    )
                    or 0
                ),
                "collection_mean_ms": round(latency[0], 2),
                "collection_max_ms": round(latency[1], 2),
                "recovery_validation": "three distinct normal samples clear RF condition; virtual 30-second schedule, actual concurrent PostgreSQL processing",
                "transport": "synthetic 2ms fixture; not real-device capacity or production SLA",
                "profile_scope": "Concurrent inclusive wall time; nested phases overlap; SQL timings include driver/lock waits, never statements or parameters; original autoflush/resources/durability retained",
            }
    finally:
        instrumentation.close()
        with engine.begin() as c:
            c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


if __name__ == "__main__":
    for size in (250, 500, 1000):
        print(json.dumps(measure(size)), flush=True)
