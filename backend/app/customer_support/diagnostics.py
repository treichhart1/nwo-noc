"""Bounded private reads; never polls equipment or returns private topology to visitors."""

import math
from datetime import timedelta
from sqlalchemy import select, func, or_
from app.core.config import settings
from app.customers.models import CustomerAccount, CustomerService, IncidentCustomer
from app.customers.evidence import confirmed_impact, source_times_current
from app.models.entities import Device, TelemetrySample, NetworkLink
from app.down_detector.models import OutageEpisode
from app.services.rf_analytics_queries import utc
from .models import now


def finite_measurement(value):
    """Response projection only; retain canonical stored observations unchanged."""
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def collect(db, customer_id, service_id, *, at=None):
    at = at or now()
    account = db.get(CustomerAccount, customer_id)
    service = db.get(CustomerService, service_id)
    if (
        not account
        or not service
        or service.customer_id != customer_id
        or account.source_deleted_at
        or service.source_deleted_at
        or not source_times_current(account.last_synced_at,service.last_synced_at,at,settings.customer_support_source_max_age_seconds)
    ):
        return {
            "at": at.isoformat(),
            "evidence_status": "unavailable",
            "reason": "customer_source_unavailable",
        }, {"capabilities": {}, "source_status": "unavailable"}
    private = {
        "service_id": service.id,
        "customer_id": customer_id,
        "tower_id": service.site_id,
        "device_id": service.device_id,
        "sector_id": service.sector_id,
        "service_status": service.status,
        "capabilities": {},
    }
    safe = {
        "at": at.isoformat(),
        "evidence_status": "unavailable",
        "service_status": service.status
        if service.status in {"active", "suspended", "disconnected"}
        else "unknown",
        "known_outage": False,
        "maintenance": False,
    }
    if service.mapping_state != "verified":
        return safe, private | {"source_status": "mapping_unverified"}
    affected = select(IncidentCustomer.incident_id).where(
        confirmed_impact(service.id,at),
    )
    episode = db.scalar(
        select(OutageEpisode)
        .where(
            OutageEpisode.incident_id.in_(affected),
            OutageEpisode.status == "active",
            OutageEpisode.confirmed_at <= at,
        )
        .order_by(OutageEpisode.confirmed_at.desc())
        .limit(1)
    )
    if episode:
        safe["known_outage"] = True
        private["incident_id"] = episode.incident_id
        private["affected_service_count"] = db.scalar(
            select(func.count(func.distinct(IncidentCustomer.service_id))).where(
                IncidentCustomer.incident_id == episode.incident_id
                ,IncidentCustomer.classification=='confirmed'
                ,IncidentCustomer.evaluated_at>=at-timedelta(minutes=15)
                ,IncidentCustomer.evaluated_at<=at
            )
        )
    from app.services.maintenance_scope import current as maintenance_scope

    # Includes the serving device, its recorded parents and the only upstream path.
    maintenance = maintenance_scope(db, now=at).device(
        service.device_id, service.site_id, category="reachability"
    )
    if maintenance:
        private["maintenance"] = maintenance
    safe["maintenance"] = maintenance is not None
    device = db.get(Device, service.device_id) if service.device_id else None
    if device:
        private["device_availability"] = {
            "status": device.monitor_status,
            "freshness": "fresh"
            if device.monitor_last_checked_at
            and 0 <= (at - utc(device.monitor_last_checked_at)).total_seconds() <= 300
            else "stale_or_unavailable",
            "at": device.monitor_last_checked_at.isoformat()
            if device.monitor_last_checked_at
            else None,
        }
        parent = (
            db.get(Device, device.parent_device_id) if device.parent_device_id else None
        )
        if parent:
            private["access_point"] = {
                "id": parent.id,
                "status": parent.monitor_status,
                "freshness": "fresh"
                if parent.monitor_last_checked_at
                and 0
                <= (at - utc(parent.monitor_last_checked_at)).total_seconds()
                <= 300
                else "stale_or_unavailable",
                "at": parent.monitor_last_checked_at.isoformat()
                if parent.monitor_last_checked_at
                else None,
            }
        samples = list(
            db.scalars(
                select(TelemetrySample)
                .where(TelemetrySample.device_id == device.id)
                .order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc())
                .limit(10)
            )
        )
        # Separate collectors write separate samples: an ICMP result carries no
        # radio reading and must not hide the newest one.
        newest = {
            k: next((r for r in samples if finite_measurement(getattr(r, k)) is not None), None)
            for k in ["signal_dbm", "latency_ms", "packet_loss_percent"]
        }

        def current(row):
            return row is not None and 0 <= (at - utc(row.sampled_at)).total_seconds() <= 300

        if samples:
            sample = samples[0]
            fresh = 0 <= (at - utc(sample.sampled_at)).total_seconds() <= 300
            safe["evidence_status"] = "fresh" if fresh else "stale"
            private["history"] = [
                {
                    "id": r.id,
                    "at": r.sampled_at.isoformat(),
                    "latency_ms": finite_measurement(r.latency_ms),
                    "packet_loss_percent": finite_measurement(r.packet_loss_percent),
                    "signal_dbm": finite_measurement(r.signal_dbm),
                }
                for r in samples
            ]
            private["capabilities"] = {
                k: ("fresh" if current(row) else "stale") if row else "unavailable"
                for k, row in newest.items()
            }
            # Only this verified service's bounded numeric measurements, never names/IPs/raw payloads.
            safe["measurements"] = {
                k: getattr(row, k) if current(row) else None for k, row in newest.items()
            }
            from app.services.monitoring_alerts import vectors

            for row in samples:
                ratios = [p["metrics"]["snr"] for p in vectors(row) if p["metrics"].get("snr") is not None]
                if ratios:
                    private["snr_db"] = ratios[-1]
                    private["capabilities"]["snr_db"] = "fresh" if current(row) else "stale"
                    break
    private["backhaul_links"] = (
        [
            {"id": r.id, "status": "unavailable_without_fresh_link_evidence"}
            for r in db.scalars(
                select(NetworkLink)
                .where(
                    or_(
                        NetworkLink.a_site_id == service.site_id,
                        NetworkLink.z_site_id == service.site_id,
                    )
                )
                .order_by(NetworkLink.id)
                .limit(10)
            )
        ]
        if service.site_id
        else []
    )
    from app.tower_health.models import TowerCurrent

    tower = db.get(TowerCurrent, service.site_id) if service.site_id else None
    private["tower_availability"] = (
        {
            "state": tower.report.get("state", "unknown"),
            "at": tower.assessed_at.isoformat(),
            "freshness": "fresh"
            if 0 <= (at - utc(tower.assessed_at)).total_seconds() <= 300
            else "stale",
        }
        if tower
        else {"state": "unknown", "freshness": "unavailable"}
    )
    from app.down_detector.models import OutageState

    for link in private["backhaul_links"]:
        state = db.get(OutageState, "link:" + str(link["id"]))
        if state:
            link.update(
                status=state.state
                if 0 <= (at - utc(state.last_seen)).total_seconds() <= 300
                else "unknown",
                at=state.last_seen.isoformat(),
                freshness="fresh"
                if 0 <= (at - utc(state.last_seen)).total_seconds() <= 300
                else "stale",
            )
    from app.customer_health.service import safe_projection, evidence as health_evidence
    from app.customers.powercode_health import profile as powercode_profile
    from .evidence_categories import classify
    private["libreqos"] = health_evidence(db, service.id, at=at)
    private["evidence_categories"] = classify(
        db, service, private, at=at, powercode=powercode_profile(db, service.id, private["libreqos"], at=at)
    )
    safe["customer_performance"] = safe_projection(private["libreqos"])
    # Canonical authorization and measurement freshness are different facts.
    # The operator view previously always fell back to "unavailable" because
    # only the rejected paths populated source_status.
    private['source_status'] = 'authorized_local_records'
    private['telemetry_freshness'] = safe['evidence_status']
    private['assessed_at'] = at.isoformat()
    from .operations import outage_announcement
    approved_notice=outage_announcement(db,service.id,at)
    if approved_notice:safe['approved_announcement']=approved_notice
    return safe, private
