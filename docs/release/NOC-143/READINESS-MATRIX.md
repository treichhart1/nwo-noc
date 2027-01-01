# Production readiness matrix

"Implemented" means source plus passing synthetic tests. **Nothing was accepted on live equipment or with a live provider.**

| Capability | Status | Verified by | Still needed |
|---|---|---|---|
| Powercode | Implemented, read-only | PostgreSQL and browser tests | Live comparison; confirm status and speed units. Writes and provisioning do not exist |
| LibreQoS | Implemented, read-only | PostgreSQL and browser tests | Live comparison with the installed version |
| Several UISP servers | Implemented, read-only | PostgreSQL, browser and VM tests | Live schema check for each server |
| MikroTik RouterOS 7 | Implemented | TLS fixtures, PostgreSQL and VM tests | Live comparison for each model |
| MikroTik RouterOS 6 | Partial | Same | **Externally blocked:** field list for BGP peers and power supplies |
| SNMPv3 | Implemented | Fixtures; signed VM test | Live comparison for each model |
| SNMPv2c, controlled | Implemented, off | Negative tests at every switch | Owner exception per device |
| ICMP reachability | Implemented | Fixtures; signed VM test | Authorized live test |
| Interfaces and graphs | Implemented | Counter wrap, reset and gap tests; browser | Live comparison |
| OSPF | Implemented for OSPFv2 | PostgreSQL tests | OSPFv3 missing |
| BGP | Partial | RouterOS 7 and BGP4-MIB tests | RouterOS 6 and IPv6 peers |
| UPS | Implemented, standard MIB | PostgreSQL tests | Confirm each unit supports RFC 1628 |
| Environment | Implemented, standard MIB | PostgreSQL tests | Confirm sensor meaning on site |
| Microwave framework | Implemented | PostgreSQL tests | See the next row |
| Aviat, RACOM RAy3, AF11 profiles | **Externally blocked** | None | [Vendor documents](#vendor-documents) |
| Alerting and maintenance | Implemented | PostgreSQL tests | Pilot thresholds |
| Dependency mapping | Implemented | PostgreSQL tests | Reviewed parent links for the real network |
| Customer Health | Implemented | PostgreSQL, browser and VM tests | Reviewed customer-to-device matches |
| AI support | Implemented, human review required | PostgreSQL and browser tests | Reviewed local knowledge; no device commands |
| Pushover | Implemented, off | Fixtures only | Account; outbound path (below) |
| SMS inbox and campaigns | Implemented, off | Fixtures only | Carrier registration; outbound path |
| Slack and email | Implemented, off | Fixtures only | Accounts; outbound path |
| Outbound path for messages on the installed host | **Missing** | Not applicable | Owner decision; see [activation stage 10](ACTIVATION.md) |
| FCC BDC filing center | Implemented, no submission | Validation tests | Fabric license, engineering review, manual filing |
| WordPress plugins | Implemented | Plugin and browser tests | Separate site approval |
| Signed host authorization | Implemented | [Requirement table](SIGNED-HOST-SCOPE.md#requirement-and-evidence) | Signing key and approver |
| Backup and recovery | Implemented | VM restore on a second machine | Physical off-site restore |
| Handoff files | Implemented | `AGENTS.md`, `CLAUDE.md`, `TASK-LOG.md` | None |
| Combined and six-hour performance | **Externally blocked** | Runner and preflight exist | [Qualified host](QUALIFICATION-HOST.md) |
| Production signing and licenses | **Externally blocked** | Not applicable | [Owner checklist](OWNER-CHECKLIST.md) |

## Known limits of the monitoring views

- Reachability by ICMP now counts on the dashboard. **Customer Health, Equipment and RF Operations still use the TCP check for "reachable"**; a device with only ICMP shows as unknown there, never as healthy.
- An authorization lasts at most 7 days.
- Router queue statistics, SwOS, and one-way delay are not measured.

## Vendor documents

| Vendor | Exact need |
|---|---|
| Aviat | Model from the unit label (the 11 GHz band is not a model), firmware, SNMPv3 license, official MIB archive for that firmware |
| RACOM RAy3 | Exact firmware, its MIB, and a written statement on SNMPv3 authPriv. The reviewed guide lists only SNMPv1 and v2c |
| Ubiquiti AF11 | Hardware revision, firmware, official MIB or UISP field list, secure read method |
| MikroTik RouterOS 6 | Official field list for BGP peers and power supplies, or an upgrade to RouterOS 7 |
| UPS units | Card model and firmware; RFC 1628 support, or the vendor MIB |
| Environmental units | Model and firmware; ENTITY-SENSOR-MIB support, or the vendor MIB; meaning of each contact |
| Legacy SNMP equipment | Model, firmware, and proof that SNMPv3 is impossible, before any SNMPv2c exception |

Send each MIB with its source and SHA-256. Nothing is guessed in the meantime.
