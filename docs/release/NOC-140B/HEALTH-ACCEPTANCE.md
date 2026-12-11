# Customer health and LibreQoS acceptance

Canonical account/service records, existing monitoring alerts/OutageEpisodes/IncidentCustomer impact analysis and existing support tickets remain authoritative. No duplicate customer store, queue, incident system or collector was added. Snapshot totals exclude deleted records, include every active service even when unmapped/unknown and count active accounts distinctly. Health summary performs two set-based SELECTs; paginated fleet+bulk evidence twoSELECTs. Missing or future canonical synchronization prevents positive correlation.

|Scenario|Executed evidence|Disposition|
|---|---|---|
|Fresh recorded device up|Named observed-up, not end-to-end certification|PASS offline|
|Offline device|Explicit equipment-offline state and attention filter|PASS offline|
|RF degradation / recurring interruptions / recovery|Existing active alert and episode evidence; clearing returns observed-up|PASS offline|
|Missing/stale/future telemetry|Unknown; no positive health claim|PASS offline|
|Shared confirmed outage|Recent canonical confirmed association under active confirmed episode|PASS offline|
|Redundant/unknown/probable impact classification|Never promoted to confirmed customer outage|PASS offline consumer contract; hardware topology remains untested|
|Multiple services / suspended service / deleted account|Active denominators and distinct account totals reconcile|PASS offline|
|Existing canonical ticket|Reuse reference; preview creates no duplicate|PASS offline|
|500/1000/2500 canonical mappings|Reconciled counts and50-row page,4SELECTs combined|PASS isolated capacity, not combined workload|
|Actual end-to-end customer service availability|No real customer/equipment access|NOT TESTED|

Measured summary+page times500/1000/2500:0.106857/0.055191/0.063752seconds in the retained local run; preparation excluded and no production sizing certification implied. Full native/health PostgreSQL suite75passed; new integration suite18passed after capacity expansion. See compressed complete test logs. Subsequent complete CI evidence supersedes no historical failure.

## LibreQoS contract remains unchanged

Official source pinned in [LIBREQOS-SOURCES.json](../CUSTOMER-HEALTH-01/LIBREQOS-SOURCES.json): LibreQoS v3.0.10 (`265d26c2d29f287da64ef08e318254006f40c7af`),lqos_api0.2.0. Only GET `/api/v3/version`, `/api/v3/shaped_devices`, `/api/v3/all_circuits_combined`, `/api/v3/queue_stats_total` are allowlisted. No configuration/reload/shaping/provisioning operation is permitted. TLS, approved origins, encrypted credentials, bounded timeout/retry and version/schema/circuit-cap rejection remain enforced.

Existing acceptance covers multiple independently attributed shapers, explicit stable inventory-digest approval, IPv4/IPv6 candidates, ambiguous associations, changed ownership, stale/future data, authentication/permission/server failure, rollback/restart, duplicate claims, real roles and write-only secrets.500/1000/2500 circuit fixtures each use exactly four HTTP requests; no per-customer dashboard polling. Configuration caps are enforced before any provider request and cannot be reduced below existing bindings. Fixture capacity does not establish a real dataplane licensing entitlement.

Supported evidence: observed directional throughput, configured limits, RTT median, provider retransmission/packet observations, derived utilization, provider QoO where supplied. Idle is not offline; throughput is not a speed test or queued demand. Global drops/ECN remain server-only. Per-customer queue delay/backlog/drops/ECN,parent utilization and unsupported versions remain explicitly unavailable. Real server/version/entitlement validation requires separate operator acceptance. Customer support consumes freshness-checked, redacted evidence and cannot modify policies.

Existing GUI gallery and final candidate `nwo-noc-customer-health-preview` contain actual application screenshots, not mocked DOM. Complete42-view regression/gallery remains a separate existing CI artifact. Screenshot fixtures use synthetic regional POPs and account records; none are production customer data.

Fresh RF rule evidence no longer depends on a separate legacy reachability poll. Enabled,error-free durable jobs with current valid sample/success timestamps provide `telemetry_observed`; this does not establish device reachability or healthy service. Legacy status stays unavailable. Unknown,disabled,failed,future/stale or wrong-site associations are not promoted. Both newly demonstrated integration failures and corrected PostgreSQL assertions are retained. This reuses canonical MonitoringJob state; no new polling engine or raw-history scan is introduced.

The active-customer denominator is distinct undeleted canonical accounts with at least one active undeleted service. It is not a verified native billing-account status or a claim that an incomplete Powercode import contains every real subscriber. Reconcile source import totals separately before operational acceptance.
