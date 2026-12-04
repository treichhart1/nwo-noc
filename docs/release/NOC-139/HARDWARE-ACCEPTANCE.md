# Operator-controlled hardware acceptance

No procedure in this document was executed against equipment. Complete DEVICE-ACCEPTANCE.json privately for each exact model/build. Public reports must contain redacted asset references and hashes, not IPs, customers, keys, SNMP secrets or raw LTE subscriber identifiers. An offline fixture PASS never grants a live PASS.

## Common gate and expected evidence

1. Obtain separate written scope/endpoint/time-window authorization. Identify exact hardware revision, full firmware build, role, tower/POP, existing stable asset ID and upstream dependencies. Export no router configuration or private keys to CI.
2. Supply official versioned protocol/MIB documents, archive SHA256, module revisions/imports, exact indexes, units and enums. Record optional unsupported fields as unavailable. Do not substitute a similarly named model's MIB.
3. Operator creates a dedicated least-privilege read-only account and source-address restriction. Verify approved TLS hostname/IP SAN and trusted CA, or verified SNMPv3 authPriv with strong supported authentication/privacy algorithms. Do not use plaintext API8728, community strings, disabled verification or arbitrary command execution.
4. Configure the existing native/REST/RF scheduler administration and encrypted credential mechanism. Approve one device; start at300 seconds with existing request deadlines, bounded rows/bytes, leases and concurrency unchanged. Do not run a second poller or discovery scan. Native MikroTik scheduler jobs require at least40-second job timeout and lease at least timeout+5; transport request budget remains bounded30 seconds. Inspect the installed policy rather than raising limits indiscriminately.
5. Compare timestamped normalized values with the vendor UI/known counters on two or more polls. Record units, source, freshness and expected optional fields. Distinguish cumulative bytes/errors from derived rates; counter reset/wrap and device restart must not create negative rates or invented traffic. Capacity is not actual throughput or internet capacity.
6. In an isolated test fixture or separately authorized lab device, verify bad credentials, unavailable endpoint, malformed response, timeout, missing fields and recovery. Do not induce an outage on production. Verify bounded retries, lease release, stale/unknown status, sample/receipt uniqueness and no config commands. Missing/incomplete subscriber tables must not imply disconnection.
7. Review private monitoring history, topology impact and audit evidence. No SMS/Slack/public publication is authorized. Stop on permission escalation, unexplained load, unsafe transport, unverified units, duplicate samples or credential exposure. Emergency-disable the collector, revoke the scoped account and preserve evidence; do not delete historical records.

PASS requires an approved exact-build contract, secure permissions/transport, matching metrics, bounded polling, negative/recovery evidence and signed human review. FAIL means observed mismatch/unsafe behavior. BLOCKED means required documentation/security capability missing. NOT TESTED means no execution. OPERATOR ACTION REQUIRED means a documented procedure awaits authorization/configuration.

## Family-specific checks

| Family | Required access | Verify | Do not assume |
|---|---|---|---|
| RouterOS6.43+ API-SSL | TCP8729, trusted certificate/IP SAN, minimal `read`/`api` permissions appropriate to installed version | CPU/memory/uptime; interface byte/error/drop counters; OSPF6 neighbor schema; health only with documented units | Current secure firmware from protocol minimum; BGP; sensors on CHR; SwOS |
| RouterOS7 API-SSL/REST |8729 or HTTPS443; native fixed reads or documented REST allowlist; current REST permissions include `read,api,rest-api` | OSPF7 schema, interfaces, explicit advanced groups; optical/PoE one-shot monitors only for approved IDs | Arbitrary routes/commands, complete ASIC counters, inferred sensor units |
| CRS/netPower/hEX/RB5009/CCR | Exact board/firmware and optional monitor evidence | SFP optical units, PoE V/mA/W only when provided; raw health name/value/type; documented link transitions | Every model has optics, PoE, total power, CPU temperature or board voltage |
| RouterOS tunnels/IPAM | Minimal property projections, private management path | WireGuard handshake/counters, no keys; address/prefix/VLAN/VRF/ARP/DHCP/route observations | Handshake proves end-to-end reachability; overlaps across distinct VRFs conflict; observations automatically approve IPAM |
| LTE/5G | Sanitized recorded fixture only until native privacy-safe contract established | Verified signal units and technology-specific identifiers | Native LTE monitor is safe to log; IMSI/ICCID/IMEI; inferred NR cell/tower position |
| airMAX AC | UDP161 only if approved SNMPv3 authPriv supported; exact MIB/profile | Signal/noise/SNR, capacity vs throughput, Ethernet fields, GPS sync where mapped | NOC airMAX AC profile includes station count or modulation; every firmware supports authPriv |
| AF5XHD/AF11 | Official exact firmware MIB and secure protocol evidence first | Available units/alarms and model-specific contracts | Generic Ubiquiti/RAy3/Aviat profiles certify these models. AF11 native profile is absent |
| Wave LR/Pro and other60GHz | Authoritative firmware archive/UI-AF60 modules/imports/checksums and secure transport first | Only reviewed fields, AP/subscriber completeness and backup-radio semantics | Legacy airFiber OIDs, product SNMP label proves authPriv, complete station tables; blocker remains |
| Cambium ePMP/Force4600C | Official MIB and authPriv support per model/build | AP vs subscriber role, RSSI/modulation/frequency/width/capacity/Ethernet/availability where mapped | Force4600C is AP; AFC status is collected; AFC tokens/settings may be changed |
| RAy3 | Exact secure contract first; legacy cited guide alone insufficient | Directional RSL/Tx power/modulation/capacity/traffic/errors/temperature/alarms where mapped | v1/v2c meets authPriv policy;11GHz identifies firmware |
| Aviat | Exact model/build/MIB and SNMPv3 option/license proof | Same microwave unit/enum checks, per-carrier vs link aggregation | All11GHz products share WTM4000 protocol or enabled SNMPv3 |

## Limited pilot phases

A: synthetic isolated Ubuntu installation, all live integrations disabled; verify authentication, services, backup/recovery. B: separately authorize one router, one switch, one documented backhaul and one supported AP, one at a time,300-second intervals. C: expand to one approved tower only after accuracy, load, stale/timeout/recovery and privacy acceptance. D: additional towers require recorded approval and measured headroom. Never enable RF remediation, public incidents or customer messaging as a consequence of monitoring approval.

A111-12 synthetic capacity PASS is not actual hardware acceptance. Preserve all strict18+60-round measurements and monitor sustained CPU/history behavior on the eventual server; do not infer indefinite capacity from a30-minute soak.
