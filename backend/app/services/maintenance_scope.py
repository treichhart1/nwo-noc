"""One interpretation of active maintenance for alerts and notifications.

Covers both canonical schedules (operations windows and notification
maintenance). Evidence, history and alert state are never changed; only the
notification decision and the annotation shown to staff are.
"""
from datetime import datetime, timezone
from sqlalchemy import or_, select
from app.customers.impact import reachable
from app.models.entities import Device, MaintenanceWindow, NetworkLink, Sector, Site
from app.notifications.models import NotificationMaintenance

ACTIVE = ("scheduled", "in_progress", "active")
# A maintained path explains lost connectivity, not heat, power or a full disk.
PATH_CATEGORIES = {"rf", "ethernet", "interface", "routing", "reachability", "monitoring"}
PATH_RULES = {"management_unreachable", "interface_down", "rf_degraded", "collector_failure", "low_rssi", "low_snr"}


def path_related(category, rule):
    return category in PATH_CATEGORIES if category else rule in PATH_RULES


class Scope:
    def __init__(self):
        self.devices, self.sites, self.links = {}, {}, {}
        self.interfaces, self.downstream_devices, self.downstream_sites = {}, {}, {}

    def device(self, device_id, site_id=None, *, series=None, category=None, rule=None):
        """The covering maintenance reference and reason, or None."""
        if device_id in self.devices:
            return self.devices[device_id]
        if site_id in self.sites:
            return self.sites[site_id]
        if series and series.startswith("if:") and (device_id, series) in self.interfaces:
            return self.interfaces[(device_id, series)]
        if path_related(category, rule):
            return self.downstream_devices.get(device_id) or self.downstream_sites.get(site_id)
        return None

    def incident(self, incident):
        if incident.link_id in self.links:
            return self.links[incident.link_id]
        return self.device(incident.device_id, incident.site_id, category="reachability")


def windows(db, now):
    """Yield (reference, target dict) for every maintenance active at `now`."""
    for w in db.scalars(
        select(MaintenanceWindow).where(
            MaintenanceWindow.status.in_(ACTIVE), MaintenanceWindow.starts_at <= now, MaintenanceWindow.ends_at > now,
            or_(MaintenanceWindow.site_id.is_not(None), MaintenanceWindow.link_id.is_not(None)),
        ).order_by(MaintenanceWindow.id).limit(1000)
    ):
        yield f"window:{w.id}", {"link_id": w.link_id} if w.link_id else {"site_id": w.site_id}
    for m in db.scalars(
        select(NotificationMaintenance).where(
            NotificationMaintenance.status == "scheduled", NotificationMaintenance.starts_at <= now,
            NotificationMaintenance.ends_at > now,
        ).order_by(NotificationMaintenance.id).limit(1000)
    ):
        for target in m.targets or [m.target]:
            yield f"maintenance:{m.id}", target


def current(db, *, now=None):
    now = now or datetime.now(timezone.utc)
    scope, active = Scope(), list(windows(db, now))
    if not active:
        return scope
    devices = {d.id: d for d in db.scalars(select(Device))}
    links = {l.id: l for l in db.scalars(select(NetworkLink))}
    sector_devices = dict(db.execute(select(Sector.id, Sector.device_id).where(Sector.device_id.is_not(None))).all())
    cores = set(db.scalars(select(Site.id).where(Site.site_type == "core-pop")))
    dark_sites, dark_links = {}, {}
    for reference, target in active:
        entry = {"reference": reference, "reason": "direct_maintenance"}
        device_id = target.get("device_id") or sector_devices.get(target.get("sector_id"))
        if target.get("interface_index"):
            scope.interfaces.setdefault((device_id, f"if:{target['interface_index']}"), entry | {"reason": "interface_maintenance"})
        elif target.get("link_id") in links:
            link = links[target["link_id"]]
            scope.links.setdefault(link.id, entry)
            dark_links.setdefault(link.id, entry)
            for end in (link.a_device_id, link.z_device_id):
                if end:
                    scope.downstream_devices.setdefault(end, entry | {"reason": "maintained_link_endpoint"})
        elif target.get("site_id"):
            scope.sites.setdefault(target["site_id"], entry)
            dark_sites.setdefault(target["site_id"], entry)
        elif device_id:
            scope.devices.setdefault(device_id, entry)
            for link in links.values():
                if device_id in (link.a_device_id, link.z_device_id):
                    dark_links.setdefault(link.id, entry)
    # Recorded parents: a maintained parent explains loss of its descendants.
    for ident, device in devices.items():
        seen, parent = {ident}, device.parent_device_id
        while parent and parent not in seen:
            above = devices.get(parent)
            found = scope.devices.get(parent) or (scope.sites.get(above.wisp_site_id) if above else None)
            if found:
                scope.downstream_devices.setdefault(ident, found | {"reason": "parent_infrastructure_maintenance"})
                break
            seen.add(parent)
            parent = above.parent_device_id if above else None
    if cores and (dark_sites or dark_links):
        rows = list(links.values())
        remaining = reachable(cores, rows, dark_sites, dark_links, True)
        entry = next(iter((dark_sites | dark_links).values()))
        single = len({e["reference"] for e in (dark_sites | dark_links).values()}) == 1
        for site in reachable(cores, rows) - remaining - set(dark_sites):
            scope.downstream_sites[site] = {
                "reference": entry["reference"] if single else "multiple", "reason": "only_recorded_path_under_maintenance"}
    return scope


def annotate(db, views, *, now=None):
    """Mark alert views; nothing is hidden and no state is changed."""
    scope = current(db, now=now)
    sites = dict(db.execute(select(Device.id, Device.wisp_site_id).where(Device.id.in_({v["device_id"] for v in views}))).all()) if views else {}
    for v in views:
        v["maintenance"] = scope.device(v["device_id"], sites.get(v["device_id"]), series=v["series"], category=v["category"], rule=v["rule"])
    return views
