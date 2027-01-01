# LibreNMS replacement matrix

**Retirement decision: NO-GO.** Nothing here was tested on live equipment, and LibreNMS was not contacted, changed or stopped.

Of 22 capabilities, 15 are implemented in software, 4 are partial and 3 are blocked by missing vendor documentation. "Implemented" means source plus passing synthetic tests. The first audit of this file covered `e0176a8`; its statuses are kept in the "Was" column.

**Activation:** the signed read-only host authorization now covers standard SNMP, UPS, sensors, ICMP, radio and microwave collectors, off by default. See [signed host authorization](../../NOC-143/SIGNED-HOST-SCOPE.md). Performance qualification and live acceptance are still open.

## Status

| Capability | Status | Was | What works | Still partial or needed from the owner |
|---|---|---|---|---|
| SNMP v2c | IMPLEMENTED | MISSING | Off by default. Needs two host switches and a per-device exception with address, reason, reference and expiry. Encrypted community, GET only, no downgrade from v3, clear GUI warning. | None |
| SNMP v3 | IMPLEMENTED | PARTIAL | Mapped vendor profiles plus standard profiles with fixed OIDs. GET only, bounded, SHA-256/AES authPriv. | Vendor MIBs only for vendor-specific metrics |
| Device reachability | IMPLEMENTED | PARTIAL | Bounded ICMP echo: responding state, latency, measured loss, stale and unknown states, repeated-failure and recovery thresholds, parent dependency. Kept apart from management and collector failures. | None |
| Interface throughput | IMPLEMENTED | PARTIAL | IF-MIB with name-verified identity, 32 and 64 bit counters, wrap, reset, restart and discontinuity handling, utilization, flapping and history graphs. RouterOS counters as before. | None |
| Interface errors and discards | IMPLEMENTED | PARTIAL | RX/TX errors and discards as rates with enter and clear thresholds. Missing counters stay unavailable. | None |
| CPU and memory | IMPLEMENTED | PARTIAL | HOST-RESOURCES-MIB processors and storage; RouterOS resource reads. | Vendor MIB where the standard MIB is absent, including SwOS |
| Hardware temperature | IMPLEMENTED | PARTIAL | ENTITY-SENSOR-MIB with reported unit, scale and operational state; typed RouterOS 7 health values. | Vendor MIB for non-standard sensors |
| Voltage and power supplies | PARTIAL | PARTIAL | DC voltage by ENTITY-SENSOR, UPS voltages, RouterOS 7 voltage and PSU state, optical and PoE readings. | RouterOS 6 PSU field documentation; vendor PSU MIBs for other switches |
| OSPF neighbors | IMPLEMENTED | PARTIAL | OSPF-MIB by enrolled neighbor and RouterOS 6/7 reads, with session history, alerts and recovery. | None for OSPFv2; OSPFv3 not covered |
| BGP neighbors | PARTIAL | MISSING | RouterOS 7 sessions by a fixed optional read, and BGP4-MIB for enrolled IPv4 peers, with history, alerts and recovery. | RouterOS 6 BGP peer fields; IPv6 peers need a vendor MIB |
| Licensed microwave | PARTIAL | PARTIAL | Vendor-neutral carrier and link model: RSL, transmit power, SNR, modulation and its changes, bandwidth, capacity, throughput, errors, temperature, several carriers, both directions, history. | See the three vendor rows |
| Aviat | EXTERNALLY_BLOCKED | EXTERNALLY_BLOCKED | Secure mapped foundation exists. No OID was invented. | Exact model and firmware, SNMPv3 license status, official MIB archive with checksum |
| AF11 | EXTERNALLY_BLOCKED | EXTERNALLY_BLOCKED | No profile exists and none is inferred from another vendor. | Exact model and firmware, official MIB or UISP field contract, proof of a secure read path |
| RACOM RAy3 | EXTERNALLY_BLOCKED | EXTERNALLY_BLOCKED | Typed foundation exists. The reviewed guide lists SNMPv1/v2c only. | Official MIB for the installed firmware and a written statement on SNMPv3 support |
| UPS monitoring | IMPLEMENTED | MISSING | Standard UPS-MIB: charge, runtime, battery condition, input and output voltage, load, utility loss, battery operation, transfers, low battery and communication failure. Linked to the site and tower power correlation. No tests, shutdown or restart. | Vendor MIB for UPS cards without RFC 1628 |
| Environmental sensors | IMPLEMENTED | PARTIAL | Cabinet and equipment temperature, humidity, DC voltage, AC presence, supply state and door contacts, with thresholds, hysteresis, history and recovery. | Vendor MIB for non-standard sensors |
| Historical graphs | IMPLEMENTED | IMPLEMENTED | Existing RF history plus interface, reachability, system, power and environment graphs up to 7 days, with gaps shown. | None |
| Device discovery | PARTIAL | PARTIAL | Reviewed UISP inventory and native IPAM observations. Deliberately no address scan and no automatic enrollment. | None |
| Alerting | IMPLEMENTED | IMPLEMENTED | Repetition, hysteresis, deduplication, acknowledgement, escalation, recovery and parent suppression that keeps each alert recorded. Pushover, Slack, SMS and email share one path. | None |
| Maintenance suppression | IMPLEMENTED | PARTIAL | One scope for device, interface, site, link, parent and downstream maintenance. Readings and alerts are still recorded; only notifications are held. | None |
| Retention | IMPLEMENTED | IMPLEMENTED | Bounded history retention, unchanged. | None |
| Recovery | IMPLEMENTED | IMPLEMENTED | Encrypted backup and independent second-guest restore are automated. The latest VM runs failed before the restore step; see TASK-LOG.md. | None |

## Models, security and live acceptance

Live acceptance is **not tested** for every row.

| Capability | Models and firmware | Required security configuration | Live acceptance still needed |
|---|---|---|---|
| SNMP v2c | Only equipment that cannot use SNMPv3 | Both SNMP_LEGACY_V2C switches plus the expiring exception; isolated management network | Owner decision per device; replace the equipment where possible |
| SNMP v3 | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval | Compare algorithms and values on each exact model |
| Device reachability | Any device that answers ICMP | REACHABILITY_ICMP_ENABLED, approved address, unprivileged ICMP socket for the service group | Authorized ICMP from the NOC host; timeout and recovery comparison |
| Interface throughput | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval | Compare rates with the device and LibreNMS for each model |
| Interface errors and discards | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval | Counter support per exact model |
| CPU and memory | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. RouterOS 6 and 7 fixtures; exact router models not certified | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval; API-SSL with verified certificate, read-only account, fixed read list | Value comparison per model |
| Hardware temperature | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. RouterOS 6 and 7 fixtures; exact router models not certified | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval; API-SSL with verified certificate, read-only account, fixed read list | Sensor index and placement review |
| Voltage and power supplies | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. RouterOS 6 and 7 fixtures; exact router models not certified | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval; API-SSL with verified certificate, read-only account, fixed read list | Exact PSU field names on installed routers |
| OSPF neighbors | Any model that answers the standard MIB; each exact model and firmware is recorded at enrollment. None certified live. RouterOS 6 and 7 fixtures; exact router models not certified | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval; API-SSL with verified certificate, read-only account, fixed read list | Observe a planned adjacency change |
| BGP neighbors | RouterOS 7 fixtures; routers with BGP4-MIB | Optional routing reads must be enabled per router; API-SSL with verified certificate, read-only account, fixed read list | Observe a planned session change |
| Licensed microwave | No model certified | SNMPv3 authPriv mapping per exact model | Exact installed model, firmware and licenses |
| Aviat | Exact model unknown; 11 GHz is a band, not a model | SNMPv3 authPriv; the feature may need a license | One supervised read after documentation |
| AF11 | Exact AF11 hardware revision unknown | Secure read path not documented | One supervised read after documentation |
| RACOM RAy3 | Exact RAy3 firmware unknown | SNMPv3 not proven. SNMPv2c would need the separate exception and a reviewed profile | One supervised read after documentation |
| UPS monitoring | UPS cards that implement RFC 1628; none certified live | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval | Confirm RFC 1628 support and voltage limits per unit; observe a supervised transfer |
| Environmental sensors | Sensors in ENTITY-SENSOR-MIB; none certified live | SNMPv3 authPriv (SHA-256/AES), approved address, sealed credentials, SNMP_STANDARD_ENABLED, administrator approval | Confirm sensor index, unit and contact meaning on site |
| Historical graphs | All enrolled devices | Operator sign-in | Live freshness and storage sizing |
| Device discovery | UISP and RouterOS inventory | Existing UISP and RouterOS authorization | Review ambiguous matches; enroll each device |
| Alerting | All enrolled devices | Provider, host and event approvals are separate | Pilot thresholds and one supervised message per provider |
| Maintenance suppression | All enrolled devices | Existing maintenance permissions | One real maintenance window |
| Retention | All | Administrator policy | Storage sizing and long-duration qualification |
| Recovery | Ubuntu 24.04 x86-64-v2 host | Signed package and age recipient key | Current-source VM pass, physical off-site restore, production signing |

## Source and tests

| Capability | Source | Tests |
|---|---|---|
| SNMP v2c | `backend/app/integrations/standard_snmp.py`<br>`backend/app/monitoring_enrollment.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_monitoring_enrollment.py` |
| SNMP v3 | `backend/app/integrations/radio_snmp.py`<br>`backend/app/integrations/standard_snmp.py` | `backend/tests/test_radio_snmp.py`<br>`backend/tests/test_standard_monitoring.py` |
| Device reachability | `backend/app/integrations/icmp_reachability.py`<br>`backend/app/services/monitoring_alerts.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py`<br>`backend/tests/test_monitoring_correlation_postgres.py` |
| Interface throughput | `backend/app/integrations/standard_snmp.py`<br>`backend/app/services/standard_observation.py`<br>`frontend/src/ui/TimeSeries.tsx` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py`<br>`backend/tests/test_mikrotik_native.py` |
| Interface errors and discards | `backend/app/integrations/standard_snmp.py`<br>`backend/app/services/standard_observation.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py` |
| CPU and memory | `backend/app/integrations/standard_snmp.py`<br>`backend/app/integrations/mikrotik_native.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_mikrotik_native.py` |
| Hardware temperature | `backend/app/integrations/standard_snmp.py`<br>`backend/app/integrations/mikrotik_advanced.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_mikrotik_advanced.py` |
| Voltage and power supplies | `backend/app/integrations/standard_snmp.py`<br>`backend/app/integrations/mikrotik_advanced.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_mikrotik_advanced.py` |
| OSPF neighbors | `backend/app/integrations/standard_snmp.py`<br>`backend/app/integrations/mikrotik_advanced.py`<br>`backend/app/services/monitoring_alerts.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py`<br>`backend/tests/test_monitoring_correlation_postgres.py` |
| BGP neighbors | `backend/app/integrations/mikrotik_advanced.py`<br>`backend/app/integrations/standard_snmp.py`<br>`backend/app/services/monitoring_alerts.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py`<br>`backend/tests/test_monitoring_correlation_postgres.py` |
| Licensed microwave | `backend/app/services/microwave_model.py`<br>`backend/app/integrations/microwave_snmp.py` | `backend/tests/test_microwave.py`<br>`backend/tests/test_microwave_postgres.py` |
| Aviat | `docs/release/NOC-139/SUPPORTED-METRICS.json` | `backend/tests/test_microwave.py` |
| AF11 | `docs/release/NOC-139/HARDWARE-COMPATIBILITY.md` | `backend/tests/test_microwave.py` |
| RACOM RAy3 | `docs/release/NOC-139/OFFICIAL-SOURCES.md` | `backend/tests/test_microwave.py` |
| UPS monitoring | `backend/app/integrations/standard_snmp.py`<br>`backend/app/tower_health/analytics.py`<br>`backend/app/down_detector/engine.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py` |
| Environmental sensors | `backend/app/integrations/standard_snmp.py`<br>`backend/app/tower_health/contracts.py` | `backend/tests/test_standard_monitoring.py`<br>`backend/tests/test_standard_monitoring_postgres.py` |
| Historical graphs | `backend/app/api/standard_monitoring_routes.py`<br>`frontend/src/ui/TimeSeries.tsx` | `backend/tests/test_standard_monitoring_postgres.py`<br>`frontend/tests/monitoring-acceptance.mjs` |
| Device discovery | `backend/app/integrations/imports.py` | `backend/tests/test_native_inventory.py` |
| Alerting | `backend/app/services/monitoring_alerts.py`<br>`backend/app/notifications/pushover_service.py` | `backend/tests/test_monitoring_reliability.py`<br>`backend/tests/test_monitoring_correlation_postgres.py`<br>`backend/tests/test_pushover_postgres.py` |
| Maintenance suppression | `backend/app/services/maintenance_scope.py` | `backend/tests/test_monitoring_correlation_postgres.py`<br>`backend/tests/test_down_detector.py` |
| Retention | `backend/app/customer_health/service.py` | `backend/tests/test_libreqos_node_postgres.py` |
| Recovery | `tests/installer/pilot_vms.py`<br>`scripts/host/manager.py` | `tests/installer/pilot_vms.py`<br>`backend/tests/test_host_installer.py` |

## Vendor documents the owner must obtain

1. **Aviat:** exact model and firmware from the unit label and web page, whether SNMPv3 is licensed, and the official MIB archive for that firmware.
2. **RACOM RAy3:** exact firmware, its official MIB, and a written answer on SNMPv3 authPriv support.
3. **Ubiquiti AF11:** exact model and firmware, and either its official MIB or the UISP field contract, plus the secure read method.
4. **MikroTik RouterOS 6:** an authoritative field list for BGP peers and PSU state, or a decision to upgrade those routers to RouterOS 7.
5. **UPS and sensor units:** model and firmware, and confirmation of UPS-MIB (RFC 1628) or ENTITY-SENSOR-MIB support. Otherwise the vendor MIB.

Send MIB files with their source and SHA-256. Do not put addresses or credentials in this repository.

## Device-by-device comparison procedure

Run this only after written authorization. LibreNMS keeps running and stays the system of record throughout.

1. Export the LibreNMS device list to a private location. Give each device a row: model, firmware, site, LibreNMS metrics and alert rules in use.
2. Mark every LibreNMS metric as covered, not needed (owner decides) or missing in the NOC. One missing required metric keeps that device NO-GO.
3. Enroll **one** device: approved address, read-only account, sealed credentials, 300-second interval. Validate the file with `python -m app.monitoring_enrollment check`.
4. For at least seven days compare, at matching times: up/down state, interface names and speeds, 5-minute RX/TX rates, errors, discards, CPU, memory, temperature, voltage and neighbor states.
5. Accept only if states match, rates agree within 5% after aligning time windows, no counter spike follows a reboot, and every gap has an explanation. Record mismatches and keep them.
6. In a planned window, cause one real event per type in use (port down, reboot, neighbor loss, UPS transfer). Both systems must alert and recover. Record both times.
7. Repeat for one device of each model, then the rest of that model in batches of at most ten.
8. Run both systems together for at least 30 days with the whole network enrolled. Compare every alert weekly.
9. Confirm history export, backup and a restore test for the NOC.
10. The owner signs retirement per device group. Before any change, keep a LibreNMS backup and a tested way to turn it back on.

Stop and return to LibreNMS-only alerting if the NOC misses a real outage, reports a false one, or raises device CPU noticeably.
