"""RouterOS routing evidence and power-to-equipment outage correlation."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.down_detector.engine import reconcile
from app.down_detector.models import OutageEpisode
from app.integrations.mikrotik_advanced import power_evidence, routing_rows
from app.services.monitoring_collectors import Envelope, stage
from app.services.monitoring_alerts import process, vectors
from app.services.monitoring_policy import ReliabilityPolicy
from test_down_detector import NOW, fail, obs
from test_notifications import network
from test_powercode_customers import imported, inventory
from test_rf_postgres_integration import postgres_db


def session(peer="192.0.2.90", **values):
    return {"name": "synthetic", "remote.address": peer, "remote.as": "64512"} | values


def test_routeros_7_sessions_follow_documented_flags():
    rows, protocols = routing_rows({"resources": {
        "bgp_sessions": [session(established="true", uptime="1d2h", **{"prefix-count": "12"}), session("192.0.2.91")],
        "ospf_sessions": [{"router-id": "192.0.2.1", "state": "Full", "state-changes": "6", "adjacency": "1h"},
                          {"router-id": "192.0.2.2", "state": "2-Way"}, {"router-id": "192.0.2.3", "state": "Init"},
                          {"router-id": "192.0.2.4", "state": "invented"}]}})
    assert protocols == {"bgp", "ospf"}
    found = {(r["protocol"], r["peer"]): r for r in rows}
    assert found[("bgp", "192.0.2.90")]["status"] == "up" and found[("bgp", "192.0.2.90")]["established_seconds"] == 93600
    # A session that dropped stays listed without its established flag.
    assert found[("bgp", "192.0.2.91")]["status"] == "down" and found[("bgp", "192.0.2.91")]["established_seconds"] is None
    assert [found[("ospf", f"192.0.2.{i}")]["status"] for i in range(1, 5)] == ["up", "up", "down", None]
    assert routing_rows({"resources": {}}) == ([], set())  # Not read is not "no neighbors".


def test_power_supply_states_use_documented_words():
    def evidence(*rows):
        return power_evidence([dict(zip(("name", "value", "type"), r)) for r in rows])
    assert evidence(("psu1-state", "ok", ""), ("psu2-state", "fail", ""))["supply_ok"] is False
    assert evidence(("psu1-state", "ok", ""), ("psu2-state", "idle", ""))["supply_ok"] is True
    assert evidence(("psu1-state", "not-present", ""))["supply_ok"] is None
    assert evidence(("voltage", "24.1", "V"))["dc_voltage"] == 24.1
    assert evidence(("voltage", "24.1", ""))["dc_voltage"] is None  # No declared unit.



def test_bgp_session_loss_alerts_after_repetition_and_recovers(network):
    x = network
    import app.integrations.mikrotik_advanced as module

    def poll(minute, **values):
        at = NOW + timedelta(minutes=minute)
        body = {"routeros_version": "7.20.2", "uptime_seconds": 100000 + minute * 60, "interfaces": []}
        body["advanced"] = module.AdvancedSnapshot(routeros_major=7, resources={"bgp_sessions": [session(**values)]}).model_dump(mode="json")
        sample = stage(x.db, x.ap, Envelope(device_id=x.ap.id, format="mikrotik", sampled_at=at, payload=body))
        x.db.flush()
        alerts = process(x.db, x.ap.id, now=at + timedelta(seconds=1), policy=ReliabilityPolicy())
        rows = alerts.values() if isinstance(alerts, dict) else alerts or []
        return sample, {a.rule: a.state for a in rows if a.series.startswith("bgp:")}

    poll(0, established="true")
    states = [poll(m)[1].get("bgp_session_down") for m in (1, 2, 3, 4)]
    assert states[0] != "active" and states[-1] == "active"
    sample, _ = poll(5, established="true")
    row, = sample.raw_data["mikrotik_v1"]["routing"]
    assert [c["to"] for c in row["changes"]] == ["not-established", "established"]
    for minute in (6, 7, 8, 9):
        _, final = poll(minute, established="true")
    assert final["bgp_session_down"] == "cleared"
    assert any(p["series"] == "bgp:192.0.2.90" and p["ethernet_status"] == "up" for p in vectors(sample))


def outage(x, power):
    fail(x, "site", x.a.id, power)
    fail(x, "device", x.ap.id, {"telemetry": False, "icmp": False, "collector": True})
    reconcile(x.db, now=NOW)
    rows = {e.key: e for e in x.db.scalars(select(OutageEpisode))}
    return rows[f"site:{x.a.id}"], rows[f"device:{x.ap.id}"]


def test_exhausted_site_power_is_the_shared_cause_of_dark_equipment(network):
    site, device = outage(network, {"commercial_power": False, "battery": False, "collector": True})
    assert device.parent_id == site.id
    assert device.status == "active" and device.classification  # The child keeps its own evidence.


def test_equipment_failure_beside_a_healthy_ups_stays_independent(network):
    site, device = outage(network, {"commercial_power": False, "ups": True, "collector": True})
    assert device.parent_id is None
