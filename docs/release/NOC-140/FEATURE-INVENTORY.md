# Verified feature inventory

The implementation column means source exists and is integrated, not that a provider/device is certified. Every live integration remains disabled pending separate acceptance. Per-feature exact paths, last-touch commits and regression sources are in FEATURE-INVENTORY.json.

|Feature|Status|Remaining limitation|
|---|---|---|
|AI NOC dashboard|OFFLINE TESTED|Live statistics require verified collectors; unknown/stale preserved|
|Network topology|OFFLINE TESTED|Approved topology only; no automatic network changes|
|Tower monitoring|OFFLINE TESTED|Hardware accuracy and sensor availability unverified|
|Device management|OFFLINE TESTED|Inventory is not verified live availability|
|MikroTik monitoring|OFFLINE TESTED|No BGP collector, SwOS or safe native LTE monitor; model sensors optional|
|Ubiquiti monitoring|OFFLINE TESTED|Wave/AF5XHD model contracts and secure protocol/MIB acceptance blocked|
|Cambium monitoring|OFFLINE TESTED|Exact MIB/build required; Force4600C subscriber role; no AFC state/config writes|
|Microwave monitoring|OFFLINE TESTED|RACOM secure transport and exact Aviat option/build blocked; no AF11 native profile|
|UISP integration|OFFLINE TESTED|Installed NMS schema and read-only account acceptance required|
|Down Detector|OFFLINE TESTED|Correlation is evidence-based, not confirmed cause; publication separate|
|AI IPAM|OFFLINE TESTED|Discovery observations require approval; no address writes|
|Equipment inventory|OFFLINE TESTED|Actual assets and transactions need operator review|
|Technician dashboard|OFFLINE TESTED|Role restrictions preserved; synthetic work orders only|
|Maintenance and documentation|OFFLINE TESTED|Live scanner/current definitions and retention acceptance required|
|Fiber infrastructure|OFFLINE TESTED|Approved as-built import only; no separate repository changes|
|Wireless coverage|OFFLINE TESTED|Advisory modeling, not guaranteed coverage or certified FCC availability|
|LiDAR and terrain|OFFLINE TESTED|Licensed regional data and engineering/source validation required|
|Cellular mapping|OFFLINE TESTED|Open-data estimates not confirmed towers; licenses/coverage uncertain|
|Customer management|OFFLINE TESTED|Canonical synthetic/export synchronization; not live billing certification|
|Powercode integration|BLOCKED|Native endpoints/auth/write semantics unverified; native connectivity BLOCKED|
|Customer signup and installation|OFFLINE TESTED|Turnstile, sender/domain/site activation and live operational review required|
|Cancellation and retention|OFFLINE TESTED|Requests require identity review; no automatic cancellation/billing writes|
|Competitor intelligence|OFFLINE TESTED|Reported offers and advisory risk are not verified competitor coverage or prediction|
|Profitability and ROI|OFFLINE TESTED|Contracted/estimated versus billed revenue; no invented historical denominators|
|Unified communications|OFFLINE TESTED|Independent approvals/suppression; no native live delivery authorized|
|SMS Slack and email|OFFLINE TESTED|Native Twilio/Telnyx/Slack/SendGrid/SMTP mock/local fixtures only; ambiguous acceptance quarantined|
|WordPress integrations|OFFLINE TESTED|Three installable plugins; no company website changes; public/private boundaries retained|
|FCC BDC Filing Center|OFFLINE TESTED|Internal validation only; Fabric license/current period engineering/certification and manual FCC acceptance required|
|System administration|OFFLINE TESTED|Actual VPN/MFA, TLS custody, server permissions and signing remain operator gates|
|Hardware and integration readiness|OFFLINE TESTED|Documentary catalog/config presence; never synthetic-to-live certification|
|Global company/time-zone first-run wizard|NOT IMPLEMENTED|No global organization/profile wizard is introduced. Existing channel/plugin branding, notification time zone, interactive administrator setup and host network/backup configuration are used in order; no duplicate settings store.|
