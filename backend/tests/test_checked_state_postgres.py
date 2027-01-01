"""The dashboard counts devices watched by ICMP, never guesses and writes nothing."""
from datetime import datetime, timedelta, timezone

from app.api.routes import device, devices, monitoring_summary
from app.models.entities import Device, MonitoringAlert, MonitoringJob, TelemetrySample
from app.services.operational_readiness import snapshot
from test_rf_postgres_integration import postgres_db


def add(db, name, *, loss=None, age=60, alert=False, tcp=None, enabled=True):
    now = datetime.now(timezone.utc)
    d = Device(source="synthetic", external_id=name, name=name, enabled=True, authorized=True, monitor_enabled=tcp is not None,
               monitor_status=tcp or "unknown", monitor_last_checked_at=now if tcp else None)
    db.add(d)
    db.flush()
    at = now - timedelta(seconds=age) if loss is not None else None
    db.add(MonitoringJob(key=f"reachability:{d.id}", device_id=d.id, kind="reachability", interval_seconds=60, enabled=enabled, last_valid_sample_at=at))
    if at:
        db.add(TelemetrySample(device_id=d.id, sampled_at=at, latency_ms=None if loss == 100 else 10.0, packet_loss_percent=loss,
                               raw_data={"reachability_v1": {"received": 0 if loss == 100 else 5}}))
    if alert:
        db.add(MonitoringAlert(device_id=d.id, series="reachability", rule="device_unreachable", category="reachability",
                               severity="critical", state="active", episode=1, first_seen_at=now, updated_at=now, evidence={}))
    db.flush()
    return d.id


def test_icmp_devices_are_counted_with_repeated_loss_and_unknowns_kept_apart(postgres_db):
    db = postgres_db
    ids = {"up": add(db, "up", loss=0), "down": add(db, "down", loss=100, alert=True), "first-loss": add(db, "first-loss", loss=100),
           "stale": add(db, "stale", loss=0, age=3600), "never": add(db, "never"), "tcp": add(db, "tcp", loss=100, alert=True, tcp="up"),
           "off": add(db, "off", loss=0, enabled=False)}
    view = {d.id: d for d in devices(q=None, status=None, authorized=None, site=None, limit=500, db=db, _=None)}
    assert {k: (view[i].checked_by, view[i].checked_state) for k, i in ids.items()} == {
        "up": ("icmp", "up"), "down": ("icmp", "down"), "first-loss": ("icmp", "unknown"), "stale": ("icmp", "up"),
        "never": ("icmp", "unknown"), "tcp": ("tcp", "up"), "off": (None, None)}
    assert device(ids["down"], db=db, _=None).checked_state == "down"
    summary = monitoring_summary(db=db, _=None)
    assert (summary.enabled_devices, summary.fresh_up_devices, summary.fresh_down_devices, summary.stale_devices, summary.never_checked_devices) == (6, 2, 1, 2, 1)
    assert summary.average_latency_ms == 10.0
    ready = snapshot(db)
    assert (ready["monitored_devices"], ready["fresh_up"], ready["fresh_down"], ready["missing_checks"], ready["stale_checks"]) == (6, 2, 1, 1, 1)
    # A read-only projection: the TCP monitor's own state is never written.
    assert not db.dirty and db.get(Device, ids["down"]).monitor_status == "unknown"
