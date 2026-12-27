"""Synthetic network monitoring history, written through the production staging code."""
import math
from datetime import timedelta

STEP = 300


def seed(db, sites, at):
    from app.down_detector.models import OutageEpisode, OutageState
    from app.integrations import standard_snmp as snmp
    from app.integrations.icmp_reachability import snapshot
    from app.models.entities import Device, MaintenanceWindow, MonitoringJob, NetworkLink
    from app.services.monitoring_alerts import process
    from app.services.monitoring_collectors import Envelope, stage
    from app.services.monitoring_policy import ReliabilityPolicy
    from test_standard_monitoring import answers, if_oids, sensor, ups_values

    def device(label, site, **values):
        d = Device(source="synthetic", external_id="monitoring-" + label.lower().replace(" ", "-"), name="Synthetic " + label, wisp_site_id=site.id,
                   ip_address=f"203.0.113.{device.next}", enabled=True, authorized=True, **values)
        device.next += 1
        db.add(d)
        db.flush()
        return d

    device.next = 10
    router = device("tower router", sites[0], vendor="Synthetic vendor", model="Router R1", role="router", firmware_version="7.20.2")
    legacy = device("legacy switch", sites[1], vendor="Synthetic vendor", model="Switch S1", role="switch", parent_device_id=router.id)
    ups = device("tower UPS", sites[0], vendor="Synthetic vendor", model="UPS U1", role="ups")
    quiet = device("unanswering radio", sites[2], vendor="Synthetic vendor", model="Radio W1", role="radio")
    base = {"enabled": True, "admin_approved": True, "allowed_addresses": ["203.0.113.1"], "address": "203.0.113.1", "credentials_file": "/synthetic",
            "profile": "synthetic.fixture", "firmware": "1.0"}

    def job(d, kind, seconds, **state):
        db.add(MonitoringJob(key=f"{kind}:{d.id}", device_id=d.id, kind=kind, interval_seconds=STEP, next_due_at=at + timedelta(days=1),
                             **{"state": "ready", "last_success_at": at - timedelta(seconds=seconds), "successes": 20, "failures": 0} | state))

    def write(d, kind, when, payload):
        stage(db, d, Envelope(device_id=d.id, format=kind, sampled_at=when, payload=payload.model_dump(mode="json")))

    configs = {
        router.id: snmp.StandardConfig(**base, device_id=router.id, model="Router R1", processors=[1], memory={"index": 1},
            interfaces=[{"index": 1, "name": "uplink"}, {"index": 2, "name": "sector-1"}, {"index": 3, "name": "spare"}],
            bgp_peers=["203.0.113.90", "203.0.113.91"], ospf_neighbors=[{"address": "203.0.113.92"}]),
        ups.id: snmp.StandardConfig(**base, device_id=ups.id, model="UPS U1", ups={"input_present_volts": 100, "input_absent_volts": 20},
            sensors=[{"index": 1, "role": "cabinet_temperature", "label": "Cabinet top"}, {"index": 2, "role": "humidity", "label": "Cabinet humidity"},
                     {"index": 3, "role": "door_open", "label": "Cabinet door", "true_means_role": True}, {"index": 4, "role": "dc_voltage", "label": "DC bus"}]),
        legacy.id: snmp.StandardConfig(**base, device_id=legacy.id, model="Switch S1", version="v2c", interfaces=[{"index": 1, "name": "port-1"}],
            legacy_v2c={"device_id": legacy.id, "address": "203.0.113.1", "reference": "SYN-V2C", "reason": "equipment_cannot_support_snmpv3",
                        "acknowledged_cleartext": True, "expires_at": at + timedelta(days=30)}),
    }
    count = 24 * 3600 // STEP
    octets = {"rx": 10**12, "tx": 10**11}
    for n in range(count + 1):
        when = at - timedelta(seconds=(count - n) * STEP + 30)
        load = .5 - .4 * math.cos(2 * math.pi * n / count) + .05 * math.sin(n)
        reboot = n >= count // 3
        ticks = (n - count // 3) * STEP * 100 + 6000 if reboot else 50_000_000 + n * STEP * 100
        octets["rx"] += int(load * 600e6 / 8 * STEP)
        octets["tx"] += int(load * 90e6 / 8 * STEP)
        outage = count - 12 <= n < count - 6
        values = {
            router.id: if_oids(1, "uplink", rx_octets_64=octets["rx"], tx_octets_64=octets["tx"], high_speed=1000, rx_errors=n * 3, rx_discards=n)
                | if_oids(2, "sector-1", oper=2 if n > count - 6 else 1, high_speed=1000, last_change=9 if n > count - 6 else 1)
                | if_oids(3, "spare", admin=2, oper=2)
                | {snmp.CPU + "1": int(20 + 40 * load), snmp.STORAGE["units"] + "1": 1024, snmp.STORAGE["size"] + "1": 1000, snmp.STORAGE["used"] + "1": 410,
                   f"{snmp.BGP}2.203.0.113.90": 6, f"{snmp.BGP}9.203.0.113.90": 64512, f"{snmp.BGP}16.203.0.113.90": n * STEP,
                   f"{snmp.BGP}2.203.0.113.91": 3 if n > count - 6 else 6, f"{snmp.BGP}9.203.0.113.91": 64513, f"{snmp.OSPF}6.203.0.113.92.0": 8},
            ups.id: ups_values(output_source=5 if outage else 3, charge_percent=max(55, 98 - (n - count + 12) * 5) if n >= count - 12 else 98,
                               runtime_minutes=30 if outage else 55, input_line_bads=1 if n >= count - 12 else 0)
                | {snmp.UPS_INPUT_VOLTAGE + "1": 0 if outage else 121} | sensor(1, 8, 9, 1, int(240 + 80 * load)) | sensor(2, 9, 9, 0, 44)
                | sensor(3, 12, 9, 0, 2) | sensor(4, 4, 8, 0, 53800),
            legacy.id: if_oids(1, "port-1", rx_octets_64=octets["tx"], tx_octets_64=octets["rx"], high_speed=1000),
        }
        for d in (router, ups, legacy):
            write(d, "snmp", when, snmp.normalize(configs[d.id], answers(configs[d.id], oids=values[d.id] | {snmp.SYS_UPTIME: ticks if d is router else 9000 + n * STEP * 100})))
        lost = 1 if n % 40 == 7 else 0
        write(router, "reachability", when + timedelta(seconds=1), snapshot(5, [4 + 9 * load] * (5 - lost)))
        write(quiet, "reachability", when + timedelta(seconds=1), snapshot(5, [] if n > count - 6 else [21.0] * 5))
    for d in (router, ups, legacy):
        job(d, "snmp", 30)
    job(router, "reachability", 30)
    job(quiet, "reachability", 30)
    job(quiet, "radio", 7200, state="backoff", successes=0, failures=9, last_error="timeout")
    db.flush()
    # Replay the last polls so alerts need the same repetition as in production.
    for back in (900, 600, 300, 0):
        for d in (router, ups, legacy, quiet):
            process(db, d.id, now=at - timedelta(seconds=back), policy=ReliabilityPolicy())
    db.add(NetworkLink(name="Synthetic backhaul", link_type="wireless", a_site_id=sites[0].id, z_site_id=sites[1].id, a_device_id=router.id, z_device_id=legacy.id))
    db.add(MaintenanceWindow(title="Synthetic planned work", site_id=sites[2].id, starts_at=at - timedelta(hours=1), ends_at=at + timedelta(hours=2), status="scheduled"))
    states = [OutageState(key=f"device:{quiet.id}", kind="device", target_id=quiet.id, site_id=sites[2].id, first_seen=at, last_seen=at, state="down"),
              OutageState(key=f"site:{sites[2].id}", kind="site", target_id=sites[2].id, site_id=sites[2].id, first_seen=at, last_seen=at, state="down",
                          classification="confirmed_commercial_power_outage"),
              OutageState(key=f"site:{sites[1].id}", kind="site", target_id=sites[1].id, site_id=sites[1].id, first_seen=at, last_seen=at, state="up")]
    db.add_all(states)
    db.flush()
    root = OutageEpisode(key=states[1].key, started_at=at - timedelta(minutes=25), confirmed_at=at - timedelta(minutes=24), status="active",
                         classification="confirmed_commercial_power_outage", confidence="confirmed", evidence={"synthetic": True})
    db.add(root)
    db.flush()
    db.add(OutageEpisode(key=states[0].key, parent_id=root.id, started_at=at - timedelta(minutes=20), confirmed_at=at - timedelta(minutes=19), status="active",
                         classification="device_offline", confidence="probable", evidence={"synthetic": True}))
    return {"router": router.id, "ups": ups.id, "legacy": legacy.id, "quiet": quiet.id}
