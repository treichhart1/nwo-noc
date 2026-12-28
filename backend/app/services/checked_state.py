"""One read-only answer to "was this device recently reachable, and by which check?".

A device with a TCP check keeps that result. Otherwise its enrolled ICMP
collector answers. Devices with neither are not counted as monitored. Total
packet loss becomes "down" only with the existing repeated-loss alert.
"""
from datetime import timezone

from sqlalchemy import and_, case, exists, literal, select

from app.models.entities import Device, MonitoringAlert, MonitoringJob, TelemetrySample


def icmp(ids=None):
    """Latest ICMP result per enabled job; the job names the exact sample."""
    unreachable = exists().where(
        MonitoringAlert.device_id == MonitoringJob.device_id, MonitoringAlert.rule == "device_unreachable", MonitoringAlert.state == "active")
    sample = and_(TelemetrySample.device_id == MonitoringJob.device_id, TelemetrySample.sampled_at == MonitoringJob.last_valid_sample_at,
                  TelemetrySample.raw_data["reachability_v1"].is_not(None))
    query = select(
        MonitoringJob.device_id.label("device_id"), MonitoringJob.last_valid_sample_at.label("at"), TelemetrySample.latency_ms.label("latency"),
        case((TelemetrySample.packet_loss_percent < 100, literal("up")), (and_(TelemetrySample.packet_loss_percent >= 100, unreachable), literal("down")),
             else_=literal("unknown")).label("state"),
    ).join(Device, Device.id == MonitoringJob.device_id).outerjoin(TelemetrySample, sample).where(
        MonitoringJob.kind == "reachability", MonitoringJob.enabled.is_(True), Device.monitor_enabled.is_(False))
    return query if ids is None else query.where(MonitoringJob.device_id.in_(ids))


def checked():
    """Every device with a reachability check, once."""
    tcp = select(Device.id.label("device_id"), Device.monitor_last_checked_at.label("at"), Device.monitor_latency_ms.label("latency"),
                 Device.monitor_status.label("state")).where(Device.monitor_enabled.is_(True))
    return tcp.union_all(icmp())


def describe(db, devices):
    """Attach the response-only fields; nothing is written."""
    found = {}
    ids = [d.id for d in devices if not d.monitor_enabled]
    for start in range(0, len(ids), 1000):
        for row in db.execute(icmp(ids[start:start + 1000])):
            found[row.device_id] = row
    for d in devices:
        row = found.get(d.id)
        d.checked_by = "tcp" if d.monitor_enabled else "icmp" if row else None
        d.checked_state = d.monitor_status if d.monitor_enabled else row.state if row else None
        at = d.monitor_last_checked_at if d.monitor_enabled else row.at if row else None
        d.checked_at = at.replace(tzinfo=timezone.utc) if at and at.tzinfo is None else at
    return devices
