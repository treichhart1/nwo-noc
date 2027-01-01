# NOC-142 completion matrix

Initial complete module inventory plus confirmed granular gaps; GUI action inventory and vendor contracts require continuing review. No feature is removed. Source presence is not functional evidence.

Baseline: `ef49e82661110977f2ea27b99d1d8d98895c5a1f`. Production: **NO-GO**.

| ID | Module / feature | Implementation | Production status | Missing functionality / acceptance dependency |
|---|---|---|---|---|
| M001 | AI NOC dashboard / AI NOC dashboard | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Live statistics require verified collectors; unknown/stale preserved |
| M002 | Network topology / Network topology | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Approved topology only; no automatic network changes |
| M003 | Tower monitoring / Tower monitoring | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Hardware accuracy and sensor availability unverified |
| M004 | Device management / Device management | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Inventory is not verified live availability |
| M005 | MikroTik monitoring / MikroTik monitoring | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | No BGP collector, SwOS or safe native LTE monitor; model sensors optional |
| M006 | Ubiquiti monitoring / Ubiquiti monitoring | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Wave/AF5XHD model contracts and secure protocol/MIB acceptance blocked |
| M007 | Cambium monitoring / Cambium monitoring | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Exact MIB/build required; Force4600C subscriber role; no AFC state/config writes |
| M008 | Microwave monitoring / Microwave monitoring | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | RACOM secure transport and exact Aviat option/build blocked; no AF11 native profile |
| M009 | UISP integration / UISP integration | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Installed NMS schema and read-only account acceptance required |
| M010 | Down Detector / Down Detector | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Correlation is evidence-based, not confirmed cause; publication separate |
| M011 | AI IPAM / AI IPAM | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Discovery observations require approval; no address writes |
| M012 | Equipment inventory / Equipment inventory | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Actual assets and transactions need operator review |
| M013 | Technician dashboard / Technician dashboard | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Role restrictions preserved; synthetic work orders only |
| M014 | Maintenance and documentation / Maintenance and documentation | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Live scanner/current definitions and retention acceptance required |
| M015 | Fiber infrastructure / Fiber infrastructure | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Approved as-built import only; no separate repository changes |
| M016 | Wireless coverage / Wireless coverage | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Advisory modeling, not guaranteed coverage or certified FCC availability |
| M017 | LiDAR and terrain / LiDAR and terrain | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Licensed regional data and engineering/source validation required |
| M018 | Cellular mapping / Cellular mapping | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Open-data estimates not confirmed towers; licenses/coverage uncertain |
| M019 | Customer management / Customer management | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Canonical synthetic/export synchronization; not live billing certification |
| M020 | Powercode integration / Powercode integration | NATIVE_READ_IMPLEMENTED_ACCEPTANCE_IN_PROGRESS | LIVE_ACCEPTANCE_REQUIRED | Native V26.12.18 key-only read integration, minimized encrypted evidence, canonical customer/services, structured private GUI and bounded optional worker implemented. Final-source CI/recovery and separately authorized live connectivity remain required; no billing/provisioning writes. |
| M021 | Customer signup and installation / Customer signup and installation | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Turnstile, sender/domain/site activation and live operational review required |
| M022 | Cancellation and retention / Cancellation and retention | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Requests require identity review; no automatic cancellation/billing writes |
| M023 | Competitor intelligence / Competitor intelligence | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Reported offers and advisory risk are not verified competitor coverage or prediction |
| M024 | Profitability and ROI / Profitability and ROI | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Contracted/estimated versus billed revenue; no invented historical denominators |
| M025 | Unified communications / Unified communications | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Independent approvals/suppression; no native live delivery authorized |
| M026 | SMS Slack and email / SMS Slack and email | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Native Twilio/Telnyx/Slack/SendGrid/SMTP mock/local fixtures only; ambiguous acceptance quarantined |
| M027 | WordPress integrations / WordPress integrations | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Three installable plugins; no company website changes; public/private boundaries retained |
| M028 | FCC BDC Filing Center / FCC BDC Filing Center | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Internal validation only; Fabric license/current period engineering/certification and manual FCC acceptance required |
| M029 | System administration / System administration | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Actual VPN/MFA, TLS custody, server permissions and signing remain operator gates |
| M030 | Hardware and integration readiness / Hardware and integration readiness | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Documentary catalog/config presence; never synthetic-to-live certification |
| M031 | Global company/time-zone first-run wizard / Global company/time-zone first-run wizard | NOT IMPLEMENTED | BLOCKED | No global organization/profile wizard is introduced. Existing channel/plugin branding, notification time zone, interactive administrator setup and host network/backup configuration are used in order; no duplicate settings store. |
| M032 | Customer support and canonical tickets / Customer support and canonical tickets | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Per-workflow audit and current acceptance required; source presence alone does not establish completeness. |
| M033 | Customer Health Center / Customer Health Center | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Per-workflow audit and current acceptance required; source presence alone does not establish completeness. |
| M034 | LibreQoS read-only evidence / LibreQoS read-only evidence | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Installed-node 18-GET bulk adapter, local history, mapping review and native workspace; live/post-trial acceptance and opaque response schemas remain required. See [contract and operator guide](libreqos/OPERATOR-GUIDE.md). |
| D001 | Network monitoring / MikroTik native fleet | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | 2 simultaneous ROS6/7 TLS fixtures, not all owner hardware/firmware certification |
| D002 | Network monitoring / Multiple independent UISP servers | IMPLEMENTED_OFFLINE_VALIDATED | FULL_HOST_ACTIVATION_AND_FINAL_ACCEPTANCE_REQUIRED | Independent namespaces/vault/GET collector/UI; owner builds, full production host activation and final qualification remain |
| D003 | Network monitoring / SNMPv3 authPriv mixed vendor | IMPLEMENTED | LIVE_ACCEPTANCE_REQUIRED | Native GET transport exists; secure model/firmware mappings require evidence |
| D004 | Network monitoring / Router queue utilization | MISSING_NATIVE_METRICS | INCOMPLETE | No verified queue snapshot in native fixed-read/typed model |
| D005 | Network monitoring / End-to-end latency jitter packet loss | PARTIAL | INCOMPLETE | TCP check latency is not ICMP/one-way jitter or end-to-end packet loss |
| D006 | Network monitoring / Ubiquiti Wave and AF models | FOUNDATION_ONLY | VENDOR_BLOCKED | No blanket Wave/AF5XHD/AF11 native compatibility |
| D007 | Network monitoring / Cambium Force4600C and licensed microwave | PARTIAL | VENDOR_BLOCKED | Exact subscriber/AP firmware, secure RACOM/Aviat profiles and options unverified |
| D008 | Powercode / Native accounts services mappings packages statuses history revenue | NATIVE_READ_IMPLEMENTED_ACCEPTANCE_IN_PROGRESS | LIVE_ACCEPTANCE_REQUIRED | Complete supplied export reviewed: SHA256 032243f42be441c9dcc97517694c743c4cd2c30776175550b4ee9c9e6d5d3d68. Six reads allowlisted. Remaining gaps: untyped contact/relationship schemas, reviewed advertised units/statuses, unsupported revenue/write contracts, response-size acceptance and supported host activation scope. |
| D009 | Powercode / Provisioning and activation | SYNTHETIC_ONLY | VENDOR_BLOCKED | Provider-independent state/approval/idempotency exists; no native writes |
| D010 | Operations / Permanent production enrollment and revocation | PARTIAL | QUALIFICATION_BLOCKED | Current signed read-only pilot expires; cannot be permanent operating model |
| D011 | Performance / Mature history15-second timing | INTEGRITY_PASS_TIMING_FAIL | FAIL | Depth100 round1=17.115s; keep all30 measured rounds |
| D012 | Performance / Extended120-round timing | INTEGRITY_PASS_TIMING_FAIL | FAIL | Rounds14/96/118=17.092/15.447/15.035s,120000 samples/receipts retained |
| D013 | Performance / Combined360 rounds and qualified six hours | RUNNER_IMPLEMENTED | QUALIFICATION_BLOCKED | Historical combined failures and no qualified six-hour pass |
| D014 | GUI / Empty alert list health statement | CORRECTED_FUNCTIONAL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Empty list incorrectly says network is clear |
| D015 | GUI / Zero-valued device telemetry | EXISTING_ZERO_PRESERVATION | EXISTING_BEHAVIOR_BROWSER_VERIFIED | Initial suspected truthiness defect NOT REPRODUCED: CPU/RAM/signal are formatted into nonempty strings before fallback; retain current implementation and verify actual browser. |
| D016 | GUI / All routes controls forms and errors | PARTIAL_VERIFICATION | NOT_TESTED_EXHAUSTIVELY | 42-view screenshots are not every-button workflow certification |
| D017 | Security / Image and dependency findings | SCANNED | OPERATOR_ACTION_REQUIRED | 0HIGH/CRITICAL does not resolve lower findings or all licensing |
| D018 | Recovery / Independent physical off-site disaster recovery | VM_TESTED | OPERATOR_ACTION_REQUIRED | Disposable source-off VM restore is not physical off-site proof |
| D019 | Monitoring and GUI correctness / Offline rejection creates false reachability failure | CORRECTED_FUNCTIONAL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Corrected: manual collection now rejects policy/configuration before history writes; default worker suppresses unmeasured targets. |
| D020 | Monitoring and GUI correctness / Device and incident action exception handling | CORRECTED_FUNCTIONAL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Corrected: catch failed actions, preserve form/status and clear pending state; device browser negative paths passed. |
| D021 | Monitoring and GUI correctness / Structured API validation errors | CORRECTED_FUNCTIONAL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Corrected: bounded field-only validation descriptions; do not display rejected inputs or[object Object]. |

| D022 | GUI correctness / Empty tower inventory displays 100 percent | CORRECTED_BROWSER_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Unmeasured or recorded active/total; no live-health inference, legacy API preserved |

| D023 | Integration readiness / Enrolled fleets and independent sources omitted | CORRECTED_POSTGRESQL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Corrected configuration presence for native registry and independent UISP sources; unclassified activity is not live certification. |
| D024 | UISP RF freshness / Cached radio evidence stamped with collection time | CORRECTED_POSTGRESQL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Source lastSeen now required in collection; missing, malformed, stale and future evidence is skipped, original time retained and replay pacing enforced. |
| D025 | Customer Health integration / UISP bulk observations absent without per-device scheduler jobs | CORRECTED_POSTGRESQL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Timestamp-preserving UISP records, current source and canonical binding now supply telemetry_observed; no healthy reachability inferred. |
| D026 | Customer Health GUI / Retained radio and latency history absent from profiles | CORRECTED_ACTUAL_BROWSER_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Existing authorized network history renders units, zeroes and unavailable states; actual34PNG/9check browser acceptance passed. |

| D027 | Customer support diagnostics / Valid source label omitted | CORRECTED_POSTGRESQL_TESTED | FINAL_SOURCE_QUALIFICATION_REQUIRED | Distinguish authorized local records from fresh/stale/missing measurements; private metadata remains separate from public responses. |
| D028 | Customer privacy / Canonical contact at-rest encryption scope | FIELD_ENCRYPTION_IMPLEMENTED_ACCEPTANCE_IN_PROGRESS | SECURITY_REVIEW_REQUIRED | Additive migration0048, authenticated deterministic private fields, keyed contact indexes, offline bounded conversion and encrypted source observations implemented. SMS STOP supports encrypted identities. Final recovery, key custody, retention and deployment threat-model review remain required. |

Full dependencies, acceptance criteria and evidence provenance: COMPLETION.json. Static inventory:574API declarations and1,228controls across69TS/TSX sources (550buttons/60forms/51anchors). This is source inspection, not every-button/runtime/authorization certification.

Source does not prove native vendor compatibility. Live access, licensing and owner authorization remain separate. Baseline final13/13CI each and actual installed pilot do not certify full production. Four retained NOC141B diagnostic rounds above15seconds remain unresolved.

## Additional actual workflow corrections

- **D029 — Modal keyboard and pending-save controls**: Focus entry/return and Tab containment; rejected input retained; Escape/backdrop/cancel cannot interrupt in-flight save; duplicate save prevented. Evidence: {'kind': 'actual_browser_postgresql', 'passed': 4, 'scope': 'production-controls including actual delayed POST, no fabricated response'}.
- **D030 — Profile navigation and assessment freshness**: Profile receives focus/scroll; close restores trigger; explicit snapshot timestamp and manual refresh also refresh selected profile/history. Evidence: {'kind': 'actual_browser_postgresql', 'checks': 9, 'pngs': 34, 'scope': 'dirty functional checkpoint after 8020e26; no final archive qualification'}.
- **D031 — Nonstandard raw JSON rejected atomically**: Raw NaN/infinite/surrogate data previously caused database HTTP500; now HTTP422 before sample/device mutation. Valid large numbers, symbolic strings and zero preserved. Typed scalar startup failure hypothesis was NOT reproduced. Evidence: {'kind': 'real_postgresql_http', 'passed': 8, 'scope': 'invalid raw JSON and valid compatibility; native collector/history paths unchanged'}.
- **D032 — Legacy nonfinite private profile response**: Stored nonfinite latency caused private profile HTTP500. Response-only history projection now null/unavailable; raw observation remains unchanged. Evidence: {'kind': 'real_postgresql_http', 'passed': 1, 'scope': 'before500 reproduced, after200, canonical NaN remains stored'}.
- **D033 — Simultaneous RouterOS polls recorded as collection failures**: Losing the one-at-a-time RouterOS lane now defers the poll for one second instead of recording a failure and waiting a full interval. A lane blocked for a whole interval still alerts. Final exact-source CI is required. See [root cause and evidence](monitoring/SCHEDULER-CONTENTION.md).

## Current native Powercode working-tree audit

The owner-observed V2 read transport, minimization and reconciliation helpers are locally tested, but the complete installed OpenAPI export is not available in this turn or the recovered attachments. Native synchronization, canonical contact encryption, scheduler, GUI and exact-source acceptance are not complete. See [audit checkpoint](powercode/AUDIT-CHECKPOINT.md), [contract dependency](powercode/HISTORICAL-CONTRACT-PENDING.json) and [LibreNMS replacement readiness](powercode/LIBRENMS-READINESS.md). This is unpublished work, not a replacement for accepted baseline e0176a8 or its26/26CI evidence. No production or LibreNMS-retirement authorization.

## Network monitoring completion

These entries need final exact-source CI. None has live acceptance.

| ID | Feature | Status | Summary |
|---|---|---|---|
| D034 | Monitoring scheduler: Bounded RouterOS lanes | IMPLEMENTED_POSTGRESQL_TESTED | One to four concurrent RouterOS reads, default one. Per-device serialization, leases and receipts unchanged. |
| D035 | Network monitoring: Standard SNMP, UPS and environmental monitoring | IMPLEMENTED_POSTGRESQL_TESTED | IF-MIB, HOST-RESOURCES, UPS-MIB, ENTITY-SENSOR, BGP4 and OSPF reads by explicit enrollment. SNMPv2c only by expiring exception. |
| D036 | Network monitoring: ICMP reachability, latency and packet loss | IMPLEMENTED_POSTGRESQL_TESTED | Supersedes the D005 gap for latency and loss to approved devices. One-way jitter and end-to-end customer paths remain unmeasured. |
| D037 | MikroTik: Routing sessions, typed health and PSU state | IMPLEMENTED_POSTGRESQL_TESTED | RouterOS 7 BGP and OSPF sessions with history and alerts. RouterOS 6 BGP peer fields are undocumented and not guessed. |
| D038 | Notifications: Native Pushover | IMPLEMENTED_POSTGRESQL_TESTED | Submission, emergency priority, receipts, acknowledgement, cancellation, rate limits and ambiguous-send quarantine from the official API documentation. Replaces the earlier documentation block. Nothing was sent. |
| D039 | Network monitoring GUI: Device, routing, power, topology and configuration views | IMPLEMENTED_ACTUAL_BROWSER_TESTED | Inside RF Operations. Unsupported, stale and unknown values are labelled. |
| D040 | Customer support diagnostics: Evidence categories | IMPLEMENTED_POSTGRESQL_TESTED | Nine categories, each supported, not supported or insufficient evidence. Never a confirmed cause; human review required. |
| D041 | Host installer: Managed start refused after rapid upgrade cycles | CORRECTED_FUNCTIONAL_TESTED | Stop/start cycles of an upgrade could use up the systemd start limit, so the private ingress refused to start. Found in PR run 52182681616. The manager now waits for the unchanged limit window; limits and counters are not reset. |
| D042 | Monitoring durability: New collector readings rejected by the durable spool | CORRECTED_POSTGRESQL_TESTED | The spool accepted only the earlier job kinds. Found by the new tests before release. |
| D043 | Host authorization: Signed scope for every collector type | IMPLEMENTED_POSTGRESQL_TESTED | SNMP, SNMPv2c by exception, ICMP, UPS, sensors, radio, microwave, extra UISP servers, Powercode and LibreQoS. Off by default, at most 7 days. |
| D044 | Dashboard: ICMP-only devices counted as unchecked | CORRECTED_POSTGRESQL_TESTED | The dashboard now counts TCP and ICMP checks. The approved NOC-137A dashboard files are unchanged; main.tsx passes them the ICMP result. Customer Health, Equipment and RF Operations still use the TCP check for reachability. |
| D045 | Radio and microwave SNMP: Authorization rechecked before each request | CORRECTED_FUNCTIONAL_TESTED | The two older SNMP transports checked it only at activation and on each worker tick. |
| D046 | GUI: Every workspace, theme and size in a browser | IMPLEMENTED_ACTUAL_BROWSER_TESTED | 32 workspaces. Most hold little data in this fixture; the existing module previews cover filled views. Extends D016. |
| D047 | Security: New open API routes are refused by a test | IMPLEMENTED_POSTGRESQL_TESTED | 589 of 593 routes need a session; four are reviewed exceptions. |
| D048 | Notifications: Outbound message path on the installed host | MISSING | The signed scope covers equipment and data sources only. Provider addresses change, so exact addresses do not fit. Needs an owner decision. |
| D049 | GUI: Ten workspaces empty at the general address; broken tower names | CORRECTED_ACTUAL_BROWSER_TESTED | Opening ?workspace= for a workspace with its own address showed an empty page. It now redirects. Tower names no longer break in mid-word. |
| D050 | GUI: Maintenance left a refused request open | CORRECTED_ACTUAL_BROWSER_TESTED | A reply refused by the per-minute limit was never read, so the browser kept it open and the page hid the reason. The page now reads it and shows the reason. |
| D051 | Monitoring enrollment: Equipment of any vendor | CORRECTED_POSTGRESQL_TESTED | The reviewed inventory import recorded every new device as MikroTik, so a switch, UPS or sensor unknown to UISP could not be monitored on an installed host. It now takes a vendor and a site name. |
| D052 | Monitoring enrollment: Device limit of the host | IMPLEMENTED_POSTGRESQL_TESTED | Nothing limited how many devices are polled one by one. At most 500 are, the approved class; others are refused and shown. |

See the [LibreNMS replacement matrix](powercode/LIBRENMS-READINESS.md), [RouterOS lanes](monitoring/ROUTER-LANES.md) [production readiness](PRODUCTION-READINESS.md) and the [NOC-143 report](../NOC-143/README.md).
