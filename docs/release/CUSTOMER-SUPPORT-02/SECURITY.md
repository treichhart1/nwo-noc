# Security and diagnostic inventory

## Trust boundaries

Public ASGI exposes only `/public/support/*` plus existing public application routes. It has execute-only capability functions, bounded budget tables and no private customer/monitoring/ticket table grants. Session secrets are random, scoped HMACs persist, and HttpOnly cookies never enter URLs or browser local storage. All mutations require matching approved Origin and signed CSRF cookie/header. UUID request keys plus exact-message HMACs distinguish safe retry from changed-content replay. Public error bodies do not echo submitted contacts, codes, SQL, model output or keys.

SECURITY DEFINER functions have fixed pg_catalog search paths, explicit public-qualified relations, no dynamic SQL and revoked PUBLIC execution. Verification attempts commit on rejection. Session expiry, message-count bounds, per-conversation pending serialization and service-level ticket locks protect concurrent/restarted processing. Corrupt encrypted requests are quarantined with generic audit evidence. Database failures retain committed pending requests. No model or equipment write can be invoked by a visitor.

The native local model receives only allowed enum/check IDs. Its output must preserve that exact set and cannot publish free-form prose. Human takeover bypasses model execution. The optional support worker is separate from monitoring, has one DB connection and bounded statements/CPU/memory. Real model headroom remains operator acceptance, not a synthetic claim.

## Diagnostic capability inventory

|Capability|Contract|Limits/public behavior|
|---|---|---|
|Customer/service identity and status|Existing CustomerAccount/CustomerService|Registered-channel staff attestation and fresh local source required; no native Powercode call|
|Assigned tower/AP/CPE|Verified canonical service mapping and Device parent|Private IDs only; inventory status alone is not availability|
|Device reachability|Existing monitor status/check timestamp|Read-only evidence; no ping/scan/device request|
|Signal, latency, loss|Latest typed telemetry and ten bounded historical samples|Five-minute freshness; missing/nonfinite readings unavailable|
|SNR|Existing accepted RF vectors|Private numeric evidence only when supported; never guessed|
|Tower health|TowerCurrent assessed timestamp/state|Fresh/stale explicitly identified|
|Backhaul|Existing NetworkLink and Down Detector link state|Unknown without fresh stored evidence|
|Known outages|Fresh IncidentCustomer association and active confirmed OutageEpisode|Customer-safe association only, no topology/customer identities/ETA|
|Maintenance|Existing reviewed maintenance window/site association|No invented cause or restoration promise|
|Other affected services|Canonical incident association count|Private aggregate only; no other customer details|
|Billing|Staff routing only|No balances, fees, payments, package changes or disconnections|

## Acceptance and remaining controls

Tests use synthetic records and isolated PostgreSQL roles. Require positive and negative capability/RBAC/CSRF/CAPTCHA/expiry/replay/concurrency/rollback checks, actual browser screenshots, schema checks and the unchanged thirteen-job release workflow. Preserve the NOC140A six-hour failure and all original durable monitoring gates. All native integrations remain disabled. Vendor-native findings, licensing, production signing, actual VPN/MFA, scanner definitions, physical off-site recovery and real provider/hardware acceptance remain unresolved operator requirements.

The operator's activity summary covers only the visible paginated scope (assigned conversations for technicians); it is not a global abuse total. Private audit metadata and rate-budget counters remain separate from message bodies. Planner outcomes are explicitly labeled in conversation detail. Escalation preserves structured customer answers and a deterministic summary; reported troubleshooting steps are not presented as independently verified device actions.

Final boundary regression: the new0040 function uses `IS DISTINCT FROM` for the stored-code comparison. SQL NULL must reject verification even if a compromised restricted gateway directly calls the function; HTTP/Pydantic validation alone is not the database boundary. A real PostgreSQL regression verifies NULL rejection, unchanged unverified state and subsequent redemption of the correct code. Existing migrations0001–0039 are unchanged. Diagnostics include both canonical A/Z network-link endpoints and explicitly label stale/missing device/AP check timestamps. The final focused suite passed49 tests (17.23s); historical47/48-test checkpoints remain recorded.
