"""Which recorded evidence exists for each kind of problem. Never a diagnosis.

Deterministic and private to staff. A category is `supported` only by a fresh
recorded condition on this service's reviewed dependencies, `not_supported`
only when the same source was measured and showed no such condition, and
`insufficient_evidence` otherwise. Several categories can be supported at once.
"""
from datetime import timedelta
from sqlalchemy import or_, select
from app.down_detector.models import OutageState
from app.models.entities import Device, MonitoringAlert, NetworkLink, Sector
from app.services.rf_analytics_queries import utc
from app.tower_health.models import TowerFinding

FRESH = timedelta(minutes=15)
WIRELESS = {"low_signal", "low_snr", "modulation_fallback", "rising_noise", "wireless_outage"}
CONGESTION = {"high_utilization", "low_capacity", "interface_utilization"}
POWER = {"commercial_power_lost", "ups_warning", "ups_on_battery", "battery_charge_low", "ups_runtime_low", "supply_warning",
         "low_dc_voltage", "low_battery_voltage"}
POWER_OUTAGE = {"confirmed_commercial_power_outage", "backup_power_warning", "suspected_power_failure"}
HARDWARE = {"overheating", "ethernet_failure"}


def verdict(category, supported, measured, note):
    status = "supported" if supported else "not_supported" if measured else "insufficient_evidence"
    return {"category": category, "status": status, "evidence": supported[:10], "note": note}


def classify(db, service, private, *, at, powercode=None):
    since = at - FRESH
    libreqos = [r for r in private.get("libreqos") or [] if r.get("freshness") == "current"]
    device = db.get(Device, service.device_id) if service.device_id else None
    sector = db.get(Sector, service.sector_id) if service.sector_id else None
    ap = (sector.device_id if sector else None) or (device.parent_device_id if device else None)
    links = list(db.scalars(
        select(NetworkLink).where(or_(NetworkLink.a_site_id == service.site_id, NetworkLink.z_site_id == service.site_id))
        .order_by(NetworkLink.id).limit(20))) if service.site_id else []
    ends = {i for l in links for i in (l.a_device_id, l.z_device_id) if i} - {ap, service.device_id}
    routers = {i for i, role in db.execute(
        select(Device.id, Device.role).where(Device.wisp_site_id == service.site_id, Device.enabled.is_(True)).limit(500))
        if role and "router" in role.lower()} if service.site_id else set()
    alerts = list(db.scalars(select(MonitoringAlert).where(
        MonitoringAlert.device_id.in_({i for i in {service.device_id, ap} | ends | routers if i}),
        MonitoringAlert.state == "active", MonitoringAlert.updated_at >= since, MonitoringAlert.updated_at <= at)
        .order_by(MonitoringAlert.id).limit(500)))
    states = {s.key: s for s in db.scalars(select(OutageState).where(
        OutageState.key.in_([f"device:{i}" for i in {service.device_id, ap} | routers if i] + [f"site:{service.site_id}"]),
        OutageState.last_seen >= since, OutageState.last_seen <= at))}
    findings = list(db.scalars(select(TowerFinding).where(
        TowerFinding.site_id == service.site_id, TowerFinding.state.in_(["active", "acknowledged"]),
        TowerFinding.rule.in_(POWER), TowerFinding.last_seen >= since))) if service.site_id else []

    def recorded(ids, rules):
        return [{"kind": "monitoring_alert", "id": a.id, "device_id": a.device_id, "rule": a.rule, "at": utc(a.updated_at).isoformat()}
                for a in alerts if a.device_id in ids and a.rule in rules]

    def down(ids):
        return [{"kind": "down_detector", "key": s.key, "classification": s.classification, "at": utc(s.last_seen).isoformat()}
                for i in sorted(ids) if (s := states.get(f"device:{i}")) and s.state == "down"]

    def seen(ids):
        return bool(ids) and all(f"device:{i}" in states and states[f"device:{i}"].state in {"up", "down", "degraded"} for i in ids)

    own = {service.device_id} - {None}
    capabilities = private.get("capabilities", {})
    shaping = [{"kind": "powercode_libreqos_comparison", **{k: f[k] for k in ("direction", "powercode_configured_mbps", "libreqos_configured_mbps")}}
               for f in (powercode or {}).get("findings", []) if f["pattern"] == "configured_shaping_difference"]
    compared = (powercode or {}).get("status") == "current" and any((r.get("metrics") or {}).get("configured_mbps") for r in libreqos)
    site = states.get(f"site:{service.site_id}")
    power = [{"kind": "tower_finding", "id": f.id, "device_id": f.device_id, "rule": f.rule, "at": utc(f.last_seen).isoformat()} for f in findings]
    if site and site.classification in POWER_OUTAGE:
        power.append({"kind": "down_detector", "key": site.key, "classification": site.classification, "at": utc(site.last_seen).isoformat()})
    power_measured = bool(site and (site.evidence.get("signals") or {}).get("commercial_power") is not None)
    router_down = down(routers)
    upstream = bool(power or router_down or down({ap} - {None}))
    cpe = recorded(own, HARDWARE)
    if not upstream:
        # A subscriber radio that is dark together with its tower is not evidence
        # against the radio.
        cpe += down(own)
        availability = private.get("device_availability", {})
        if availability.get("freshness") == "fresh" and availability.get("status") in {"down", "offline"}:
            cpe.append({"kind": "device_availability", "device_id": service.device_id, "at": availability["at"]})
    account = [{"kind": "service_status", "status": service.status}] if service.status not in {"active", "unknown"} else []
    logical = [{"kind": "libreqos_finding", "pattern": f["pattern"], "direction": f["direction"], "at": r["observed_at"]}
               for r in libreqos for f in r["findings"] if f["pattern"] == "logical_parent_capacity_pressure"]
    ap_ids, link_measured = {ap} - {None}, [x for x in private.get("backhaul_links", []) if x.get("freshness") == "fresh"]
    rows = [
        verdict("incorrect_shaping_configuration", shaping, compared,
                "Configured rates differ; the policy applied to traffic is not verified."),
        verdict("wireless_signal_degradation", recorded(own, WIRELESS),
                any(capabilities.get(k) == "fresh" for k in ("signal_dbm", "snr_db")), "Sustained radio thresholds on the customer's equipment."),
        verdict("access_point_congestion", recorded(ap_ids, CONGESTION), False,
                "Sustained load on the recorded access point. Absence of an alert is not proof of spare capacity."),
        verdict("backhaul_congestion", recorded(ends, CONGESTION), False,
                "Sustained load on a recorded backhaul endpoint; the customer's traffic path is not traced."),
        verdict("router_failure", router_down, seen(routers), "Independent failed signals from a router at the service site."),
        verdict("site_power_failure", power, power_measured, "Recorded utility, UPS or supply evidence at the service site."),
        verdict("customer_equipment_problem", cpe, not upstream and seen(own), "Evidence limited to the customer's own device."),
        verdict("account_or_service_status", account, service.status == "active", "Recorded service status only; billing is never read or changed here."),
    ]
    missing = [r["category"] for r in rows if r["status"] == "insufficient_evidence"]
    rows.append({"category": "missing_or_insufficient_evidence", "status": "supported" if missing else "not_supported",
                 "evidence": [{"kind": "unmeasured_category", "category": c} for c in missing],
                 "note": "These possibilities cannot be ruled in or out from recorded data."})
    return {"assessed_at": at.isoformat(), "categories": rows, "logical_shaping_pressure": logical[:10],
            "cause_confirmed": False, "requires_human_review": True,
            "scope": "Recorded evidence by category; co-occurrence is not a cause. Logical LibreQoS nodes are not physical towers."}
