"""Enrolled SNMP and ICMP through the real scheduler, storage, alerts and API.

Only the network exchange is replaced. Enrollment files, sealed credentials,
leases, receipts, history, alert rules, tower health, topology correlation,
maintenance and HTTP permissions are the production code on real PostgreSQL.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.customer_support.diagnostics import collect as diagnostics
from app.down_detector.models import OutageState
from app.down_detector.worker import consume as detect
from app.integrations import icmp_reachability as icmp
from app.integrations import standard_snmp as snmp
from app.integrations.read_only import IntegrationFailure
from app.main import app
from app.models.entities import (AuditLog, Device, MaintenanceWindow, MonitoringAlert, MonitoringAttempt, MonitoringJob,
                                 MonitoringReceipt, NetworkLink, RFAlertReview, TelemetrySample, User)
from app.notifications import slack_sources
from app.notifications.models import NotificationMaintenance
from app.notifications.secrets import seal
from app.services import maintenance_scope
from app.services import monitoring_scheduler as scheduler
from app.services.monitoring_health import health
from app.tower_health.models import TowerFinding
from app.tower_health.worker import consume as assess
from test_notifications import network
from test_powercode_customers import imported, inventory
from test_rf_postgres_integration import postgres_db
from test_standard_monitoring import answers, digest, if_oids, sensor, ups_values

ADDRESS = "192.0.2.70"


@pytest.fixture
def bench(network, monkeypatch, tmp_path):
    """One router at site A enrolled for standard SNMP and ICMP."""
    x = network
    key = tmp_path / "vault"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    x.router = Device(name="Synthetic standard router", source="synthetic", external_id="standard-1", role="router", ip_address=ADDRESS,
                      wisp_site_id=x.a.id, enabled=True, authorized=True)
    x.db.add(x.router)
    x.db.flush()

    def private(name, value):
        path = tmp_path / name
        path.write_text(json.dumps(value))
        path.chmod(0o600)
        return str(path)

    x.private = private
    base = {"enabled": True, "admin_approved": True, "device_id": x.router.id, "address": ADDRESS, "allowed_addresses": [ADDRESS]}
    x.snmp = base | {
        "credentials_file": private("sealed.json", {"sealed": seal(str(key), json.dumps(
            {"username": "synthetic-reader", "auth_key": "A" * 24, "priv_key": "B" * 24}))}),
        "profile": "synthetic.standard", "model": "Synthetic", "firmware": "1.0", "interfaces": [{"index": 3, "name": "ether3"}],
        "ups": {"input_present_volts": 100, "input_absent_volts": 20},
        "sensors": [{"index": 5, "role": "cabinet_temperature", "label": "Cabinet"}, {"index": 6, "role": "door_open", "label": "Door", "true_means_role": True}],
        "bgp_peers": ["192.0.2.90"]}
    x.icmp = base
    x.manifest = lambda: private("manifest.json", [
        {"kind": "snmp", "device_id": x.router.id, "interval_seconds": 60, "config_file": private("snmp.json", x.snmp)},
        {"kind": "reachability", "device_id": x.router.id, "interval_seconds": 60, "config_file": private("icmp.json", x.icmp)}])
    for name, value in {"offline_mode": False, "integrations_admin_approved": True, "rf_scheduler_enabled": True, "mikrotik_enabled": False,
                        "snmp_standard_enabled": True, "reachability_icmp_enabled": True, "notifications_vault_key_file": str(key),
                        "rf_scheduler_manifest_file": x.manifest(), "rf_scheduler_spool_dir": str(tmp_path / "spool"),
                        "down_detector_events_enabled": True, "tower_health_enabled": True}.items():
        if name in type(settings).model_fields:
            monkeypatch.setattr(settings, name, value)
    x.values, x.loss, x.fail, x.clock = {}, (), None, None
    x.start = datetime.now(timezone.utc) - timedelta(minutes=9)

    class Exchange:
        def __init__(self, **_):
            pass

        async def get(self, address, credentials, oids, timeout):
            assert address == ADDRESS and type(credentials).__name__ == "SNMPCredentials"
            if x.fail:
                raise IntegrationFailure(x.fail)
            ticks = 100000 + int((x.clock - x.start).total_seconds() * 100)
            supplied = if_oids() | ups_values() | sensor(5, 8, 9, 0, 25) | sensor(6, 12, 9, 0, 2) | {
                f"{snmp.BGP}2.192.0.2.90": 6} | x.values | {snmp.SYS_UPTIME: ticks}
            return {o: supplied.get(o, "unsupported") for o in oids}

    monkeypatch.setattr(snmp, "StandardGET", Exchange)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return x.clock if x.clock else datetime.now(tz)

    monkeypatch.setattr(snmp, "datetime", Clock)
    from app.services import monitoring_collectors
    monkeypatch.setattr(monitoring_collectors, "datetime", Clock)
    monkeypatch.setattr(icmp, "collect", lambda cfg: icmp.snapshot(cfg.count, [12.0] * (cfg.count - len(x.loss))) if cfg.validate_connection() else None)
    scheduler.configured(x.db)

    def poll(minute, kind=None):
        x.clock = x.start + timedelta(minutes=minute)
        out = {}
        for job in x.db.scalars(select(MonitoringJob).where(MonitoringJob.enabled.is_(True))):
            if kind in (None, job.kind):
                job.next_due_at = x.clock
        x.db.flush()
        # A device is read by one collector at a time: drain the two in turn.
        for _ in range(3):
            pairs = [p for p in scheduler.claim(x.db, "standard", now=x.clock, router_slots=1) if kind is None or p[0].startswith(kind)]
            for pair in pairs:
                out[pair[0].split(":")[0]] = scheduler.execute(x.db, *pair, now=x.clock, spool_dir=settings.rf_scheduler_spool_dir)["result"]
        x.db.flush()
        x.clock = None
        return out

    x.poll = poll

    def observe(minutes):
        """Poll, then let both evidence consumers run, as the workers do."""
        for minute in minutes:
            x.poll(minute)
            x.now = x.start + timedelta(minutes=minute, seconds=1)
            detect(x.db, now=x.now)
            assess(x.db, now=x.now)

    x.observe = observe
    x.alerts = lambda: {(a.series, a.rule): a for a in x.db.scalars(select(MonitoringAlert).where(MonitoringAlert.device_id == x.router.id))}
    return x


def samples(x, key):
    return [r.raw_data[key] for r in x.db.scalars(select(TelemetrySample).where(
        TelemetrySample.device_id == x.router.id, TelemetrySample.raw_data[key].is_not(None)).order_by(TelemetrySample.sampled_at))]


def test_enrolled_polls_store_rates_history_and_exactly_one_receipt(bench):
    x = bench
    assert x.poll(0) == {"snmp": "success", "reachability": "success"}
    x.values = if_oids(rx_octets_64=5000 + 750_000_000, tx_octets_64=6000 + 75_000_000)
    x.poll(1)
    first, second = samples(x, "standard_v1")
    assert first["interfaces"][0]["rate_state"] == "baseline"
    assert second["interfaces"][0]["rates"]["rx_mbps"] == pytest.approx(100) and second["interfaces"][0]["rates"]["utilization_percent"] == pytest.approx(1)
    assert second["ups"]["charge_percent"] == 97 and samples(x, "reachability_v1")[0]["loss_percent"] == 0
    assert x.db.scalar(select(func.count()).select_from(MonitoringReceipt)) == 4
    stored = json.dumps([first, second])
    assert ADDRESS not in stored and "synthetic-reader" not in stored and "A" * 24 not in stored


def test_collectors_are_off_unless_the_host_enables_them(bench, monkeypatch):
    x = bench
    monkeypatch.setattr(settings, "snmp_standard_enabled", False)
    monkeypatch.setattr(settings, "reachability_icmp_enabled", False)
    assert x.poll(0) == {"snmp": "disabled", "reachability": "disabled"} and not samples(x, "standard_v1")


@pytest.mark.parametrize("change", [{"device_id": 999999}, {"address": "192.0.2.71", "allowed_addresses": ["192.0.2.71"]}, {"min_interval_seconds": 3600}])
def test_enrollment_must_match_the_inventory_device_and_interval(bench, monkeypatch, change):
    x = bench
    x.snmp = x.snmp | change
    monkeypatch.setattr(settings, "rf_scheduler_manifest_file", x.manifest())
    assert x.poll(0, "snmp")["snmp"] == "endpoint_denied"


def test_interface_routing_and_reachability_alerts_need_repetition_and_recover(bench):
    x = bench
    x.poll(0)
    x.values = if_oids(oper=2, last_change=500) | {f"{snmp.BGP}2.192.0.2.90": 3}
    x.loss = range(5)
    x.poll(1)
    assert not [a for a in x.alerts().values() if a.state == "active"]
    for minute in (2, 3, 4):
        x.poll(minute)
    active = {k for k, a in x.alerts().items() if a.state == "active"}
    assert {("if:3", "interface_down"), ("bgp:192.0.2.90", "bgp_session_down"), ("reach", "device_unreachable")} <= active
    # Total loss is reported once, as unreachable, not again as poor quality.
    assert ("reach", "high_packet_loss") not in active
    x.values, x.loss = if_oids(last_change=900), ()
    for minute in (5, 6, 7, 8):
        x.poll(minute)
    assert {k for k, a in x.alerts().items() if a.state == "active"} & active == set()
    assert len(samples(x, "standard_v1")) == 9  # Recovery removes no evidence.


def test_authentication_failure_is_a_collector_alert_not_an_outage(bench):
    x = bench
    x.poll(0)
    x.fail = "authentication_failed"
    for minute in range(1, 6):
        assert x.poll(minute) == {"snmp": "authentication_failed", "reachability": "success"}
    job = x.db.get(MonitoringJob, f"snmp:{x.router.id}")
    assert job.last_error == "authentication_failed"
    active = {k for k, a in x.alerts().items() if a.state == "active"}
    assert not {r for _, r in active} & {"device_unreachable", "interface_down"}
    detect(x.db, now=x.start + timedelta(minutes=5, seconds=1))
    assert x.db.get(OutageState, f"device:{x.router.id}").state != "down"


def test_lost_echo_alone_is_not_an_outage_but_two_independent_failures_are(bench):
    x = bench
    x.loss = range(5)
    x.observe(range(4))
    state = x.db.get(OutageState, f"device:{x.router.id}")
    assert state.state != "down"  # SNMP still answers: only ICMP is filtered.
    x.fail = "timeout"
    x.observe(range(4, 9))
    x.db.refresh(state)
    assert state.state == "down"


def test_ups_and_environment_reach_tower_health_with_recovery(bench):
    x = bench
    x.values = ups_values(output_source=5, battery_status=3, charge_percent=12, runtime_minutes=4) | {snmp.UPS_INPUT_VOLTAGE + "1": 0} | sensor(5, 8, 9, 0, 71) | sensor(6, 12, 9, 0, 1)
    x.observe(range(4))
    rules = set(x.db.scalars(select(TowerFinding.rule).where(TowerFinding.device_id == x.router.id, TowerFinding.state == "active")))
    assert {"ups_on_battery", "battery_charge_low", "ups_runtime_low", "cabinet_temperature_high", "door_open", "commercial_power_lost"} <= rules
    x.values = {}
    x.observe(range(4, 9))
    left = set(x.db.scalars(select(TowerFinding.rule).where(TowerFinding.device_id == x.router.id, TowerFinding.state == "active")))
    assert not left & rules


def dark(x, minutes=range(4)):
    x.loss = range(5)
    for minute in minutes:
        x.poll(minute, "reachability")


def test_parent_failure_groups_children_and_keeps_their_evidence(bench):
    x = bench
    dark(x)
    now = x.start + timedelta(minutes=3, seconds=1)
    child = Device(name="Synthetic child", source="synthetic", external_id="child-1", parent_device_id=x.router.id, enabled=True)
    x.db.add(child)
    x.db.flush()
    x.db.add(MonitoringAlert(device_id=child.id, series="reach", rule="device_unreachable", category="reachability", severity="critical", state="active",
                             first_seen_at=now, updated_at=now, evidence={"observed_at": now.isoformat()}))
    x.db.flush()
    found = {a["device_id"]: a for a in health(x.db, now=now)["alerts"]}
    assert found[child.id]["correlation"] == "probable_upstream" and found[child.id]["probable_parent_alert_id"] == found[x.router.id]["id"]
    assert found[x.router.id]["correlation"] == "independent_evidence" and found[child.id]["state"] == "active"


@pytest.mark.parametrize("kind", ["device", "site", "interface", "other_interface", "parent", "expired", "cancelled"])
def test_maintenance_scope_annotates_alerts_without_hiding_history(bench, kind):
    x = bench
    x.poll(0)
    x.values = if_oids(oper=2, last_change=500)
    for minute in range(1, 5):
        x.poll(minute)
    now = datetime.now(timezone.utc)
    parent = Device(name="Synthetic parent", source="synthetic", external_id="parent-1", enabled=True)
    x.db.add(parent)
    x.db.flush()
    x.router.parent_device_id = parent.id
    window = {"title": "Synthetic", "starts_at": now - timedelta(hours=1), "ends_at": now + timedelta(hours=1), "status": "scheduled"}
    if kind in {"site", "expired", "cancelled"}:
        x.db.add(MaintenanceWindow(**window | {"site_id": x.a.id} | ({"ends_at": now - timedelta(minutes=1)} if kind == "expired" else {})
                                   | ({"status": "cancelled"} if kind == "cancelled" else {})))
    else:
        target = {"device": {"device_id": x.router.id}, "parent": {"device_id": parent.id}, "interface": {"device_id": x.router.id, "interface_index": 3},
                  "other_interface": {"device_id": x.router.id, "interface_index": 4}}[kind]
        x.db.add(NotificationMaintenance(target=target, created_by=x.admin.id, **window))
    x.db.flush()
    alert = next(a for a in health(x.db, now=now)["alerts"] if a["rule"] == "interface_down")
    reason = (alert["maintenance"] or {}).get("reason")
    assert reason == {"device": "direct_maintenance", "site": "direct_maintenance", "interface": "interface_maintenance",
                      "parent": "parent_infrastructure_maintenance"}.get(kind)
    assert alert["state"] == "active" and len(samples(x, "standard_v1")) == 5
    row = x.alerts()[("if:3", "interface_down")]
    if reason:
        with pytest.raises(ValueError):
            slack_sources.snapshot(x.db, "monitoring", str(row.id))
    else:
        assert slack_sources.snapshot(x.db, "monitoring", str(row.id))["event"] == "interface_problem"


def test_maintained_parent_path_does_not_excuse_heat_or_power(bench):
    x = bench
    now = datetime.now(timezone.utc)
    parent = Device(name="Synthetic parent", source="synthetic", external_id="parent-2", enabled=True)
    x.db.add(parent)
    x.db.flush()
    x.router.parent_device_id = parent.id
    x.db.add(NotificationMaintenance(target={"device_id": parent.id}, title="Synthetic", starts_at=now - timedelta(hours=1), ends_at=now + timedelta(hours=1),
                                     status="scheduled", created_by=x.admin.id))
    x.db.flush()
    scope = maintenance_scope.current(x.db, now=now)
    assert scope.device(x.router.id, x.a.id, category="reachability") and not scope.device(x.router.id, x.a.id, rule="cabinet_temperature_high")


@pytest.fixture
def web(bench):
    x = bench
    x.db.commit()
    app.dependency_overrides[get_db] = lambda: x.db
    with TestClient(app) as client:
        yield x, client, {"Authorization": "Bearer " + create_access_token(x.admin.username, user_id=x.admin.id)}
    app.dependency_overrides.clear()


def test_monitoring_api_reports_units_freshness_and_missing_values(web):
    x, client, h = web
    x.start = datetime.now(timezone.utc) - timedelta(minutes=2, seconds=5)
    for minute in range(3):
        x.values = if_oids(rx_octets_64=5000 + minute * 750_000_000)
        x.poll(minute)
    base = "/api/monitoring/standard"
    listed = client.get(base + "/devices", params={"monitored": True}, headers=h).json()
    row, = listed["items"]
    assert row["reachability"] == "responding" and row["loss_percent"] == 0 and row["interfaces_up"] == row["interfaces_total"] == 1
    assert {j["kind"] for j in row["collectors"]} == {"snmp", "reachability"}
    everything = client.get(base + "/devices", headers=h).json()
    bare = next(i for i in everything["items"] if i["id"] == x.ap.id)
    assert bare["reachability"] is None and bare["reachability_freshness"] == "not_configured" and bare["cpu_percent"] is None
    detail = client.get(f"{base}/devices/{x.router.id}", headers=h).json()
    assert detail["interfaces"][0]["rates"]["rx_mbps"] == pytest.approx(100) and detail["ups"]["runtime_minutes"] == 42
    assert detail["environment"]["cabinet_temperature_c"] == 25 and detail["environment"]["door_open"] is False
    assert detail["routing"][0]["state"] == "established" and detail["sources"]["snmp"]["system"]["security"] == "snmpv3_authpriv"
    points = client.get(f"{base}/devices/{x.router.id}/history", params={"series": "interface", "interface": "3"}, headers=h).json()["points"]
    assert [p["rx_mbps"] is None for p in points] == [True, False, False]
    for series in ("reachability", "system", "environment", "power"):
        out = client.get(f"{base}/devices/{x.router.id}/history", params={"series": series}, headers=h).json()
        assert out["samples"] == 3 and set(out["points"][0]) == {"at", *out["fields"]}
    assert client.get(base + "/routing", headers=h).json()["items"][0]["peer"] == "192.0.2.90"
    topology = client.get(base + "/topology", headers=h).json()
    assert {s["id"] for s in topology["physical"]["sites"]} >= {x.a.id} and "servers" in topology["logical"]
    configuration = client.get(base + "/configuration", headers=h).json()
    assert configuration["legacy_snmpv2c"]["enabled"] is False and configuration["collectors"]["snmp"]["enabled"] == 1
    for path in ("/devices", f"/devices/{x.router.id}", "/routing", "/topology", "/configuration"):
        body = client.get(base + path, headers=h).text
        assert ADDRESS not in body and "synthetic-reader" not in body and "sealed.json" not in body
    assert client.get(f"{base}/devices/999999", headers=h).status_code == 404
    assert client.get(f"{base}/devices/{x.router.id}/history", params={"series": "interface"}, headers=h).status_code in {400, 409, 422}


def test_monitoring_api_marks_old_readings_stale(web):
    x, client, h = web
    x.start -= timedelta(hours=2)
    x.poll(0)
    row = client.get("/api/monitoring/standard/devices", params={"monitored": True}, headers=h).json()["items"][0]
    assert row["reachability_freshness"] == row["management_freshness"] == "stale" and row["reachability"] is None and row["cpu_percent"] is None


@pytest.mark.parametrize("role", ["viewer", "technician", None])
def test_monitoring_api_requires_an_operator(web, role):
    x, client, _ = web
    headers = {}
    if role:
        user = User(username=f"std-{role}", email=f"std-{role}@example.invalid", password_hash=hash_password("synthetic-only-role"), role=role, is_active=True)
        x.db.add(user)
        x.db.commit()
        headers = {"Authorization": "Bearer " + create_access_token(user.username, user_id=user.id)}
    for path in ("/devices", f"/devices/{x.router.id}", f"/devices/{x.router.id}/history", "/routing", "/topology", "/configuration"):
        assert client.get("/api/monitoring/standard" + path, headers=headers).status_code == (403 if role else 401)


def test_acknowledgement_is_per_episode_audited_and_changes_no_state(web):
    x, client, h = web
    dark(x)
    row = x.alerts()[("reach", "device_unreachable")]
    url = f"/api/monitoring/reliability/alerts/{row.id}/acknowledge"
    first = client.post(url, headers=h)
    assert first.status_code == 200 and first.json()["acknowledged_by"] == x.admin.id and first.json()["state"] == "active"
    assert client.post(url, headers=h).json()["acknowledged_at"] == first.json()["acknowledged_at"]
    assert x.db.scalar(select(func.count()).select_from(RFAlertReview)) == 1
    assert x.db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "monitoring.alert_acknowledged")) == 1
    shown = client.get("/api/monitoring/reliability", headers=h).json()["alerts"]
    assert next(a for a in shown if a["id"] == row.id)["acknowledged_by"] == x.admin.id
    x.loss = ()
    for minute in range(4, 9):
        x.poll(minute, "reachability")
    assert client.post(url, headers=h).status_code in {400, 409, 422}


def category(result, name):
    return next(c for c in result["private"]["evidence_categories"]["categories"] if c["category"] == name)


def staff_view(x):
    # The recorded sync time of the shared fixture is fixed; make it current.
    x.account.last_synced_at = x.service.last_synced_at = datetime.now(timezone.utc)
    safe, private = diagnostics(x.db, x.account.id, x.service.id)
    return {"safe": safe, "private": private}


def test_support_evidence_separates_categories_without_claiming_a_cause(bench):
    x = bench
    now = datetime.now(timezone.utc)
    view = staff_view(x)
    evidence = view["private"]["evidence_categories"]
    assert evidence["cause_confirmed"] is False and evidence["requires_human_review"] is True
    assert category(view, "wireless_signal_degradation")["status"] == "insufficient_evidence"
    assert category(view, "missing_or_insufficient_evidence")["status"] == "supported"
    x.db.add(MonitoringAlert(device_id=x.service.device_id, series="radio", rule="low_signal", category="rf", severity="warning", state="active",
                             first_seen_at=now, updated_at=now, evidence={}))
    x.values = ups_values(output_source=5) | {snmp.UPS_INPUT_VOLTAGE + "1": 0}
    x.observe(range(5, 9))
    view = staff_view(x)
    assert category(view, "wireless_signal_degradation")["status"] == "supported"
    assert {e.get("rule") for e in category(view, "site_power_failure")["evidence"]} >= {"commercial_power_lost"}
    assert category(view, "account_or_service_status")["status"] == "not_supported"
    assert "evidence_categories" not in json.dumps(view["safe"], default=str)


def test_host_device_limit_keeps_polled_devices_and_shows_the_refused_ones(bench, monkeypatch):
    """500 is the class approved for the production host; one more is refused, visibly."""
    x = bench
    assert type(settings).model_fields["rf_scheduler_max_devices"].default == 500
    monkeypatch.setattr(settings, "rf_scheduler_max_devices", 2)
    others = [Device(name=f"Limit {n}", source="synthetic", external_id=f"limit-{n}", role="switch", enabled=True, authorized=True,
                     wisp_site_id=x.a.id) for n in range(2)]
    x.db.add_all(others)
    x.db.flush()

    def manifest(*devices, interval=60):
        return x.private("manifest.json", [{"kind": "reachability", "device_id": d.id, "interval_seconds": interval,
                                            "config_file": x.private("icmp.json", x.icmp)} for d in devices])

    def state():
        x.db.flush()
        return {j.device_id: (j.enabled, j.last_error) for j in x.db.scalars(select(MonitoringJob).where(MonitoringJob.kind == "reachability"))}

    # The router is listed last but is already polled, so a newcomer is the one refused.
    monkeypatch.setattr(settings, "rf_scheduler_manifest_file", manifest(*others, x.router))
    for _ in range(2):  # A repeated tick changes nothing and writes no second audit row.
        scheduler.configured(x.db)
        assert state() == {x.router.id: (True, None), others[0].id: (True, None), others[1].id: (False, "limit_exceeded")}
    assert x.db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "monitoring.device_limit_refused")) == 1
    view = health(x.db)
    assert (view["device_limit"], view["devices_polled"], view["devices_refused_by_limit"]) == (2, 2, 1)
    later = datetime.now(timezone.utc) + timedelta(hours=1)
    assert f"reachability:{others[1].id}" not in [key for key, _ in scheduler.claim(x.db, "limit", now=later)]
    # Removing one device makes room; the refused one starts without other action.
    monkeypatch.setattr(settings, "rf_scheduler_manifest_file", manifest(others[1], x.router))
    scheduler.configured(x.db)
    assert state()[others[1].id] == (True, None) and health(x.db)["devices_refused_by_limit"] == 0
    # Twice the measured poll rate uses twice the capacity.
    monkeypatch.setattr(settings, "rf_scheduler_manifest_file", manifest(others[1], x.router, interval=15))
    scheduler.configured(x.db)
    assert sorted(enabled for enabled, _ in state().values()) == [False, False, True]
