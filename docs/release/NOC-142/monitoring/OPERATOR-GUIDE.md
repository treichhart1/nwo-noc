# Standard monitoring: operator guide

For administrators of the NOC host. Everything here is **off by default** and read-only. No step below is authorized on production equipment yet.

> On an installed NOC host, use the [signed host authorization](../../NOC-143/SIGNED-HOST-SCOPE.md) instead of steps 2 to 6 below. It seals the credentials and writes these files itself. The manual steps are for a separate approved test host.

## What each collector reads

| Kind | Reads | Never does |
|---|---|---|
| `snmp` | Enrolled interfaces, CPU, memory, UPS, sensors, BGP and OSPF neighbors | SET, walk, discovery, UPS tests or control |
| `reachability` | 3 to 10 ICMP echoes to one approved address | Sweeps, scans, host-name lookups |
| `mikrotik` with the `routing` group | RouterOS 7 BGP and OSPF sessions | Changes, reboots, free commands |

## Enroll one device

1. Create the read-only SNMPv3 user on the device: authPriv with SHA-256 and AES-128.
2. Seal the credentials. The tool reads JSON from standard input, so nothing reaches the shell history:

   ```bash
   python -m app.monitoring_enrollment seal --version v3 --output /etc/nwo-noc/integrations/device.credentials.json
   ```

   Input fields: `username`, `auth_key`, `priv_key`. An existing file is never replaced.
3. Write the device file, owned by the service user with mode `0600`:

   ```json
   {
     "enabled": true, "admin_approved": true, "device_id": 1,
     "address": "203.0.113.10", "allowed_addresses": ["203.0.113.10"],
     "credentials_file": "/etc/nwo-noc/integrations/device.credentials.json",
     "profile": "site.router", "model": "EXACT MODEL", "firmware": "EXACT VERSION",
     "min_interval_seconds": 300,
     "interfaces": [{"index": 1, "name": "ether1"}],
     "processors": [1], "memory": {"index": 65536}
   }
   ```

   A UPS adds `"ups": {"input_present_volts": 100, "input_absent_volts": 20}`. A sensor adds an entry with `index`, `role` and `label`; a contact also needs `true_means_role`.
4. Check the file. This opens no connection:

   ```bash
   python -m app.monitoring_enrollment check --kind snmp --config /etc/nwo-noc/integrations/device.json
   ```

5. Add `{"kind": "snmp", "device_id": 1, "interval_seconds": 300, "timeout_seconds": 40, "config_file": "..."}` to the private scheduler manifest.
6. Set `SNMP_STANDARD_ENABLED=true` (or `REACHABILITY_ICMP_ENABLED=true`). Offline mode, administrator approval and the scheduler switch still apply.

If an interface index later has another name, the reading shows `identity changed` and gives no traffic rate. Update the enrollment.

## SNMPv2c

SNMPv2c sends its community string and all readings in clear text. Prefer replacing the equipment. If that is impossible, all of these are required:

- `SNMP_LEGACY_V2C_ENABLED=true` and `SNMP_LEGACY_V2C_APPROVED=true`
- `"version": "v2c"` and a `legacy_v2c` block with `device_id`, `address`, `reference`, `"reason": "equipment_cannot_support_snmpv3"`, `"acknowledged_cleartext": true` and `expires_at`
- credentials sealed with `--version v2c` (field `community`)

A failed SNMPv3 login never falls back to v2c. The GUI marks each such device.

## Reading the screens

Open **RF Operations → network monitoring**.

- `stale`, `missing` and `not measured` are not healthy. They mean there is no current reading.
- A gap in a graph is a restart, a missed poll or a counter reset. It is never drawn as zero.
- `not responding` means no ICMP reply. A failed login or SNMP timeout is shown separately and is not a customer outage.
- During maintenance, readings and alerts are still recorded. Only notifications are held.

Thresholds: `RF_RELIABILITY_POLICY` for interfaces, loss, latency and repetition; the Tower Health policy screen for temperature, humidity, battery and UPS load.

## Device limit

At most 500 devices are polled one by one (`RF_SCHEDULER_MAX_DEVICES`), at one poll per 30 seconds each. Shorter intervals or several collectors on one device use more of it. Radios read through UISP do not count.

If more are enrolled, devices already polled continue, and the others are **not monitored**. The page shows a warning with their number, and their jobs show `limit_exceeded`. Do not raise the value: only 500 is [approved](../../PERFORMANCE-POLICY.md#500-device-class), and it is not qualified yet.

## Slow routers

`RF_SCHEDULER_ROUTER_LANES` (1 to 4) sets how many RouterOS reads may run at once. Keep 1 unless routers queue. See [measurements](ROUTER-LANES.md).
