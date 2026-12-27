"""Standard SNMP, ICMP and counter semantics. Synthetic values only, no network."""
import asyncio
import hashlib
import json
import socket
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings, settings
from app.integrations import icmp_reachability as icmp
from app.integrations import standard_snmp as snmp
from app.integrations.read_only import IntegrationFailure
from app.integrations.radio_snmp import SNMPCredentials
from app.notifications.secrets import seal
from app.services import standard_observation as obs

AT = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
MAX32, MAX64 = 2**32, 2**64


def config(**changes):
    return snmp.StandardConfig(**{
        "enabled": True, "admin_approved": True, "device_id": 7, "address": "192.0.2.7", "allowed_addresses": ["192.0.2.7"],
        "credentials_file": "/synthetic/sealed.json", "profile": "synthetic.standard", "model": "Synthetic", "firmware": "1.0",
        "interfaces": [{"index": 3, "name": "ether3"}], **changes})


def legacy(**changes):
    grant = {"device_id": 7, "address": "192.0.2.7", "reference": "SYN-V2C-1", "reason": "equipment_cannot_support_snmpv3",
             "acknowledged_cleartext": True, "expires_at": datetime.now(timezone.utc) + timedelta(days=30)}
    return config(version="v2c", legacy_v2c=grant | changes)


def digest(name):
    return hashlib.sha256(name.encode()).hexdigest()


def answers(cfg, **values):
    """One answer per request; anything not supplied is noSuchInstance."""
    supplied = {snmp.SYS_UPTIME: 100000} | values.get("oids", {})
    return [{oid: supplied.get(oid, "unsupported") for oid in request} for request in snmp.requests(cfg)]


def if_oids(index=3, name="ether3", **columns):
    base = {"type": 6, "admin": 1, "oper": 1, "speed": MAX32 - 1, "high_speed": 10000, "last_change": 10, "discontinuity": 0,
            "rx_octets_64": 5000, "tx_octets_64": 6000, "rx_packets_64": 50, "tx_packets_64": 60, "rx_errors": 0, "tx_errors": 0,
            "rx_discards": 0, "tx_discards": 0} | columns
    return {f"{snmp.IDENTITY['ifName']}.{index}": digest(name)} | {f"{snmp.INTERFACE[k]}.{index}": v for k, v in base.items() if v is not None}


# --- read-only boundary -------------------------------------------------------

def test_every_oid_is_built_from_the_enrolled_indexes_and_no_control_object_exists():
    cfg = config(processors=[1], memory={"index": 2}, ups={"input_lines": 3, "output_lines": 3},
                 sensors=[{"index": 9, "role": "humidity", "label": "Cabinet"}], bgp_peers=["192.0.2.90"],
                 ospf_neighbors=[{"address": "192.0.2.91"}])
    oids = [o for request in snmp.requests(cfg) for o in request]
    # upsTest (.7), upsControl (.8) and upsConfig (.9) are never addressed.
    assert not any(o.startswith(snmp.UPS + n) for o in oids for n in ("7.", "8.", "9."))
    assert not any(o.startswith("1.3.6.1.4.1") for o in oids)  # No vendor OID is assumed.
    assert all(len(r) <= 64 for r in snmp.requests(cfg))
    with pytest.raises(ValueError):
        config(oids=["1.3.6.1.2.1.1.1.0"])


@pytest.mark.parametrize("change", [
    {"interfaces": []}, {"interfaces": [{"index": 0, "name": "x"}]}, {"interfaces": [{"index": 1, "name": "a"}, {"index": 1, "name": "b"}]},
    {"interfaces": [{"index": i, "name": f"i{i}"} for i in range(1, 34)]}, {"min_interval_seconds": 10}, {"timeout_seconds": 30},
    {"bgp_peers": ["192.0.2.0/24"]}, {"bgp_peers": ["0.0.0.0"]}, {"version": "v1"}, {"version": "v2c"},
    {"sensors": [{"index": 1, "role": "door_open", "label": "Door"}]},
    {"sensors": [{"index": 1, "role": "humidity", "label": "A", "true_means_role": True}]},
    {"sensors": [{"index": 1, "role": "humidity", "label": "A"}, {"index": 2, "role": "humidity", "label": "B"}]},
    {"ups": {"input_present_volts": 100}}, {"ups": {"input_present_volts": 50, "input_absent_volts": 90}},
])
def test_unbounded_or_ambiguous_enrollment_is_refused(change):
    with pytest.raises(ValueError):
        config(**change)


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0", "224.0.0.1", "169.254.1.1", "255.255.255.255", "router.example.invalid", "192.0.2.8", "2001:db8::1"])
def test_destination_must_be_the_exact_approved_address(address):
    for cfg in (config(address=address), icmp.ReachabilityConfig(enabled=True, admin_approved=True, device_id=7, address=address, allowed_addresses=["192.0.2.7"])):
        with pytest.raises(IntegrationFailure, match="endpoint_denied"):
            cfg.validate_connection()


def test_enrollment_is_disabled_until_enabled_and_approved():
    for change in ({"enabled": False}, {"admin_approved": False}):
        with pytest.raises(IntegrationFailure, match="disabled"):
            config(**change).validate_connection()


# --- SNMPv2c ------------------------------------------------------------------

def test_v2c_is_off_by_default_and_needs_both_host_switches(monkeypatch):
    assert not Settings.model_fields["snmp_legacy_v2c_enabled"].default and not Settings.model_fields["snmp_legacy_v2c_approved"].default
    with pytest.raises(IntegrationFailure, match="disabled"):
        legacy().validate_connection()
    monkeypatch.setattr(settings, "snmp_legacy_v2c_enabled", True)
    with pytest.raises(IntegrationFailure, match="disabled"):
        legacy().validate_connection()
    monkeypatch.setattr(settings, "snmp_legacy_v2c_approved", True)
    assert legacy().validate_connection() == "192.0.2.7"


@pytest.mark.parametrize("change", [{"device_id": 8}, {"address": "192.0.2.9"}, {"expires_at": AT}, {"expires_at": datetime(2099, 1, 1)}])
def test_v2c_authorization_is_for_one_device_and_expires(monkeypatch, change):
    monkeypatch.setattr(settings, "snmp_legacy_v2c_enabled", True)
    monkeypatch.setattr(settings, "snmp_legacy_v2c_approved", True)
    with pytest.raises(IntegrationFailure, match="operation_denied"):
        legacy(**change).validate_connection()


@pytest.mark.parametrize("community", ["public", "private", "Community", "short", "has space here", "x" * 65])
def test_common_or_weak_communities_are_refused(community):
    with pytest.raises(ValueError):
        snmp.V2cCredentials(community=community)


def v3():
    return SNMPCredentials(username="synthetic-reader", auth_key="A" * 24, priv_key="B" * 24)


def test_a_failing_v3_device_is_never_retried_with_v2c(monkeypatch):
    seen = []

    class Transport:
        async def get(self, address, credentials, oids, timeout):
            seen.append(type(credentials).__name__)
            raise IntegrationFailure("authentication_failed")

    async def rest(_):
        return None

    with pytest.raises(IntegrationFailure, match="authentication_failed"):
        asyncio.run(snmp.StandardCollector(config(), transport=Transport(), sleep=rest).collect(v3()))
    assert seen == ["SNMPCredentials"]
    with pytest.raises(IntegrationFailure, match="configuration_invalid"):
        asyncio.run(snmp.StandardCollector(config(), transport=Transport()).collect(snmp.V2cCredentials(community="synthetic-only-reader")))
    assert seen == ["SNMPCredentials"]


def test_transport_uses_v2c_only_for_a_v2c_credential():
    from pysnmp.hlapi.v3arch.asyncio import CommunityData, UsmUserData
    transport = snmp.StandardGET()
    found = transport.security(snmp.V2cCredentials(community="synthetic-only-reader"))
    assert isinstance(found, CommunityData) and found.message_processing_model == 1
    assert isinstance(transport.security(v3()), UsmUserData)


def test_only_sealed_credentials_are_accepted_and_never_shown(tmp_path):
    key, path = tmp_path / "key", tmp_path / "device.json"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    plain = {"username": "synthetic-reader", "auth_key": "A" * 24, "priv_key": "B" * 24}
    cfg = config(credentials_file=str(path))
    for content, code in ((plain, "configuration_invalid"), ({"sealed": "not-sealed"}, "configuration_invalid"),
                          ({"sealed": seal(str(key), json.dumps({"community": "synthetic-only-reader"}))}, "configuration_invalid")):
        path.write_text(json.dumps(content))
        path.chmod(0o600)
        with pytest.raises(IntegrationFailure, match=code):
            snmp.credentials(cfg, str(key))
    path.write_text(json.dumps({"sealed": seal(str(key), json.dumps(plain))}))
    assert snmp.credentials(cfg, str(key)).username.get_secret_value() == "synthetic-reader"
    assert "sealed.json" not in repr(config()) and "credentials_file" not in config().model_dump()
    assert "A" * 24 not in repr(snmp.credentials(cfg, str(key)))


# --- normalization ------------------------------------------------------------

def test_interface_prefers_64_bit_counters_and_high_speed():
    cfg = config()
    row = snmp.normalize(cfg, answers(cfg, oids=if_oids())).interfaces[0]
    assert (row.state, row.admin, row.oper, row.counter_bits, row.rx_octets, row.speed_bps) == ("ok", "up", "up", 64, 5000, 10**10)


def test_interface_falls_back_to_32_bit_counters_and_ifspeed():
    cfg = config()
    row = snmp.normalize(cfg, answers(cfg, oids=if_oids(
        rx_octets_64=None, tx_octets_64=None, rx_octets_32=1, tx_octets_32=2, high_speed=None, speed=10**8))).interfaces[0]
    assert (row.counter_bits, row.rx_octets, row.tx_octets, row.speed_bps) == (32, 1, 2, 10**8)
    saturated = snmp.normalize(cfg, answers(cfg, oids=if_oids(high_speed=None))).interfaces[0]
    assert saturated.speed_bps is None  # 2^32-1 means "faster than this", not a speed.


def test_reindexed_interface_reports_no_values_of_another_port():
    cfg = config()
    row = snmp.normalize(cfg, answers(cfg, oids=if_oids(name="ether9"))).interfaces[0]
    assert row.state == "identity_changed" and row.rx_octets is None and row.oper is None
    assert snmp.normalize(cfg, answers(cfg)).interfaces[0].state == "absent"


@pytest.mark.parametrize("bad", [{}, {snmp.SYS_UPTIME: "unsupported"}, {snmp.SYS_UPTIME: -1}])
def test_answer_without_uptime_is_invalid(bad):
    with pytest.raises(IntegrationFailure, match="invalid_response"):
        snmp.normalize(config(), [bad])


def ups_values(**changes):
    v = {"battery_status": 2, "seconds_on_battery": 0, "runtime_minutes": 42, "charge_percent": 97, "battery_decivolts": 547,
         "battery_temperature": 24, "input_line_bads": 3, "output_source": 3, "alarms_present": 0} | changes
    return {snmp.UPS_SCALARS[k]: x for k, x in v.items() if x is not None} | {
        snmp.UPS_INPUT_VOLTAGE + "1": 121, snmp.UPS_OUTPUT["voltage"] + "1": 120, snmp.UPS_OUTPUT["watts"] + "1": 300, snmp.UPS_OUTPUT["load"] + "1": 35}


def test_ups_mib_units_and_states():
    cfg = config(interfaces=[], ups={"input_present_volts": 100, "input_absent_volts": 20})
    ups = snmp.normalize(cfg, answers(cfg, oids=ups_values())).ups
    assert (ups.battery_status, ups.output_source, ups.battery_voltage, ups.charge_percent, ups.runtime_minutes) == ("normal", "normal", 54.7, 97, 42)
    assert (ups.input_voltage, ups.output_voltage, ups.output_watts, ups.load_percent, ups.ac_present) == (121, 120, 300, 35, True)


@pytest.mark.parametrize("volts,present", [((121,), True), ((0,), False), ((60,), None), ((121, 0), None), ((0, 0), False)])
def test_utility_presence_needs_reviewed_thresholds_and_every_line(volts, present):
    cfg = config(interfaces=[], ups={"input_lines": len(volts), "input_present_volts": 100, "input_absent_volts": 20})
    values = ups_values() | {snmp.UPS_INPUT_VOLTAGE + str(i + 1): v for i, v in enumerate(volts)}
    assert snmp.normalize(cfg, answers(cfg, oids=values)).ups.ac_present is present
    undecided = config(interfaces=[], ups={"input_lines": len(volts)})
    assert snmp.normalize(undecided, answers(undecided, oids=values)).ups.ac_present is None


def sensor(index, kind, scale, precision, value, status=1):
    return {f"{snmp.SENSOR}{c}.{index}": v for c, v in enumerate((kind, scale, precision, value, status), 1)}


@pytest.mark.parametrize("role,polarity,row,state,value", [
    ("cabinet_temperature", None, (8, 9, 1, 235), "ok", 23.5),
    ("cabinet_temperature", None, (8, 8, 0, 23500), "ok", 23.5),
    ("cabinet_temperature", None, (8, 9, -2, 23), "ok", 23),
    ("cabinet_temperature", None, (8, 9, 0, 999), "invalid", None),
    ("cabinet_temperature", None, (9, 9, 0, 23), "unit_mismatch", None),
    ("dc_voltage", None, (4, 8, 0, 48200), "ok", 48.2),
    ("humidity", None, (9, 9, 0, 41), "ok", 41),
    ("humidity", None, (9, 9, 0, 41, 2), "unavailable", None),
    ("humidity", None, (9, 9, 0, 41, 3), "nonoperational", None),
    ("door_open", True, (12, 9, 0, 1), "ok", True),
    ("door_open", False, (12, 9, 0, 1), "ok", False),
    ("supply_ok", True, (12, 9, 0, 2), "ok", False),
    ("ac_present", True, (12, 9, 0, 0), "invalid", None),
])
def test_entity_sensor_units_scale_precision_and_reviewed_polarity(role, polarity, row, state, value):
    cfg = config(interfaces=[], sensors=[{"index": 5, "role": role, "label": "Synthetic", "true_means_role": polarity}])
    found = snmp.normalize(cfg, answers(cfg, oids=sensor(5, *row))).sensors[0]
    assert (found.state, found.value) == (state, value)


def test_bgp_and_ospf_neighbor_states():
    cfg = config(interfaces=[], bgp_peers=["192.0.2.90", "192.0.2.91", "192.0.2.92"], ospf_neighbors=[{"address": "192.0.2.93"}, {"address": "192.0.2.94"}])
    values = {f"{snmp.BGP}2.192.0.2.90": 6, f"{snmp.BGP}9.192.0.2.90": 64512, f"{snmp.BGP}15.192.0.2.90": 2, f"{snmp.BGP}16.192.0.2.90": 900,
              f"{snmp.BGP}2.192.0.2.91": 3, f"{snmp.OSPF}6.192.0.2.93.0": 4, f"{snmp.OSPF}6.192.0.2.94.0": 5}
    rows = snmp.normalize(cfg, answers(cfg, oids=values)).routing
    assert [(r.state, r.status) for r in rows] == [("established", "up"), ("active", "down"), ("absent", "down"), ("2-way", "up"), ("exstart", None)]
    assert rows[0].remote_as == 64512 and rows[0].established_seconds == 900 and rows[1].established_seconds is None


# --- counters -----------------------------------------------------------------

def reading(**changes):
    return {"index": 3, "label": "ether3", "identity": "a" * 16, "state": "ok", "uptime_ticks": 100000, "type": 6, "admin": "up", "oper": "up",
            "last_change_ticks": 10, "discontinuity_ticks": 0, "speed_bps": 10**9, "counter_bits": 64, "packet_bits": 64, "rx_octets": 0, "tx_octets": 0,
            "rx_packets": 0, "tx_packets": 0, "rx_errors": 0, "tx_errors": 0, "rx_discards": 0, "tx_discards": 0} | changes


def after(seconds=60, **changes):
    return reading(uptime_ticks=100000 + int(seconds * 100), **changes)


def test_throughput_packets_errors_and_utilization():
    rates, state = obs.interface_rates(reading(), after(rx_octets=750_000_000, tx_octets=75_000_000, rx_packets=600_000, tx_packets=60_000,
                                                      rx_errors=30, tx_discards=6), 60)
    assert state == "measured"
    assert (rates["rx_mbps"], rates["tx_mbps"], rates["rx_pps"], rates["utilization_percent"]) == (100, 10, 10000, 10)
    assert (rates["rx_errors_per_second"], rates["tx_discards_per_second"]) == (.5, .1)


@pytest.mark.parametrize("previous,current,elapsed,state", [
    (None, after(rx_octets=1), 60, "baseline"),
    (reading(rx_octets=10**12), reading(uptime_ticks=500, rx_octets=100), 60, "device_restarted"),
    # The device rebooted long ago enough that its new uptime is larger.
    (reading(uptime_ticks=100, rx_octets=10**12), reading(uptime_ticks=30000, rx_octets=100), 600, "device_restarted"),
    (reading(), after(3600), 3600, "observation_gap"),
    (reading(), after(discontinuity_ticks=5000, rx_octets=100), 60, "counter_discontinuity"),
    (reading(), after(identity="b" * 16, rx_octets=100), 60, "identity_changed"),
    (reading(rx_octets=500, tx_octets=0), after(rx_octets=100, tx_octets=10), 60, "counter_reset"),
    (reading(counter_bits=32), after(rx_octets=100), 60, "counter_width_changed"),
])
def test_unproven_continuity_never_produces_throughput(previous, current, elapsed, state):
    rates, found = obs.interface_rates(previous, current, elapsed)
    assert found == state and rates["rx_mbps"] is None and rates["utilization_percent"] is None


def test_32_bit_wrap_is_measured_only_when_the_speed_bounds_it():
    before = reading(counter_bits=32, speed_bps=10**8, rx_octets=MAX32 - 1000, tx_octets=0)
    now = after(counter_bits=32, speed_bps=10**8, rx_octets=74_999_000 - 0, tx_octets=0)
    rates, state = obs.interface_rates(before, now, 60)
    assert state == "measured" and rates["rx_mbps"] == pytest.approx(10)
    for speed, reason in ((None, "speed_unknown_for_32bit_counter"), (10**10, "polling_too_slow_for_32bit_counter")):
        rates, state = obs.interface_rates(before | {"speed_bps": speed}, now | {"speed_bps": speed}, 60)
        assert rates["rx_mbps"] is None and state == reason
    # A cleared counter looks like a wrap; the implied rate exceeds the line.
    rates, state = obs.interface_rates(before | {"rx_octets": 2_000_000_000}, now | {"rx_octets": 0}, 60)
    assert rates["rx_mbps"] is None and state == "counter_reset"


def test_sysuptime_wrap_is_continuous_and_error_decrease_is_unknown():
    before = reading(uptime_ticks=MAX32 - 3000, rx_errors=50)
    rates, state = obs.interface_rates(before, reading(uptime_ticks=3000, rx_octets=7_500_000, rx_errors=10), 60)
    assert state == "measured" and rates["rx_mbps"] == 1 and rates["rx_errors_per_second"] is None


def test_flap_between_two_polls_is_counted_but_not_across_a_reboot():
    assert len(obs.transitions(reading(), after(last_change_ticks=9000), AT, True)) == 2
    assert len(obs.transitions(reading(), after(oper="down", last_change_ticks=9000), AT, True)) == 1
    assert obs.transitions(reading(), after(last_change_ticks=9000), AT, False) == []
    assert obs.transitions(reading(admin="down", oper="down"), after(), AT, True) == []  # Administrator action.


def test_ups_transfers_and_vanished_ospf_neighbor_are_remembered():
    cfg = config(interfaces=[], ups={})
    first = obs.enrich_standard(snmp.normalize(cfg, answers(cfg, oids=ups_values())), None, None, AT)
    later = answers(cfg, oids=ups_values(output_source=5, input_line_bads=4) | {snmp.SYS_UPTIME: 106000})
    second = obs.enrich_standard(snmp.normalize(cfg, later), first, AT, AT + timedelta(seconds=60))
    assert [(t["from"], t["to"]) for t in second["ups"]["transfers"]] == [("normal", "battery")] and second["ups"]["input_line_bads_delta"] == 1
    row = {"protocol": "ospf", "peer": "192.0.2.1", "state": "full", "status": "up"}
    one = obs.routing_memory([row], [], AT)
    two = obs.routing_memory([], one, AT + timedelta(minutes=1))
    assert two[0]["state"] == "absent" and two[0]["status"] == "down" and len(two[0]["changes"]) == 1
    assert obs.routing_memory([], two, AT + timedelta(minutes=2))[0]["changes"] == two[0]["changes"]
    assert obs.routing_memory([], two, AT + timedelta(days=2)) == []
    bgp = obs.routing_memory([], obs.routing_memory([row | {"protocol": "bgp"}], [], AT), AT + timedelta(minutes=1))
    assert bgp[0]["status"] is None  # Removed by an administrator, not a session failure.


def test_history_summary_keeps_gaps():
    points = [(AT + timedelta(minutes=i), {"v": None if 100 <= i < 200 else 1.0}) for i in range(1000)]
    out = obs.summarize(points, 100)
    assert len(out) <= 100 and any(v["v"] is None for _, v in out) and {v["v"] for _, v in out} == {None, 1.0}


# --- ICMP ---------------------------------------------------------------------

class Socket:
    def __init__(self, lost=(), error=None, foreign=False):
        self.lost, self.error, self.foreign, self.sent, self.queue = set(lost), error, foreign, 0, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def settimeout(self, _):
        pass

    def sendto(self, packet, target):
        if self.error:
            raise self.error
        assert packet[0] == 8 and target == ("192.0.2.7", 0)  # Echo request only.
        self.sent += 1
        if self.foreign:
            self.queue += [(b"\0" * 8 + packet[8:], ("198.51.100.1", 0)), (b"\0" * 8 + b"other", ("192.0.2.7", 0))]
        elif self.sent not in self.lost:
            self.queue.append((b"\0" * 8 + packet[8:], ("192.0.2.7", 0)))

    def recvfrom(self, _):
        if not self.queue:
            raise socket.timeout()
        return self.queue.pop(0)


def reach(sock, **changes):
    cfg = icmp.ReachabilityConfig(**{"enabled": True, "admin_approved": True, "device_id": 7, "address": "192.0.2.7", "allowed_addresses": ["192.0.2.7"]} | changes)
    return icmp.collect(cfg, open_socket=lambda: sock, sleep=lambda _: None)


def test_icmp_measures_loss_and_latency_and_keeps_full_loss_a_reading():
    value = reach(Socket(lost={2, 4}))
    assert (value.sent, value.received, value.loss_percent) == (5, 3, 40) and value.latency_avg_ms is not None
    dark = reach(Socket(lost=range(1, 6)))
    assert dark.loss_percent == 100 and dark.latency_avg_ms is None
    assert reach(Socket(foreign=True)).received == 0  # Another host's or probe's reply is not ours.


def test_icmp_local_faults_are_collector_failures_not_an_unreachable_device():
    with pytest.raises(IntegrationFailure, match="unavailable"):
        reach(Socket(error=OSError("no route")))

    def denied():
        raise PermissionError()
    cfg = icmp.ReachabilityConfig(enabled=True, admin_approved=True, device_id=7, address="192.0.2.7", allowed_addresses=["192.0.2.7"])
    with pytest.raises(IntegrationFailure, match="unsupported"):
        icmp.collect(cfg, open_socket=denied)


def test_icmp_probe_is_bounded():
    for change in ({"count": 11}, {"spacing_seconds": 0}, {"timeout_seconds": 5}, {"min_interval_seconds": 5}):
        with pytest.raises(ValueError):
            reach(Socket(), **change)
