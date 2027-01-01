# Signed host authorization

The installed web application, API and database have no outside network access. Only the `worker` container can get it, and only for destinations named in a file signed by a separate person's Ed25519 key. It is **off after installation**, and nothing here authorizes a live connection.

## What one authorization names

| Field | Rule |
|---|---|
| Source | Exact installed commit and tree. An upgrade makes it invalid. |
| Host | SHA-256 of this machine's ID. It cannot be reused on another host. |
| Expiry | At most 7 days; the preparation tool uses 24 hours. |
| Routers | Up to 256 MikroTik devices, each with inventory ID and exact address. |
| Enrolled collectors | `snmp` (also UPS and sensors), `reachability` (ICMP), `radio`, `microwave`. Together with the routers at most 500 devices, the [approved class](../PERFORMANCE-POLICY.md#500-device-class) of the production host. |
| Sources | Up to 8 more UISP servers, 10 LibreQoS nodes, 1 Powercode server: exact HTTPS origin, exact address and named read operations. |
| Pace | 60 seconds at the fastest; 300 by default. |
| Credentials and trust | SHA-256 of the encrypted credentials and of the CA bundle. |

Format 1 (MikroTik plus one UISP server) is unchanged. Format 2 adds the enrolled collectors and extra sources.

## Requirement and evidence

| Requirement | How it is enforced | Test |
|---|---|---|
| Disabled by default | No signed file, no outside network | `test_format_one_leaves_every_added_collector_off` |
| Signature | OpenSSL Ed25519 check against a key pinned on the host | `test_signed_scope_rejects_modified_inputs_and_wrong_authority`; VM: unsigned scope refused |
| Expiry | Checked at activation, on every worker tick and before every request | `test_authorization_expires_and_is_bound_to_one_host_and_source`, `test_every_snmp_and_radio_request_rechecks_the_authorization` |
| Credential revocation | `disable` renames the authorization first, so the worker refuses the next request; then it is stopped. Changed ciphertext fails its checksum | `test_credentials_must_match_the_signed_names_exactly`; VM: supported offline return |
| Exact destinations | Single addresses only: no ranges, host-name lookups or redirects | `test_scope_two_fails_closed` |
| Kernel egress | systemd slice with `IPAddressDeny=any` plus the exact addresses. A real allowed and a real denied connection are tried first; ICMP has its own denial test | VM: `core_actual_kernel_egress_enforcement_and_scoped_activation`, `core_signed_snmp_and_icmp_scope_kernel_enforced` |
| TLS | Certificate and name checks stay on, using the reviewed CA bundle | VM: `core_actual_tls_uisp_get_collection` |
| Reboot | The host starts with everything denied, rechecks the signature, then opens the exact addresses | VM: reboot phase |
| Upgrade | The new commit no longer matches | `test_authorization_expires_and_is_bound_to_one_host_and_source` |
| Foreign host | A restored backup starts offline | VM: second-host recovery |
| Emergency disable | One command, works without a network | `test_boot_scope_failure_returns_to_offline_without_deleting_data` |
| Offline web application | May save only a source named in the signed file, and never collects | `test_host_scope_sources_postgres.py` |

VM tests use synthetic equipment in GitHub Actions. They are not live acceptance. See the [completion report](README.md#workflow-results) for their latest result.

Not possible by any setting: SNMP SET, walks, scans, caller-supplied OIDs, free RouterOS commands, reboots or configuration changes.

## Prepare a collectors file

Every `device_id` must already be in the inventory with the same address. Equipment that UISP does not know is added with the [reviewed import](../NOC-144/VM106-ACCEPTANCE.md#c3-add-the-router-to-the-inventory).

Keep it on the NOC host, owned by root with mode `0600`. It holds **no credentials**. Never commit the real file.

```json
{
  "snmpv2c_approved": false,
  "enrolled": [
    {"kind": "snmp", "device_id": 21, "address": "203.0.113.21", "interval_seconds": 300,
     "credential": "tower-switches",
     "config": {"profile": "site.switch", "model": "EXACT MODEL", "firmware": "EXACT VERSION",
                "interfaces": [{"index": 1, "name": "ether1"}]}},
    {"kind": "snmp", "device_id": 22, "address": "203.0.113.22", "interval_seconds": 300,
     "credential": "site-ups",
     "config": {"profile": "site.ups", "model": "EXACT MODEL", "firmware": "EXACT VERSION",
                "ups": {"input_present_volts": 100, "input_absent_volts": 20}}},
    {"kind": "reachability", "device_id": 21, "address": "203.0.113.21", "interval_seconds": 300,
     "credential": null, "config": {}}
  ],
  "sources": [
    {"provider": "uisp", "origin": "https://uisp-west.example.com", "address": "203.0.113.40",
     "operations": ["inventory"]},
    {"provider": "powercode", "origin": "https://billing.example.com:444", "address": "203.0.113.41",
     "operations": ["synchronize", "tickets"]},
    {"provider": "libreqos", "origin": "https://shaper.example.com", "address": "203.0.113.42",
     "operations": ["telemetry"]}
  ]
}
```

- `credential` is a label. The tool asks for each label's SNMP user and keys once, hidden. Devices with the same label share them.
- Powercode, LibreQoS and extra UISP credentials are entered in the private web screens, which encrypt them.
- **SNMPv2c** needs `"snmpv2c_approved": true`, its own label, and the per-device `legacy_v2c` block described in the [monitoring guide](../NOC-142/monitoring/OPERATOR-GUIDE.md#snmpv2c). Neither works alone.

## Prepare, sign, activate

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py prepare \
  --scope-directory /root/noc-scope-1 --ca-file /root/approved-monitoring-ca.pem \
  --authority-file /root/monitoring-authority.pub --collectors-file /root/collectors.json
```

This connects to nothing. The approver then reviews `authorization.json` on their own machine and signs its exact bytes:

```bash
openssl pkeyutl -sign -inkey monitoring-authority-private.pem -rawin -in authorization.json -out authorization.sig
```

Put `authorization.sig` in the scope directory with the owner and mode the worker needs:

```bash
sudo install -o 10001 -g 10001 -m 0400 authorization.sig /root/noc-scope-1/authorization.sig
```

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py activate --scope-directory /root/noc-scope-1
```

If any check fails, the worker returns to offline and data is kept.

## Renew before expiry

An expired authorization stops collection. Data stays, readings become stale, and they are not shown as outages. There is no automatic renewal.

1. Run `prepare` again with a **new** scope directory and the same reviewed collectors file.
2. Sign the new file.
3. Run `disable`, then `activate` with the new directory. Collection pauses for a few minutes.

The 7-day limit means someone must sign at least weekly. That suits a pilot, not permanent operation. A longer limit is an owner security decision and is not changed here.

## Emergency stop

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py disable
```

LibreNMS keeps running and is not affected.
