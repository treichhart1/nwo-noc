"""Consecutive/hysteretic RF evidence from stored typed samples. No remediation."""

from datetime import timedelta
from statistics import median
from sqlalchemy import select, literal, true, bindparam, case, cast, Text
from app.models.entities import TelemetrySample, MonitoringAlert, AuditLog, MonitoringReceipt
from app.services.monitoring_collectors import (
    RadioObservation,
    MicrowaveObservation,
    NormalizedRFTelemetry,
    RouterSnapshot,
    MODULATIONS,
)
from app.services.rf_analytics_queries import utc
from app.services.standard_observation import (
    reachability_points,
    routing_points,
    specifications as enrolled_rules,
    standard_points,
)


def vectors(row):
    if getattr(row, "verified_projection", None) is not None:
        from app.services.monitoring_projection import decode
        return decode(row)
    raw = row.raw_data or {}
    at = utc(row.sampled_at)
    out = []

    def item(series, metrics, *, state=None, context=None, link_id=None, ethernet=None):
        out.append(
            {
                "series": series,
                "at": at,
                "source_id": row.id,
                "metrics": metrics,
                "radio_status": state,
                "context": context,
                "link_id": link_id,
                "ethernet_status": ethernet,
            }
        )

    try:
        if "rf_radio_v2" in raw:
            o = RadioObservation.model_validate(raw["rf_radio_v2"])
            m = o.measurements
            if o.observed_at != at:
                return []
            item(
                "radio",
                {
                    "signal": m.rssi_dbm,
                    "snr": m.snr_db,
                    "noise": m.noise_floor_dbm,
                    "capacity": m.link_capacity_mbps,
                    "modulation": MODULATIONS.get(o.modulation),
                    "utilization": m.utilization_percent,
                    "temperature": m.temperature_c,
                    "uptime": m.uptime_seconds,
                },
                state=o.radio_status,
                context=(o.mapping_digest, m.frequency_mhz, m.channel_width_mhz),
            )
        elif "rf_microwave_v1" in raw:
            o = MicrowaveObservation.model_validate(raw["rf_microwave_v1"])
            link = raw.get("microwave_link_id")
            if (
                o.observed_at != at
                or not isinstance(link, int)
                or isinstance(link, bool)
            ):
                return []
            for key, c in o.carriers.items():
                m = c.measurements
                item(
                    "microwave:" + key,
                    {
                        "signal": m.local_rsl_dbm,
                        "snr": m.snr_db,
                        "capacity": m.capacity_mbps,
                        "modulation": MODULATIONS.get(c.modulation),
                        "utilization": m.utilization_percent,
                        "temperature": m.temperature_c,
                        "uptime": o.measurements.uptime_seconds,
                    },
                    state=c.radio_status,
                    context=(o.mapping_digest, link, m.frequency_mhz, m.bandwidth_mhz),
                    link_id=link,
                )
            states = [c.radio_status for c in o.carriers.values()]
            item(
                "microwave",
                {},
                state=(
                    "down"
                    if states and all(s == "down" for s in states)
                    else "up" if states and all(s == "up" for s in states) else None
                ),
                ethernet=o.ethernet_status,
                context=(o.mapping_digest, link),
                link_id=link,
            )
        elif "rf_observation_v1" in raw:
            o = NormalizedRFTelemetry.model_validate(raw["rf_observation_v1"])
            m = o.measurements
            if o.observed_at != at:
                return []
            item(
                "radio",
                {
                    "signal": m.rssi_dbm,
                    "snr": m.snr_db,
                    "noise": m.noise_floor_dbm,
                    "capacity": m.link_capacity_mbps,
                    "temperature": m.temperature_c,
                    "uptime": m.uptime_seconds,
                },
                state=o.radio_status,
                context=(o.profile, m.frequency_mhz, m.channel_width_mhz),
            )
        elif "rf_metrics_v1" in raw:
            # Existing UISP ingestion already verifies explicit units. Feed its
            # stored evidence into the SAME hysteretic evaluator, never infer
            # link state, traffic utilization or unsupported vendor metrics.
            from app.services.rf_metrics import normalize_rf_metrics
            m = normalize_rf_metrics(raw["rf_metrics_v1"])
            item("radio", {"signal": m.get("rssi_dbm"), "snr": m.get("snr_db"),
                           "noise": m.get("noise_floor_dbm"), "capacity": m.get("link_capacity_mbps"),
                           "temperature": m.get("temperature_c"), "uptime": m.get("uptime_seconds")},
                 context=("uisp-rf-metrics-v1", m.get("frequency_mhz"), m.get("channel_width_mhz")))
        elif "mikrotik_v1" in raw:
            # Source strings/identity/addresses are deliberately not diagnostic evidence.
            value = raw["mikrotik_v1"]
            temp = value.get("temperature_c")
            temp = (
                temp
                if isinstance(temp, (int, float))
                and not isinstance(temp, bool)
                and -100 <= temp <= 200
                else None
            )
            interfaces = value.get("interfaces", [])
            states = [
                i.get("running")
                for i in interfaces
                if isinstance(i, dict) and i.get("disabled") is False
            ]
            item(
                "network",
                {
                    "temperature": temp,
                    "uptime": (
                        value.get("uptime_seconds")
                        if isinstance(value.get("uptime_seconds"), (int, float))
                        and not isinstance(value.get("uptime_seconds"), bool)
                        and 0 <= value["uptime_seconds"] <= 315360000
                        else None
                    ),
                },
                ethernet=(
                    "down"
                    if states and any(s is False for s in states)
                    else "up" if states and all(s is True for s in states) else None
                ),
                context=("mikrotik-read-only",),
            )
            if value.get("routing"):
                routing_points(value["routing"], item, at, 64)
        elif "standard_v1" in raw:
            standard_points(raw["standard_v1"], item, at)
        elif "reachability_v1" in raw:
            reachability_points(raw["reachability_v1"], item)
    except (ValueError, KeyError, TypeError):
        return []
    return out


def rules(points, now, policy, specifications=None):
    specifications = specifications if specifications is not None else {
        "low_signal": (
            "signal",
            lambda v: v < policy.signal_enter,
            lambda v: v >= policy.signal_clear,
            "rf",
            "warning",
        ),
        "low_snr": (
            "snr",
            lambda v: v < policy.snr_enter,
            lambda v: v >= policy.snr_clear,
            "rf",
            "warning",
        ),
        "low_capacity": (
            "capacity",
            lambda v: v < policy.capacity_enter,
            lambda v: v >= policy.capacity_clear,
            "rf",
            "warning",
        ),
        "high_utilization": (
            "utilization",
            lambda v: v >= policy.utilization_enter,
            lambda v: v <= policy.utilization_clear,
            "rf",
            "warning",
        ),
        "overheating": (
            "temperature",
            lambda v: v > policy.temperature_enter,
            lambda v: v <= policy.temperature_clear,
            "hardware",
            "critical",
        ),
        "wireless_outage": (
            "radio_status",
            lambda v: v == "down",
            lambda v: v == "up",
            "rf",
            "critical",
        ),
        "ethernet_failure": (
            "ethernet_status",
            lambda v: v == "down",
            lambda v: v == "up",
            "ethernet",
            "critical",
        ),
        "rising_noise": (
            "noise_change",
            lambda v: v >= policy.noise_rise_db,
            lambda v: v < policy.noise_rise_db / 2,
            "rf",
            "warning",
        ),
        "modulation_fallback": (
            "modulation_change",
            lambda v: v <= -policy.modulation_drop_bits,
            lambda v: v > -policy.modulation_drop_bits / 2,
            "rf",
            "warning",
        ),
    }
    result = {}
    previous = None
    reference = []
    reference_baselines = {}
    for index, point in enumerate(points):
        reset = previous and (
            point["context"] != previous["context"]
            or (point["at"] - previous["at"]).total_seconds() > policy.max_gap_seconds
            or point["metrics"].get("uptime") is not None
            and previous["metrics"].get("uptime") is not None
            and point["metrics"]["uptime"] < previous["metrics"]["uptime"]
        )
        if reset:
            result = {}
            reference = []
            reference_baselines = {}
        fresh = 0 <= (now - point["at"]).total_seconds() <= policy.stale_seconds
        # Interior stale points reset every rule's counters to unknown. Keep
        # their context, uptime and reference measurements, but avoid evaluating
        # nine rules whose result the next point necessarily replaces. Evaluate
        # the final point even when stale, preserving its reported values.
        if not fresh and index + 1 < len(points):
            result = {}
            reference.append(point)
            previous = point
            continue
        for name, (field, enter, clear, category, severity) in specifications.items():
            item = result.get(name)
            if item is None:
                item = result[name] = {
                    "state": "unknown",
                    "enter": 0,
                    "clear": 0,
                    "category": category,
                    "severity": severity,
                }
            value = (
                point.get(field)
                if field in {"radio_status", "ethernet_status"}
                else point["metrics"].get(field)
            )
            if field in {"noise_change", "modulation_change"}:
                metric = "noise" if field == "noise_change" else "modulation"
                # A disjoint preceding four-sample reference, never a guessed vendor baseline.
                # The same disjoint first four samples remain the reference
                # until the exact existing context/uptime/gap reset. Compute
                # their median once per call/reset, never across transactions.
                if metric not in reference_baselines and len(reference) >= 4:
                    prior = [p['metrics'].get(metric) for p in reference[:4]
                             if p['metrics'].get(metric) is not None]
                    reference_baselines[metric] = median(prior) if len(prior) >= 4 else None
                baseline = reference_baselines.get(metric)
                measured = point["metrics"].get(metric)
                value = (
                    measured - baseline
                    if measured is not None and baseline is not None
                    else None
                )
            if not fresh or value is None:
                item.update(state="unknown", enter=0, clear=0)
            elif enter(value):
                item["enter"] += 1
                item["clear"] = 0
                if item["enter"] >= policy.consecutive:
                    item["state"] = "active"
            elif clear(value):
                item["clear"] += 1
                item["enter"] = 0
                if item["clear"] >= policy.clear_samples:
                    item["state"] = "clear"
            else:
                item["enter"] = item["clear"] = 0
            item["value"] = value
        reference.append(point)
        previous = point
    return result


def update_alert(
    db,
    device_id,
    series,
    rule,
    state,
    *,
    now,
    category="rf",
    severity="warning",
    evidence=None,
    cache=None,
):
    row = cache.get((series, rule)) if cache is not None else db.scalar(
        select(MonitoringAlert)
        .where(
            MonitoringAlert.device_id == device_id,
            MonitoringAlert.series == series,
            MonitoringAlert.rule == rule,
        )
        .with_for_update()
    )
    if row is None and state != "active":
        return
    if row is None:
        row = MonitoringAlert(
            device_id=device_id,
            series=series,
            rule=rule,
            state=state,
            category=category,
            severity=severity,
            first_seen_at=now,
            updated_at=now,
            evidence=evidence or {},
        )
        db.add(row)
        db.flush()
        if cache is not None:
            cache[(series, rule)] = row
        event = "opened"
    else:
        old = row.state
        event = None
        if state == "clear":
            state = "cleared"
        if state == "active" and row.cleared_at:
            row.episode += 1
            row.first_seen_at = now
            row.cleared_at = None
            event = "recurred"
        elif state == "cleared" and old != "cleared":
            row.cleared_at = now
            event = "cleared"
        elif old != state:
            event = "evidence_changed"
        row.state = state
        row.updated_at = now
        row.evidence = evidence or {}
    if event:
        db.add(
            AuditLog(
                action="monitoring.alert_" + event,
                entity_type="monitoring_alert",
                entity_id=str(row.id),
                created_at=now,
                details={
                    "episode": row.episode,
                    "state": row.state,
                    "rule": rule,
                    "category": category,
                    "execution_enabled": False,
                },
            )
        )
    return event


def history_statement(device_id, now):
    return (select(TelemetrySample.id, TelemetrySample.sampled_at, TelemetrySample.raw_data)
        .where(
            TelemetrySample.device_id == device_id,
            TelemetrySample.sampled_at >= now - timedelta(days=1),
        ).order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(100))


# Reuse SQL structure, never parameter values, rows or parsed observations.
HISTORY_ROWS = (select(TelemetrySample.id, TelemetrySample.sampled_at, TelemetrySample.raw_data)
    .where(TelemetrySample.device_id == bindparam('history_device', type_=TelemetrySample.device_id.type),
           TelemetrySample.sampled_at >= bindparam('history_since', type_=TelemetrySample.sampled_at.type))
    .order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(100))


def _receipt_history_statement(source=HISTORY_ROWS):
    history = source.subquery()
    anchor = select(literal(True).label('anchor')).subquery()
    duplicate = select(MonitoringReceipt.id).where(
        MonitoringReceipt.job_key == bindparam('receipt_job', type_=MonitoringReceipt.job_key.type),
        MonitoringReceipt.sample_id == bindparam('receipt_sample', type_=MonitoringReceipt.sample_id.type),
    ).limit(1).scalar_subquery()
    return (select(history, duplicate.label('duplicate'))
        .select_from(anchor.outerjoin(history, true()))
        .order_by(history.c.sampled_at.desc(), history.c.id.desc()))


RECEIPT_HISTORY = _receipt_history_statement()


def projected_history():
    from app.services.monitoring_projection import valid_expression
    valid = valid_expression()
    return (select(TelemetrySample.id, TelemetrySample.sampled_at,
                   case((valid, None), else_=TelemetrySample.raw_data).label('raw_data'),
                   # Parse and validate once in decode(), rather than a driver
                   # JSON parse followed by Python shape checks and copies.
                   # The exact database source/time/digest guards stay intact.
                   case((valid, cast(TelemetrySample.alert_projection, Text)), else_=None).label('verified_projection'))
        .where(TelemetrySample.device_id == bindparam('history_device', type_=TelemetrySample.device_id.type),
               TelemetrySample.sampled_at >= bindparam('history_since', type_=TelemetrySample.sampled_at.type))
        .order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(100))


# PostgreSQL SHA256 and compact projections are not emulated by SQLite fixtures.
PROJECTED_HISTORY = projected_history()
PROJECTED_RECEIPT_HISTORY = _receipt_history_statement(PROJECTED_HISTORY)


def history_source(db, *, receipt=False):
    if db.get_bind().dialect.name != 'postgresql':
        return RECEIPT_HISTORY if receipt else HISTORY_ROWS
    return PROJECTED_RECEIPT_HISTORY if receipt else PROJECTED_HISTORY


def read_vectors(db, row):
    from app.services.monitoring_projection import InvalidProjection
    try:
        return vectors(row)
    except InvalidProjection:
        # Corrupt/unsupported derived shape: re-read canonical raw in this same transaction.
        raw = db.execute(select(TelemetrySample.id, TelemetrySample.sampled_at, TelemetrySample.raw_data)
                         .where(TelemetrySample.id == row.id)).one()
        return vectors(raw)

ALERT_ROWS = (select(MonitoringAlert).where(
    MonitoringAlert.device_id == bindparam('alert_device', type_=MonitoringAlert.device_id.type),
).order_by(MonitoringAlert.id).with_for_update())


def history_receipt_snapshot(db, device_id, job_key, sample_id, *, now):
    """Same locked transaction; no cache. Include a receipt result with empty history.

    Read before adding this attempt's receipt, exactly as the former duplicate
    query did. The sample is already flushed by staging. The uncorrelated scalar
    is an initplan, not a repeated lookup for every historical sample.
    """
    rows = list(db.execute(history_source(db, receipt=True), {
        'history_device': device_id, 'history_since': now-timedelta(days=1),
        'receipt_job': job_key, 'receipt_sample': sample_id,
    }))
    return [r for r in rows if r.id is not None], bool(rows[0].duplicate)


def group_history(db, rows):
    """Same per-series/time last-write policy, without global tuple/sort churn.

    Each point still passes
    read_vectors; no history, validation, baseline or reset is omitted/cached.
    Per-series insertion order equals the former stable global chronological sort.
    """
    grouped, ranks = {}, {}
    ordinal = 0
    for row in reversed(rows):
        for vector in read_vectors(db, row):
            key, at = vector["series"], vector["at"]
            points = grouped.get(key)
            if points is None:
                grouped[key] = points = {}
                ranks[key] = (at, ordinal)
            elif at < ranks[key][0]:
                ranks[key] = (at, ordinal)
            points[at] = vector
            ordinal += 1
    return {key: [grouped[key][at] for at in sorted(grouped[key])]
            for key in sorted(grouped, key=ranks.__getitem__)}


def process(db, device_id, *, now, policy, history_rows=None):
    rows = history_rows if history_rows is not None else list(
        db.execute(history_source(db), {'history_device': device_id, 'history_since': now-timedelta(days=1)})
    )
    series = group_history(db, rows)
    # execute() holds the per-device advisory lock. Lock existing alerts once,
    # rather than querying the same device for every rule. No cross-poll cache.
    alerts = list(db.scalars(ALERT_ROWS, {'alert_device': device_id}))
    cache = {(a.series, a.rule): a for a in alerts}
    seen = set()
    for key, points in series.items():
        latest = points[-1]
        for name, state in rules(points, now, policy, enrolled_rules(key, policy)).items():
            if key.startswith("microwave:") and name == "wireless_outage":
                name = "carrier_failure"
                state["severity"] = "warning"
            seen.add((key, name))
            update_alert(
                db,
                device_id,
                key,
                name,
                state["state"],
                cache=cache,
                now=now,
                category=state["category"],
                severity=state["severity"],
                evidence={
                    "source_table": "telemetry_samples",
                    "latest_sample_id": latest["source_id"],
                    "observed_at": latest["at"].isoformat(),
                    "link_id": latest["link_id"],
                    "processing_delay_ms": (
                        max(0, (now - latest["at"]).total_seconds() * 1000)
                        if latest["at"] <= now
                        else None
                    ),
                    "value": state["value"],
                    "consecutive_enter": state["enter"],
                    "consecutive_clear": state["clear"],
                    "root_cause": "unconfirmed",
                    "freshness": (
                        "fresh"
                        if 0
                        <= (now - latest["at"]).total_seconds()
                        <= policy.stale_seconds
                        else "stale_or_future"
                    ),
                },
            )
    for row in alerts:
        if row.category != "monitoring" and (row.series, row.rule) not in seen and row.state != "cleared":
            update_alert(
                db,
                device_id,
                row.series,
                row.rule,
                "unknown",
                cache=cache,
                now=now,
                category=row.category,
                severity=row.severity,
                evidence={
                    "reason": "missing_or_invalid_data",
                    "root_cause": "unconfirmed",
                },
            )

    # Same locked device/transaction only: reuse for the collector condition.
    # No cache survives a poll, commit, rollback or process restart.
    return cache
