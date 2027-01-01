"""Real PostgreSQL/concurrent polling benchmark; synthetic transport only."""

import argparse, json, time, uuid, tempfile, os, sys, traceback
from contextlib import ExitStack
from unittest.mock import patch
from app.services.monitoring_spool import directory as private_spool_directory
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, text, select, func, update, event
from threading import Lock
from sqlalchemy.orm import sessionmaker, Session
from app.services.monitoring_profile import PollProfile
from app.services.monitoring_diagnostics import RuntimeDiagnostics, Explain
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


# 1,000 is the unchanged acceptance workload. 500 is the separate, owner-approved
# capacity class of one host (docs/release/PERFORMANCE-POLICY.md); never a substitute.
DESIGNATED = (500, 1000)


def device_argument(parser):
    parser.add_argument("--devices", type=int, choices=DESIGNATED, default=1000)


def measure(size, *, sustained=False, diagnostic_rounds=None, mature_history=None, before_measurement=None, combined_observer=None):
    if not (
        settings.offline_mode
        and settings.app_env == "staging"
        and settings.synthetic_monitoring_enabled
        and settings.rf_scheduler_enabled
    ):
        raise ValueError("Explicit isolated synthetic scheduler required")
    if size not in (250, 500, 1000):
        raise ValueError("Unsupported benchmark size")
    if diagnostic_rounds is not None and (not sustained or size not in DESIGNATED or diagnostic_rounds not in (120,721)):
        raise ValueError("Extended diagnostic requires an explicit120/721-round designated sustained profile")
    if mature_history is not None and (size not in DESIGNATED or mature_history not in (0,60,100,1000,2000)):
        raise ValueError('Unsupported retained-history diagnostic')
    if before_measurement is not None and mature_history is None:
        raise ValueError("Support coordination is limited to separate mature diagnostics")
    if combined_observer is not None and (size not in DESIGNATED or mature_history!=1000 or before_measurement is not None):
        raise ValueError("Separate mature1000 combined diagnostic required")
    combined_report=None
    seed_depth = mature_history or 0
    round_count = diagnostic_rounds if diagnostic_rounds is not None else (60 if sustained else 6)
    if sustained and size not in DESIGNATED:
        raise ValueError("Sustained acceptance requires a designated device count")
    engine = create_engine(settings.database_url, pool_size=10, max_overflow=0)
    with engine.connect() as c:
        if c.scalar(text("SELECT current_database()")) != "nwo_noc":
            raise ValueError("Disposable nwo_noc database required")
    schema = "noc92_bench_" + uuid.uuid4().hex[:12]
    with engine.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    profile = PollProfile(stack_profile=os.environ.get('NOC_MONITORING_STACK_PROFILE') == '1')
    diagnostics = RuntimeDiagnostics()

    class ProfiledSession(Session):
        def rollback(self):
            error = sys.exc_info()
            if error[0] and len(diagnostics.failures) < 10:
                diagnostics.failures.append({'type': error[0].__name__, 'frames': [
                    {'file': os.path.basename(f.filename), 'line': f.lineno, 'function': f.name}
                    for f in traceback.extract_tb(error[2])[-8:]]})
            return super().rollback()

        def commit(self):
            with profile.measure('transaction.commit'):
                return super().commit()

    # Keep the existing benchmark autoflush/defaults and resource profile.
    factory = sessionmaker(scoped, class_=ProfiledSession)
    # A fixed future anchor lets the separately prepared synthetic history end
    # immediately before real dashboard requests, without rewriting any sample.
    base = datetime.now(timezone.utc)+timedelta(minutes=60) if combined_observer is not None else datetime.now(timezone.utc)
    rounds = []
    # Bounded statement categories only; never SQL text, parameters or credentials.
    sql_counts = {}
    sql_lock = Lock()

    def statement_verb(statement, context):
        verb = statement.lstrip().split(None, 1)[0].upper()
        if verb == 'WITH' and getattr(getattr(context, 'compiled', None), 'statement', None) is not None:
            if getattr(context.compiled.statement, 'is_select', False):
                return 'SELECT'
        return verb if verb in {'SELECT','INSERT','UPDATE','DELETE','SAVEPOINT','RELEASE'} else 'OTHER'

    def count_sql(conn, cursor, statement, params, context, executemany):
        verb = statement_verb(statement, context)
        with sql_lock:
            sql_counts[verb] = sql_counts.get(verb, 0) + 1

    def sql_start(conn, cursor, statement, params, context, executemany):
        context._noc121_started = time.perf_counter_ns()
        context._noc121_phase = profile.phase

    def sql_end(conn, cursor, statement, params, context, executemany):
        verb = statement_verb(statement, context)
        profile.record('sql.' + context._noc121_phase + '.' + verb,
                       time.perf_counter_ns() - context._noc121_started)

    instrumentation = ExitStack()
    diagnostics.start()
    profile.start_sampler()
    instrumentation.callback(profile.close_sampler)
    instrumentation.callback(diagnostics.close)
    event.listen(ProfiledSession, 'loaded_as_persistent', diagnostics.loaded)
    event.listen(ProfiledSession, 'transient_to_pending', diagnostics.created)
    event.listen(engine.pool, 'checkout', diagnostics.checkout)
    event.listen(engine.pool, 'checkin', diagnostics.checkin)
    for target, event_name, callback in (
        (ProfiledSession, 'loaded_as_persistent', diagnostics.loaded),
        (ProfiledSession, 'transient_to_pending', diagnostics.created),
        (engine.pool, 'checkout', diagnostics.checkout),
        (engine.pool, 'checkin', diagnostics.checkin),
    ):
        instrumentation.callback(event.remove, target, event_name, callback)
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
        mature_preparation = None
        if mature_history is not None:
            seed_started = time.monotonic()
            from app.monitoring_seed import seed
            seed(factory, seed_depth, base)
            seed_seconds = time.monotonic()-seed_started
            backfill_started=time.monotonic();rebuilt=0
            if hasattr(TelemetrySample,'alert_projection'):
                from app.monitoring_backfill import batch
                cursor=0
                while True:
                    with factory() as db:
                        result=batch(db,after=cursor,limit=500,execute=True);db.commit()
                    rebuilt+=result['rebuilt'];cursor=result['after']
                    if result['scanned']==0:break
            mature_preparation={'seed_seconds':seed_seconds,'backfill_seconds':time.monotonic()-backfill_started,'rebuilt_rows':rebuilt,'seed_samples_and_receipts':seed_depth*size}
            with scoped.begin() as connection:
                connection.execute(text(f'ANALYZE "{schema}".telemetry_samples'))
                connection.execute(text(f'ANALYZE "{schema}".monitoring_receipts'))
        if before_measurement is not None:
            before_measurement()
        if combined_observer is not None:
            remaining=(base-datetime.now(timezone.utc)).total_seconds()
            if remaining<0:raise ValueError('Combined fixture preparation exceeded fixed60-minute budget; no measured rounds executed')
            wait_started=time.monotonic()
            while remaining>0:
                time.sleep(min(30,remaining))
                remaining=(base-datetime.now(timezone.utc)).total_seconds()
            mature_preparation['fixture_start_at']=base.isoformat()
            mature_preparation['clock_alignment_wait_seconds']=time.monotonic()-wait_started
            combined_observer.start(factory,base)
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
                diagnostic_delay = max(0, time.monotonic() - soak_started - n * 30) if diagnostic_rounds is not None else None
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
                if combined_observer is not None and hasattr(combined_observer,'begin_round'):
                    combined_observer.begin_round(n+1,at)
                round_started_at=datetime.now(timezone.utc).isoformat()
                profile.reset()
                diagnostics.reset()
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
                        raise ValueError("Incomplete monitoring batch: " + json.dumps(diagnostics.failures))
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
                        "started_at":round_started_at,
                        "completed_at":datetime.now(timezone.utc).isoformat(),
                        "sql_statements": {k: v - sql_before.get(k, 0) for k, v in sql_counts.items()},
                        "samples": accepted,
                        "phase_profile_inclusive": profile.snapshot(),
                        "elapsed_seconds": round(elapsed, 3),
                        "polls_per_second": round(size / elapsed, 2),
                        "active_alerts": active,
                        "resources": resource_elapsed(resources_start, elapsed),
                        "runtime_diagnostics": diagnostics.snapshot(),
                        "stack_profile": profile.stack_snapshot(),
                        "profile_aggregation_lock": profile.lock_snapshot(),
                    }
                )
                # Outside the unchanged timed workload. Never use these reads to
                # skip collection, acknowledgments, validation or a slow round.
                with factory() as db:
                    state = {
                        'samples': db.scalar(select(func.count(TelemetrySample.id))),
                        'receipts': db.scalar(select(func.count(MonitoringReceipt.id))),
                        'leased': db.scalar(select(func.count(MonitoringJob.key)).where(MonitoringJob.state == 'leased')),
                        'due': db.scalar(select(func.count(MonitoringJob.key)).where(MonitoringJob.enabled, MonitoringJob.next_due_at <= at)),
                        'outbox': monitoring_spool.count(root),
                        'covered_devices': db.scalar(select(func.count(func.distinct(TelemetrySample.device_id)))),
                        'incorrect_device_counts': db.scalar(select(func.count()).select_from(
                            select(TelemetrySample.device_id).group_by(TelemetrySample.device_id)
                            .having(func.count() != seed_depth+n+1).subquery())),
                        'duplicate_sample_slots': db.scalar(select(func.count()).select_from(
                            select(TelemetrySample.device_id,TelemetrySample.sampled_at)
                            .group_by(TelemetrySample.device_id,TelemetrySample.sampled_at)
                            .having(func.count() > 1).subquery())),
                        'incorrect_receipt_devices': db.scalar(select(func.count()).select_from(MonitoringReceipt)
                            .join(MonitoringJob,MonitoringJob.key == MonitoringReceipt.job_key)
                            .join(TelemetrySample,TelemetrySample.id == MonitoringReceipt.sample_id)
                            .where(MonitoringJob.device_id != TelemetrySample.device_id)),
                    }
                    checkpoint = db.execute(text("SELECT json_build_object('timed',checkpoints_timed,'requested',checkpoints_req,'write_ms',checkpoint_write_time,'sync_ms',checkpoint_sync_time,'buffers_checkpoint',buffers_checkpoint,'backend_fsync',buffers_backend_fsync) FROM pg_stat_bgwriter")).scalar_one()
                if diagnostic_rounds is not None:
                    # Diagnostic-only read, outside timing; never alters history or acceptance.
                    with factory() as db:
                        size_bytes = db.scalar(text("SELECT sum(pg_total_relation_size(quote_ident(:schema)||'.'||quote_ident(tablename))) FROM pg_tables WHERE schemaname=:schema"), {'schema': schema})
                        first_device = db.scalar(select(Device.id).order_by(Device.id).limit(1))
                        recent = db.scalar(select(func.count()).select_from(select(TelemetrySample.id).where(TelemetrySample.device_id == first_device).order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(100).subquery()))
                    rounds[-1]['extended_history_observation'] = {'database_bytes': int(size_bytes or 0), 'retained_samples': state['samples'], 'recent_window_rows_first_device': recent, 'scheduled_start_delay_seconds': diagnostic_delay, 'processing_exceeded_poll_interval': elapsed > 30}
                rounds[-1]['stability'] = state
                rounds[-1]['checkpoint_counters'] = checkpoint
                if (state['samples'] != (seed_depth+n+1)*size or state['receipts'] != (seed_depth+n+1)*size
                    or state['covered_devices'] != size
                    or any(state[k] for k in ('leased','due','outbox','incorrect_device_counts','duplicate_sample_slots','incorrect_receipt_devices'))
                    or rounds[-1]['runtime_diagnostics']['pool']['checked_out']
                    or rounds[-1]['runtime_diagnostics']['pool']['checkouts'] != rounds[-1]['runtime_diagnostics']['pool']['checkins']):
                    raise ValueError('Sustained sample/receipt/backlog/connection integrity failed')
                if combined_observer is not None:
                    rounds[-1]["combined_customer_mappings"]=combined_observer.customers
                    rounds[-1]["component_mode"]=(combined_observer.schedule[n] if getattr(combined_observer,"schedule",None) else "F")
                if mature_history is not None:
                    rounds[-1]["diagnostic_seed_depth"] = seed_depth
                if sustained or mature_history is not None:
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
        if combined_observer is not None:
            combined_report=combined_observer.stop()
            combined_observer=None
        with factory() as db:
            first_id = db.scalar(select(Device.id).order_by(Device.id).limit(1))
            history_since = base+timedelta(seconds=(round_count-1)*30)-timedelta(days=1)
            plans = {
                'history': db.execute(Explain(select(TelemetrySample.id, TelemetrySample.sampled_at, TelemetrySample.raw_data)
                    .where(TelemetrySample.device_id == first_id, TelemetrySample.sampled_at >= history_since)
                    .order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(100))).scalar_one(),
                'receipt_duplicate': db.execute(Explain(select(MonitoringReceipt.id)
                    .where(MonitoringReceipt.job_key == f'synthetic:{first_id}', MonitoringReceipt.sample_id == -1).limit(1))).scalar_one(),
            }
            if hasattr(monitoring_alerts, 'RECEIPT_HISTORY'):
                plans['combined_receipt_history'] = db.execute(Explain(monitoring_alerts.history_source(db, receipt=True) if hasattr(monitoring_alerts, 'history_source') else monitoring_alerts.RECEIPT_HISTORY), {
                    'history_device': first_id, 'history_since': history_since,
                    'receipt_job': f'synthetic:{first_id}', 'receipt_sample': -1,
                }).scalar_one()
            if hasattr(scheduler, 'POLL_SNAPSHOT'):
                plans['materialized_job_lock'] = db.execute(Explain(scheduler.POLL_SNAPSHOT), {
                    'poll_job_key': f'synthetic:{first_id}', 'poll_token': 'diagnostic-no-lease',
                    'poll_now': base+timedelta(seconds=(round_count-1)*30),
                }).scalar_one()
            started = time.perf_counter()
            snapshot = health(db, now=base + timedelta(seconds=(round_count - 1) * 30))
            health_ms = (time.perf_counter() - started) * 1000
            if db.scalar(select(func.count(MonitoringReceipt.id))) != size * (seed_depth + round_count):
                raise ValueError("Missing or duplicate durable monitoring receipts")
            if db.scalar(select(func.count(TelemetrySample.id))) != size * (seed_depth + round_count):
                raise ValueError("Monitoring sample count mismatch")
            if snapshot["failures_24h"] != 0:
                raise ValueError("Monitoring failures during acceptance")
            latency = db.execute(
                text(
                    f'SELECT avg(duration_ms),max(duration_ms) FROM "{schema}".monitoring_attempts'
                )
            ).one()
            return {
                **({"combined_workload":combined_report} if combined_report is not None else {}),
                "devices": size,
                "mature_diagnostic": mature_history is not None,
                "seed_samples_per_device": seed_depth,
                "mature_preparation": mature_preparation,
                "total_retained_samples_and_receipts": size*(seed_depth+round_count),
                "query_plans_after_all_measurements": plans,
                "diagnostic_sampling_enabled": profile.stack_profile,
                "spool_parent": "explicit_private_volume" if spool_parent else "temporary_storage_not_durable_acceptance",
                "sites": 40,
                "concurrency": settings.rf_scheduler_concurrency,
                "rounds": rounds,
                "samples_and_unique_receipts": size * round_count,
                "sustained": sustained,
                "extended_diagnostic": diagnostic_rounds is not None,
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
        try:
            if combined_observer is not None:
                combined_observer.stop()
        finally:
            instrumentation.close()
            with engine.begin() as c:
                c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            engine.dispose()



if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    device_argument(arguments)
    designated = arguments.parse_args().devices
    for size in (250, 500, 1000):
        if size <= designated:
            print(json.dumps(measure(size)), flush=True)
