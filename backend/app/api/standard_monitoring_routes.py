"""Private, read-only views of recorded network monitoring evidence."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, or_, select
from app.api.deps import require_operator
from app.api.monitoring_reliability_routes import run
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import Device, MonitoringAlert, MonitoringJob, NetworkLink, Sector, Site, TelemetrySample
from app.services import maintenance_scope
from app.services.rf_analytics_queries import utc
from app.services.standard_observation import summarize, tower_values

router = APIRouter(prefix="/api/monitoring/standard", tags=["Network monitoring"], dependencies=[Depends(require_operator)])
KEYS = {"snmp": "standard_v1", "reachability": "reachability_v1", "mikrotik": "mikrotik_v1"}
RECENT = timedelta(days=1)


def latest(db, device_id, key, now):
    """Newest sample of one collector, bounded to one day of indexed history."""
    return db.scalar(
        select(TelemetrySample).where(
            TelemetrySample.device_id == device_id, TelemetrySample.sampled_at >= now - RECENT,
            TelemetrySample.sampled_at <= now, TelemetrySample.raw_data[key].is_not(None),
        ).order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(1))


def freshness(row, job, now):
    if row is None:
        return "missing"
    interval = job.interval_seconds if job else 60
    return "fresh" if (now - utc(row.sampled_at)).total_seconds() <= max(300, interval * 3) else "stale"


def router_interfaces(value, elapsed):
    """MikroTik byte deltas as rates; the same shape as a standard interface."""
    out = []
    for i in value.get("interfaces", []):
        def rate(name, scale=1.0):
            delta = i.get(name + "_delta")
            return delta * scale / elapsed if delta is not None and elapsed else None
        running, disabled = i.get("running"), i.get("disabled")
        rates = {
            "rx_mbps": rate("rx_bytes", 8e-6), "tx_mbps": rate("tx_bytes", 8e-6), "rx_pps": None, "tx_pps": None, "utilization_percent": None,
            "rx_errors_per_second": rate("rx_errors"), "tx_errors_per_second": rate("tx_errors"),
            "rx_discards_per_second": rate("rx_drops"), "tx_discards_per_second": rate("tx_drops")}
        out.append({
            "key": str(i.get("id"))[:64], "label": str(i.get("id"))[:64], "state": "ok",
            "admin": None if disabled is None else "down" if disabled else "up",
            "oper": None if running is None else "up" if running else "down",
            "speed_bps": None, "counter_bits": 64, "changes_1h": None, "rates": rates,
            "rate_state": "measured" if rates["rx_mbps"] is not None else "counter_reset" if value.get("counter_reset") else "baseline"})
    return out


def standard_interfaces(value):
    return [{
        "key": str(i["index"]), "label": i["label"], "state": i["state"], "admin": i.get("admin"), "oper": i.get("oper"),
        "speed_bps": i.get("speed_bps"), "counter_bits": i.get("counter_bits"), "changes_1h": len(i.get("changes", [])),
        "rates": i.get("rates") or {}, "rate_state": i.get("rate_state")} for i in value.get("interfaces", [])]


def previous_time(db, row, key):
    before = db.scalar(select(TelemetrySample.sampled_at).where(
        TelemetrySample.device_id == row.device_id, TelemetrySample.sampled_at < row.sampled_at,
        TelemetrySample.sampled_at >= row.sampled_at - RECENT, TelemetrySample.raw_data[key].is_not(None),
    ).order_by(TelemetrySample.sampled_at.desc()).limit(1))
    return (row.sampled_at - before).total_seconds() if before else None


def job_view(j):
    return {"kind": j.kind, "enabled": j.enabled, "interval_seconds": j.interval_seconds, "last_success_at": j.last_success_at,
            "consecutive_failures": j.failures, "error": j.last_error, "next_due_at": j.next_due_at}


@router.get("/devices")
def devices(offset: int = Query(0, ge=0, le=100000), limit: int = Query(25, ge=1, le=50), site_id: int | None = Query(None, ge=1),
            q: str = Query("", max_length=100), monitored: bool = False, db=Depends(get_db)):
    def load():
        now = datetime.now(timezone.utc)
        query = select(Device)
        if site_id:
            query = query.where(Device.wisp_site_id == site_id)
        if q:
            query = query.where(or_(Device.name.icontains(q, autoescape=True), Device.model.icontains(q, autoescape=True)))
        jobs_query = select(MonitoringJob.device_id).where(MonitoringJob.enabled.is_(True), MonitoringJob.kind != "synthetic")
        if monitored:
            query = query.where(Device.id.in_(jobs_query))
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        page = list(db.scalars(query.order_by(Device.name, Device.id).offset(offset).limit(limit)))
        ids = [d.id for d in page]
        jobs = {}
        for j in db.scalars(select(MonitoringJob).where(MonitoringJob.device_id.in_(ids)).order_by(MonitoringJob.key)):
            jobs.setdefault(j.device_id, []).append(j)
        counts = {}
        for device_id, severity, n in db.execute(select(MonitoringAlert.device_id, MonitoringAlert.severity, func.count()).where(
                MonitoringAlert.device_id.in_(ids), MonitoringAlert.state == "active").group_by(MonitoringAlert.device_id, MonitoringAlert.severity)):
            counts.setdefault(device_id, {})[severity] = n
        scope = maintenance_scope.current(db, now=now)
        items = []
        for d in page:
            mine = jobs.get(d.id, [])
            row = {"id": d.id, "name": d.name, "vendor": d.vendor, "model": d.model_name or d.model, "role": d.role, "firmware": d.firmware_version,
                   "site_id": d.wisp_site_id, "parent_device_id": d.parent_device_id, "collectors": [job_view(j) for j in mine],
                   "alerts": counts.get(d.id, {}), "maintenance": scope.device(d.id, d.wisp_site_id, category="reachability"),
                   "reachability": None, "reachability_freshness": "not_configured", "loss_percent": None, "latency_ms": None,
                   "management": "not_configured", "management_freshness": "not_configured", "cpu_percent": None, "memory_percent": None,
                   "uptime_seconds": None, "interfaces_up": None, "interfaces_total": None}
            for j in mine:
                if j.kind not in KEYS:
                    if row["management_freshness"] == "not_configured":
                        # Radio and microwave readings have their own views; report only the collector.
                        recent = j.last_success_at and (now - utc(j.last_success_at)).total_seconds() <= max(900, 3 * j.interval_seconds)
                        row["management_freshness"] = "fresh" if recent else "stale" if j.last_success_at else "missing"
                        row["management"] = j.last_error or ("reading" if recent else "no_recent_reading")
                    continue
                sample = latest(db, d.id, KEYS[j.kind], now)
                fresh = freshness(sample, j, now)
                if j.kind == "reachability":
                    row["reachability_freshness"] = fresh
                    if fresh == "fresh":
                        value = sample.raw_data["reachability_v1"]
                        row.update(reachability="responding" if value["received"] else "not_responding", loss_percent=value["loss_percent"],
                                   latency_ms=value["latency_avg_ms"])
                    continue
                row["management_freshness"] = fresh
                row["management"] = j.last_error or ("reading" if fresh == "fresh" else "no_recent_reading")
                if fresh == "fresh":
                    value = sample.raw_data[KEYS[j.kind]]
                    interfaces = [i for i in (standard_interfaces(value) if j.kind == "snmp" else router_interfaces(value, None)) if i["admin"] != "down"]
                    row.update(cpu_percent=sample.cpu_percent, memory_percent=sample.ram_percent, interfaces_total=len(interfaces),
                               interfaces_up=sum(i["oper"] == "up" for i in interfaces),
                               uptime_seconds=value["uptime_ticks"] / 100 if j.kind == "snmp" else value.get("uptime_seconds"))
            items.append(row)
        return {"generated_at": now, "total": total, "offset": offset, "limit": limit, "items": items}

    return run(db, load)


@router.get("/devices/{device_id}")
def device(device_id: int = Path(ge=1), db=Depends(get_db)):
    def load():
        now = datetime.now(timezone.utc)
        d = db.get(Device, device_id)
        if d is None:
            raise LookupError()
        jobs = {j.kind: j for j in db.scalars(select(MonitoringJob).where(MonitoringJob.device_id == device_id))}
        site = db.get(Site, d.wisp_site_id) if d.wisp_site_id else None
        out = {"generated_at": now, "id": d.id, "name": d.name, "vendor": d.vendor, "model": d.model_name or d.model, "role": d.role,
               "firmware": d.firmware_version, "site_id": d.wisp_site_id, "site_name": site.name if site else None,
               "collectors": [job_view(j) for j in jobs.values()], "sources": {}, "interfaces": [], "routing": [], "power": {},
               "environment": {}, "sensors": [], "ups": None, "reachability": None, "unavailable": {},
               "maintenance": maintenance_scope.current(db, now=now).device(d.id, d.wisp_site_id, category="reachability")}
        for kind, key in KEYS.items():
            sample = latest(db, device_id, key, now)
            if sample is None and kind not in jobs:
                continue
            fresh = freshness(sample, jobs.get(kind), now)
            out["sources"][kind] = {"freshness": fresh, "observed_at": sample.sampled_at if sample else None}
            if sample is None:
                continue
            value = sample.raw_data[key]
            if kind == "reachability":
                out["reachability"] = value | {"freshness": fresh}
                continue
            tag = {"source": kind, "freshness": fresh}
            routing = value.get("routing", [])
            out["routing"] += [{k: r.get(k) for k in ("protocol", "peer", "state", "status", "remote_as", "transitions", "established_seconds",
                                                    "prefixes", "changes", "last_up_at")} | tag for r in routing]
            if kind == "mikrotik":
                interfaces = router_interfaces(value, previous_time(db, sample, key))
                from app.integrations.mikrotik_advanced import power_evidence
                rows = ((value.get("advanced") or {}).get("resources") or {}).get("health")
                if rows:
                    out["power"] |= {k: v for k, v in power_evidence(rows).items() if v is not None}
                system = {"cpu_percent": sample.cpu_percent, "memory_percent": sample.ram_percent, "temperature_c": sample.temperature_c,
                          "uptime_seconds": value.get("uptime_seconds"), "routeros_version": value.get("routeros_version")}
            else:
                interfaces = standard_interfaces(value)
                metrics, power, missing = tower_values(value)
                out["power"] |= power
                out["unavailable"] |= missing
                out["environment"] |= {k: metrics[k] for k in ("temperature_c", "cabinet_temperature_c", "humidity_percent", "door_open") if k in metrics}
                out["ups"], out["sensors"] = value.get("ups"), value.get("sensors", [])
                system = {"cpu_percent": sample.cpu_percent, "memory_percent": sample.ram_percent, "temperature_c": sample.temperature_c,
                          "uptime_seconds": value["uptime_ticks"] / 100, "profile": value["profile"], "security": value["security"],
                          "continuity": value.get("continuity")}
            out["sources"][kind]["system"] = system
            out["interfaces"] += [i | tag for i in interfaces]
        alerts = list(db.scalars(select(MonitoringAlert).where(MonitoringAlert.device_id == device_id, MonitoringAlert.state != "cleared")
                                 .order_by(MonitoringAlert.id).limit(100)))
        out["alerts"] = maintenance_scope.annotate(db, [
            {"id": a.id, "device_id": a.device_id, "series": a.series, "rule": a.rule, "category": a.category, "severity": a.severity,
             "state": a.state, "first_seen_at": a.first_seen_at, "updated_at": a.updated_at} for a in alerts], now=now)
        return out

    return run(db, load)


SERIES = {"interface": ("rx_mbps", "tx_mbps", "utilization_percent", "errors_per_second", "discards_per_second"),
          "reachability": ("latency_ms", "loss_percent"),
          "system": ("cpu_percent", "memory_percent", "temperature_c"),
          "environment": ("cabinet_temperature_c", "humidity_percent"),
          "power": ("dc_voltage", "input_voltage", "output_voltage", "battery_charge_percent", "ups_load_percent", "reported_runtime_minutes")}


def total(rates, kind):
    pair = [rates.get(f"{side}_{kind}_per_second") for side in ("rx", "tx")]
    return sum(pair) if all(v is not None for v in pair) else None


@router.get("/devices/{device_id}/history")
def history(device_id: int = Path(ge=1), series: Literal["interface", "reachability", "system", "environment", "power"] = "reachability",
            source: Literal["snmp", "mikrotik"] = "snmp", interface: str = Query("", max_length=64), hours: int = Query(24, ge=1, le=168), db=Depends(get_db)):
    def load():
        now = datetime.now(timezone.utc)
        if db.get(Device, device_id) is None:
            raise LookupError()
        if series == "interface" and not interface:
            raise ValueError("Select one interface")
        key = "reachability_v1" if series == "reachability" else KEYS[source]
        # Bounded read: a week of one-minute samples is 10,080 rows.
        rows = db.execute(select(TelemetrySample.sampled_at, TelemetrySample.cpu_percent, TelemetrySample.ram_percent, TelemetrySample.temperature_c,
                                 TelemetrySample.raw_data[key]).where(
            TelemetrySample.device_id == device_id, TelemetrySample.sampled_at >= now - timedelta(hours=hours), TelemetrySample.sampled_at <= now,
            TelemetrySample.raw_data[key].is_not(None)).order_by(TelemetrySample.sampled_at.desc(), TelemetrySample.id.desc()).limit(12001)).all()
        truncated = len(rows) > 12000
        points, before = [], None
        for at, cpu, memory, temperature, value in reversed(rows[:12000]):
            at = utc(at)
            if series == "reachability":
                point = {"latency_ms": value.get("latency_avg_ms"), "loss_percent": value.get("loss_percent")}
            elif series == "system":
                point = {"cpu_percent": cpu, "memory_percent": memory, "temperature_c": temperature}
            elif series == "interface":
                listed = standard_interfaces(value) if source == "snmp" else router_interfaces(value, (at - before).total_seconds() if before else None)
                rates = next((i["rates"] for i in listed if i["key"] == interface), {})
                point = {k: rates.get(k) for k in ("rx_mbps", "tx_mbps", "utilization_percent")}
                point |= {"errors_per_second": total(rates, "errors"), "discards_per_second": total(rates, "discards")}
            elif source == "mikrotik":
                from app.integrations.mikrotik_advanced import power_evidence
                resources = (value.get("advanced") or {}).get("resources") or {}
                found = power_evidence(resources.get("health") or [])
                point = {k: found.get(k) for k in SERIES[series]}
            else:
                metrics, power, _ = tower_values(value)
                found = metrics | power
                point = {k: found.get(k) for k in SERIES[series]}
            points.append((at, point))
            before = at
        summarized = summarize(points)
        return {"device_id": device_id, "series": series, "source": source, "interface": interface or None, "hours": hours, "fields": SERIES[series],
                "samples": len(points), "truncated": truncated, "averaged": len(summarized) < len(points),
                "points": [{"at": at, **values} for at, values in summarized],
                "note": "Gaps are missing, restarted or unproven measurements and are never filled."}

    return run(db, load)


@router.get("/routing")
def routing(offset: int = Query(0, ge=0, le=10000), limit: int = Query(50, ge=1, le=100), db=Depends(get_db)):
    def load():
        now = datetime.now(timezone.utc)
        jobs = db.scalars(select(MonitoringJob).where(MonitoringJob.enabled.is_(True), MonitoringJob.kind.in_(["snmp", "mikrotik"]))
                          .order_by(MonitoringJob.device_id, MonitoringJob.kind).offset(offset).limit(limit + 1)).all()
        names = dict(db.execute(select(Device.id, Device.name).where(Device.id.in_({j.device_id for j in jobs}))).all())
        items = []
        for j in jobs[:limit]:
            sample = latest(db, j.device_id, KEYS[j.kind], now)
            for r in (sample.raw_data[KEYS[j.kind]].get("routing", []) if sample else []):
                items.append({"device_id": j.device_id, "device": names.get(j.device_id), "source": j.kind, "freshness": freshness(sample, j, now),
                              "observed_at": sample.sampled_at, **{k: r.get(k) for k in ("protocol", "peer", "state", "status", "remote_as",
                              "established_seconds", "prefixes", "last_up_at")}, "changes_24h": len(r.get("changes", []))})
        return {"generated_at": now, "items": items, "has_more": len(jobs) > limit}

    return run(db, load)


@router.get("/topology")
def topology(db=Depends(get_db)):
    def load():
        from app.customer_health.models import HealthServer
        from app.customers.models import CustomerService
        from app.down_detector.models import OutageEpisode, OutageState
        now = datetime.now(timezone.utc)
        sites = list(db.scalars(select(Site).order_by(Site.id).limit(501)))
        links = list(db.scalars(select(NetworkLink).order_by(NetworkLink.id).limit(1001)))
        states = {s.key: s for s in db.scalars(select(OutageState).where(OutageState.kind.in_(["site", "link"])))}
        services = dict(db.execute(select(CustomerService.site_id, func.count()).where(
            CustomerService.status == "active", CustomerService.source_deleted_at.is_(None), CustomerService.mapping_state == "verified",
            CustomerService.site_id.is_not(None)).group_by(CustomerService.site_id)).all())
        equipment = dict(db.execute(select(Device.wisp_site_id, func.count()).where(Device.enabled.is_(True), Device.wisp_site_id.is_not(None)).group_by(Device.wisp_site_id)).all())
        scope = maintenance_scope.current(db, now=now)

        def recorded(key):
            s = states.get(key)
            if s is None:
                return {"state": "not_measured", "classification": None, "observed_at": None}
            fresh = (now - utc(s.last_seen)).total_seconds() <= 900
            return {"state": s.state if fresh else "stale", "classification": s.classification if fresh else None, "observed_at": s.last_seen}

        episodes = list(db.scalars(select(OutageEpisode).where(OutageEpisode.status == "active").order_by(OutageEpisode.started_at).limit(200)))
        return {
            "generated_at": now, "truncated": len(sites) > 500 or len(links) > 1000,
            "physical": {
                "sites": [{"id": s.id, "name": s.name, "type": s.site_type, "devices": equipment.get(s.id, 0), "verified_active_services": services.get(s.id, 0),
                           "maintenance": scope.sites.get(s.id) or scope.downstream_sites.get(s.id), **recorded(f"site:{s.id}")} for s in sites[:500]],
                "links": [{"id": l.id, "name": l.name, "type": l.link_type, "a_site_id": l.a_site_id, "z_site_id": l.z_site_id, "inventory_status": l.status,
                           "maintenance": scope.links.get(l.id), **recorded(f"link:{l.id}")} for l in links[:1000]],
                "sectors": db.scalar(select(func.count()).select_from(Sector)),
                "note": "Recorded physical links. An alternate link is not proof of working failover."},
            "logical": {
                "servers": [{"id": h.id, "name": h.name, "status": h.status, "circuits": h.circuit_count, "last_success_at": h.last_success_at}
                            for h in db.scalars(select(HealthServer).order_by(HealthServer.id).limit(100))],
                "note": "LibreQoS shaping hierarchy. Its nodes are not towers or cables and are never merged with the physical topology."},
            "episodes": [{"id": e.id, "key": e.key, "parent_id": e.parent_id, "classification": e.classification, "confidence": e.confidence,
                          "started_at": e.started_at, "incident_id": e.incident_id} for e in episodes],
        }

    return run(db, load)


@router.get("/configuration")
def configuration(db=Depends(get_db)):
    def load():
        now = datetime.now(timezone.utc)
        kinds = {k: {"enabled": e, "failing": f} for k, e, f in db.execute(select(
            MonitoringJob.kind, func.count().filter(MonitoringJob.enabled.is_(True)),
            func.count().filter(MonitoringJob.enabled.is_(True), MonitoringJob.failures > 0)).group_by(MonitoringJob.kind))}
        legacy = 0
        for ident in db.scalars(select(MonitoringJob.device_id).where(MonitoringJob.kind == "snmp", MonitoringJob.enabled.is_(True)).limit(200)):
            sample = latest(db, ident, "standard_v1", now)
            legacy += bool(sample and sample.raw_data["standard_v1"].get("security") == "snmpv2c_legacy_cleartext")
        active = [{"reference": r, "target": t} for r, t in maintenance_scope.windows(db, now)]
        from app.services.monitoring_policy import ReliabilityPolicy
        return {
            "scheduler_enabled": settings.rf_scheduler_enabled, "offline_mode": settings.offline_mode,
            "administrator_approved": settings.integrations_admin_approved,
            "standard_snmp_enabled": settings.snmp_standard_enabled, "icmp_enabled": settings.reachability_icmp_enabled,
            "router_lanes": settings.rf_scheduler_router_lanes,
            "legacy_snmpv2c": {"enabled": settings.snmp_legacy_v2c_enabled, "approved": settings.snmp_legacy_v2c_approved, "observed_devices": legacy,
                               "warning": "SNMPv2c sends its community string and all data unencrypted. It is off by default, needs a separate expiring authorization for each device and never replaces SNMPv3 automatically."},
            "collectors": kinds, "alert_policy": ReliabilityPolicy(**settings.rf_reliability_policy).model_dump(), "active_maintenance": active[:200],
            "read_only": True, "configured_through": "Private administrator-managed files on the NOC host; this page cannot change equipment or enable collection."}

    return run(db, load)
