# Hardware compatibility and supported metric inventory

Review date: 2026-12-04. Software representation is not firmware certification. All actual device/provider acceptance is NOT TESTED. No live connections were made. The source catalog is `backend/app/data/integration-readiness.json`; the private API expands profile metrics from the existing typed collector capabilities at runtime, avoiding a second field contract.

| Integration | Protocol/build requirement | Current classification |
|---|---|---|
| MikroTik API-SSL | API-SSL TCP8729; RouterOS6.43+ or7 protocol; exact supported secure build required | OPERATOR ACTION REQUIRED |
| MikroTik REST | HTTPS REST fixed GET paths; RouterOS7 only;7.25/7.26 manual policy requires read,api,rest-api | OPERATOR ACTION REQUIRED |
| MikroTik optional hardware/IPAM | Fixed native reads and explicit one-shot interface monitor; Exact RouterOS build,interface IDs and sensor units required | OPERATOR ACTION REQUIRED |
| MikroTik LTE/5G | Sanitized recorded evidence; native monitor deliberately denied; Exact modem/build plus source-minimized contract needed | BLOCKED |
| Ubiquiti airMAX | Explicit mapped SNMPv3 authPriv GET; Official exact firmware MIB and confirmed authPriv support required | OPERATOR ACTION REQUIRED |
| Ubiquiti airFiber5XHD | No model-certified native profile; Exact secure protocol and official firmware/MIB needed | BLOCKED |
| Ubiquiti AF11 | No AF11 native profile in the current closed microwave model; Exact model/build,secure protocol,MIB/carrier table required | BLOCKED |
| Ubiquiti Wave | Recorded synthetic architecture only; no native verified contract; Official firmware-specific UBNT/UI-AF60 MIB modules/imports and secure protocol required | BLOCKED |
| Cambium ePMP | Explicit mapped SNMPv3 authPriv GET; Exact firmware/MIB,role and approved authPriv contract required | OPERATOR ACTION REQUIRED |
| RACOM RAy3 | Typed export/SNMPv3 mapping foundation; documented legacy SNMP conflicts with required security; Official RAy3 SNMP guide listsv1/v2c; require vendor proof of a secure path | BLOCKED |
| Aviat microwave | Explicit mapped SNMPv3 authPriv GET; Exact model/build,feature license and official MIB required | OPERATOR ACTION REQUIRED |
| UISP Network | HTTPS GET allowlist; Verify installed console /api-docs/ schema against existing /nms/api/v2.1 contract | OPERATOR ACTION REQUIRED |
| Powercode | Provider-independent synthetic sync and provisioning contracts only; Installed official API schema/auth/paging/idempotency required | BLOCKED |
| Twilio | Approved HTTPS API; native request-signature callbacks; Installed provider/server contract and operator-owned sender/workspace required | OPERATOR ACTION REQUIRED |
| Telnyx | Approved HTTPS API; Ed25519 timestamped callbacks; Installed provider/server contract and operator-owned sender/workspace required | OPERATOR ACTION REQUIRED |
| Slack | Approved incoming webhook or chat.postMessage; signed interactions; Installed provider/server contract and operator-owned sender/workspace required | OPERATOR ACTION REQUIRED |
| SendGrid | Approved HTTPS Mail Send; authenticated Event Webhook; Installed provider/server contract and operator-owned sender/workspace required | OPERATOR ACTION REQUIRED |
| Authenticated SMTP | Allowlisted implicit TLS or mandatory STARTTLS; Installed provider/server contract and operator-owned sender/workspace required | OPERATOR ACTION REQUIRED |

## MikroTik API-SSL

Devices/types: CCR1036, CCR2116, RB5009, hEX/RB960, CHR, CRS running RouterOS.
Implementation: `backend/app/integrations/mikrotik_native.py`.
Metrics/contract: cpu_percent, ram_percent, uptime_seconds, interfaces.rx_bytes, interfaces.tx_bytes, interfaces.rx_errors, interfaces.tx_errors, interfaces.rx_drops, interfaces.tx_drops, ospf_neighbors, temperature_c (verified units only).

Missing/unverified: BGP peers not allowlisted; SwOS unsupported; CHR/hardware sensors not assumed present.
Offline regression sources: `backend/tests/test_mikrotik_native.py`, `backend/tests/test_mikrotik_advanced.py`, `backend/tests/test_monitoring_reliability.py`.
Official references: [1](https://manual.mikrotik.com/docs/developer-guides/api/), [2](https://manual.mikrotik.com/docs/developer-guides/rest-api/).

## MikroTik REST

Devices/types: RouterOS7 devices.
Implementation: `backend/app/integrations/mikrotik.py`.
Metrics/contract: cpu_percent, ram_percent, uptime_seconds, interfaces.rx_bytes, interfaces.tx_bytes, interfaces.rx_errors, interfaces.tx_errors, interfaces.rx_drops, interfaces.tx_drops, ospf_neighbors, temperature_c (verified units only).

Missing/unverified: RouterOS6 REST unsupported; BGP and advanced native-only resources not implied by base REST.
Offline regression sources: `backend/tests/test_read_only_integrations_postgres.py`.
Official references: [1](https://manual.mikrotik.com/docs/developer-guides/api/), [2](https://manual.mikrotik.com/docs/developer-guides/rest-api/).

## MikroTik optional hardware/IPAM

Devices/types: CRS RouterOS, netPower, RB5009, RB960, supported RouterOS routers.
Implementation: `backend/app/integrations/mikrotik_advanced.py`.
Metrics/contract: optical TX/RX dBm, SFP temperature/voltage, PoE output V/mA/W, health name/value/type, WireGuard handshake age/rx/tx, OSPF state, route/IPAM observations.

Missing/unverified: Handshake is not tunnel reachability; No total switch input power or full hardware-offload accounting; No private/preshared keys or PPP credentials.
Offline regression sources: `backend/tests/test_mikrotik_advanced.py`, `backend/tests/test_cellular_postgres.py`.
Official references: [1](https://manual.mikrotik.com/docs/developer-guides/api/), [2](https://manual.mikrotik.com/docs/developer-guides/rest-api/).

## MikroTik LTE/5G

Devices/types: LtAP mini, Chateau LTE/5G, LHG LTE/5G, SXT LTE, ATL LTE/5G.
Implementation: `backend/app/integrations/mikrotik_advanced.py`.
Metrics/contract: recorded LTE RSRP/RSRQ/RSSI/SINR, explicit recorded cell/carrier/uptime.

Missing/unverified: Native LTE monitor risks IMSI/ICCID/IMEI; No inferred NR/gNodeB,NSA/SA or antenna location; No native cellular polling authorization.
Offline regression sources: `backend/tests/test_mikrotik_advanced.py`, `backend/tests/test_cellular_postgres.py`.
Official references: [1](https://manual.mikrotik.com/docs/mobile-networking/lte-5g/).

## Ubiquiti airMAX

Devices/types: Rocket Prism Gen2 AC, airMAX AC subscriber.
Implementation: `backend/app/integrations/radio_snmp.py`.
Metrics/contract: See existing typed profile below.
Profile: `airmax-ac-mib-v1`. Exact fields are resolved by the existing `CAPABILITIES` or `CarrierMetrics`/`LinkMetrics` models, and displayed by the readiness API. Representation requires approved firmware-specific units, OIDs, indexes and enum mappings; it proves no device exposes those fields.

Missing/unverified: Station count not in airMAX profile; Missing GPS/throughput mapping remains unavailable; No inherited Wave/airFiber mappings; Modulation is not an airMAX AC profile field; do not infer it from rate.
Offline regression sources: `backend/tests/test_radio_snmp.py`, `backend/tests/test_radio_postgres.py`.
Official references: [1](https://techspecs.ui.com/uisp/wireless).

## Ubiquiti airFiber5XHD

Devices/types: AF5XHD.
Implementation: `backend/app/integrations/uisp_rf.py`.
Metrics/contract: See existing typed profile below.

Missing/unverified: No certified AF5XHD mapping; UISP explicit-unit projection is not native hardware certification.
Offline regression sources: `backend/tests/test_uisp_rf.py`.
Official references: [1](https://techspecs.ui.com/uisp/wireless).

## Ubiquiti AF11

Devices/types: airFiber11GHz.
Implementation: `backend/app/services/microwave_model.py`.
Metrics/contract: See existing typed profile below.

Missing/unverified: Racom/Aviat normalization must not be represented as AF11 support.
Offline regression sources: `backend/tests/test_microwave.py`.
Official references: [1](https://techspecs.ui.com/uisp/wireless).

## Ubiquiti Wave

Devices/types: Wave LR, Wave Pro, Wave Nano/AP/AP Micro/AP Gen2/Pico, AF60/LR/XR.
Implementation: `backend/app/services/wave_evidence.py`.
Metrics/contract: See existing typed profile below.

Missing/unverified: Official archive403 history retained; No invented OIDs or undocumented UISP fields; No insecure SNMP community fallback.
Offline regression sources: `backend/tests/test_wave_evidence.py`, `backend/tests/test_wave_postgres.py`.
Official references: [1](https://techspecs.ui.com/uisp/60ghz-wireless/wave-pro).

## Cambium ePMP

Devices/types: Force4600C subscriber module, ePMP AP/SM models individually reviewed.
Implementation: `backend/app/integrations/radio_snmp.py`.
Metrics/contract: See existing typed profile below.
Profile: `epmp-4600-mib-v1`. Exact fields are resolved by the existing `CAPABILITIES` or `CarrierMetrics`/`LinkMetrics` models, and displayed by the readiness API. Representation requires approved firmware-specific units, OIDs, indexes and enum mappings; it proves no device exposes those fields.

Missing/unverified: AFC status is not collected by current profile; Do not infer AP mode from Force4600C name; No AFC changes; review FSB9098 separately.
Offline regression sources: `backend/tests/test_radio_snmp.py`, `backend/tests/test_radio_postgres.py`.
Official references: [1](https://www.cambiumnetworks.com/support/field-service-bulletins/fsb9098/).

## RACOM RAy3

Devices/types: RAy3 11GHz exact revision.
Implementation: `backend/app/integrations/microwave_snmp.py`.
Metrics/contract: See existing typed profile below.
Profile: `microwave`. Exact fields are resolved by the existing `CAPABILITIES` or `CarrierMetrics`/`LinkMetrics` models, and displayed by the readiness API. Representation requires approved firmware-specific units, OIDs, indexes and enum mappings; it proves no device exposes those fields.

Missing/unverified: Current cited manual does not establish authPriv; No automatic SNMPv1/v2c downgrade; Exact MIB,units,carrier indexes and secure transport remain blocked.
Offline regression sources: `backend/tests/test_microwave.py`, `backend/tests/test_microwave_postgres.py`.
Official references: [1](https://www.racom.eu/eng/products/m/ray/app/snmp-ray3/ray3.html).

## Aviat microwave

Devices/types: Exact Aviat11GHz model,not frequency alone.
Implementation: `backend/app/integrations/microwave_snmp.py`.
Metrics/contract: See existing typed profile below.
Profile: `microwave`. Exact fields are resolved by the existing `CAPABILITIES` or `CarrierMetrics`/`LinkMetrics` models, and displayed by the readiness API. Representation requires approved firmware-specific units, OIDs, indexes and enum mappings; it proves no device exposes those fields.

Missing/unverified: WTM4000 datasheet describes SNMPv3 as option,not universal; Other Aviat models cannot inherit WTM compatibility.
Offline regression sources: `backend/tests/test_microwave.py`, `backend/tests/test_microwave_postgres.py`.
Official references: [1](https://aviat-store.aviatnetworks.com/amfile/file/download/file/299/product/21170/).

## UISP Network

Devices/types: Installed UISP Network console.
Implementation: `backend/app/integrations/uisp.py`.
Metrics/contract: inventory/sites/links/sectors, explicit-unit RF fields only.

Missing/unverified: No inferred units or Wave-specific undocumented fields; No native connection tested.
Offline regression sources: `backend/tests/test_uisp_rf.py`, `backend/tests/test_uisp_rf_collection.py`, `backend/tests/test_read_only_integrations_postgres.py`.
Official references: [1](https://help.uisp.com/hc/en-us/articles/22590956856087-UISP-CRM-API-Usage).

## Powercode

Devices/types: Installed platform/API version required.
Implementation: `backend/app/customers/powercode_service.py`.
Metrics/contract: synthetic customer/service/package sync, reviewed service/tower associations, approved provisioning previews/history.

Missing/unverified: No verified native endpoint/authentication; No native account creation,activation,billing or cancellation executor.
Offline regression sources: `backend/tests/test_powercode_integration.py`, `backend/tests/test_powercode_customers.py`.
Official references: [1](https://powercode.com/).

## Twilio

Devices/types: Twilio.
Implementation: `backend/app/notifications/sms_transport.py`.
Metrics/contract: submission, delivery events, STOP suppression, reconciliation.

Missing/unverified: Sender registration and real callback acceptance required.
Offline regression sources: `backend/tests/test_sms_providers.py`.
Official references: [1](https://www.twilio.com/docs/usage/security).

## Telnyx

Devices/types: Telnyx.
Implementation: `backend/app/notifications/sms_transport.py`.
Metrics/contract: submission, delivery events, STOP suppression, reconciliation.

Missing/unverified: Provider profile/sender approval and native callback acceptance required.
Offline regression sources: `backend/tests/test_sms_providers.py`.
Official references: [1](https://developers.telnyx.com/docs/messaging/messages/receiving-webhooks).

## Slack

Devices/types: Slack.
Implementation: `backend/app/notifications/slack_transport.py`.
Metrics/contract: submission, bot thread IDs, rate-limit scheduling, restricted interactions.

Missing/unverified: Webhook does not provide bot thread capabilities; Workspace/channel/user mapping acceptance required.
Offline regression sources: `backend/tests/test_slack_native.py`.
Official references: [1](https://api.slack.com/authentication/verifying-requests-from-slack).

## SendGrid

Devices/types: SendGrid.
Implementation: `backend/app/notifications/email_transport.py`.
Metrics/contract: accepted, delivered/bounce/complaint/unsubscribe events.

Missing/unverified: Domain identity/DKIM/SPF/DMARC and event key acceptance required.
Offline regression sources: `backend/tests/test_email_native.py`.
Official references: [1](https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/getting-started-event-webhook-security-features).

## Authenticated SMTP

Devices/types: Authenticated SMTP.
Implementation: `backend/app/notifications/email_transport.py`.
Metrics/contract: SMTP acceptance, stable Message-ID, ambiguous acceptance quarantine.

Missing/unverified: SMTP acceptance is not final delivery; No automatic bounce/complaint receipt fabrication.
Offline regression sources: `backend/tests/test_email_native.py`.
Official references: [1](https://www.rfc-editor.org/rfc/rfc8314).
