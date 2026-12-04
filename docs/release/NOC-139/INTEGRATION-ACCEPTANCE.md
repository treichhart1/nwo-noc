# Synchronization and provider acceptance

Use existing Settings, Powercode and Communications administration; do not create a second gateway, queue or consent database. All native transports remain disabled until separate authorization. These procedures are NOT TESTED live.

## Powercode

Native compatibility remains BLOCKED. Supply installed-version official API documentation: endpoint paths, authentication, scopes, TLS identity, pagination, full/incremental completeness, stable customer/service/package IDs, service-state meanings, rate limits, timestamp semantics and source recurring-charge meaning. For writes, separately document idempotency, duplicate lookup, accepted IDs, partial/ambiguous outcomes and billing/activation side effects. Do not derive these from the synthetic export fixture.

Use NOC-130 configuration and synchronization/previews with synthetic fixtures first. Validate active/suspended/disconnected services, incomplete snapshots without deletion, multi-service associations, stable identifiers, local consent preservation, duplicate customer review, signup/cancellation history and impact targeting. Provisioning preview approval does not authorize native creation, billing or service activation. Do not invent a health URL or test credentials against a billing server. Exact native operations remain unavailable pending reviewed contracts.

## UISP

Operator supplies installed console version and sanitized NMS `/api-docs/` schema. Check existing read allowlist `/nms/api/v2.1/devices`, `/sites`, `/links`, `/sectors` against that schema, explicit approved HTTPS origin, trusted certificate, read-only token, timeouts and paging/units. CRM documentation does not certify NMS telemetry. Begin with synthetic read fixtures and empty/malformed/stale/permission/rate-limit responses. Existing sync timestamps may be simulated and are never hardware certification. Wave-specific fields remain unverified unless installed schema and sanitized responses establish them.

## Customer and internal providers

| Provider | Configuration evidence required | Acceptance and uncertainty |
|---|---|---|
| Twilio | Owned Account SID, encrypted API key/secret, approved Messaging Service or sender, separate callback Auth Token; registration/consent and recipient allowlist | Native signature + ownership validation, status/replay/STOP tests. API acceptance is not delivery; uncertain requests quarantined |
| Telnyx | Owned account/profile, encrypted API key, sender registration and Ed25519 callback public key | Timestamp/signature/message identity, consent/STOP and replay tests; no assumed Twilio status equivalence |
| Slack | Approved workspace/channels, least-privilege bot scopes or owned incoming webhook, encrypted token/URL; signing secret for optional interactions | HMAC timestamp/workspace/user-map checks; webhook cannot promise bot threading/identifiers. Unknown acceptance quarantined; no actual messages now |
| SendGrid | Owned verified sender/domain, approved API endpoint, encrypted key, ECDSA Event Webhook public key, suppression and test-recipient policy | Signed raw-body/timestamp events, replay/association checks, bounce/complaint/unsubscribe suppression. No real domain/deliverability certification |
| SMTP | Approved hostname/port, mandatory STARTTLS or implicit TLS, trusted certificate/hostname, authenticated sender/reply-to | Downgrade/certificate rejection and isolated authenticated SMTP fixture. Stable Message-ID and250 acceptance do not establish delivery/exactly-once; no invented bounce evidence |

Run existing NOC-126/127/132 transport tests with mocks/local synthetic SMTP only. Verify invalid credentials, safe429/Retry-After, timeout before/after possible acceptance, bounded retries, durable committed intent, concurrent claims, worker interruption, reconciliation/dead letter, independent approvals, shared channel-specific suppression, daily/monthly budgets and emergency disable. Never resend/fail over after ambiguous acceptance or missing callbacks. Switching provider cannot bypass consent/opt-out. Signup/cancellation must not depend on consent to marketing or SMS.

For future authorized live acceptance, obtain provider ownership, registration/domain verification, controlled test allowlists, public callback TLS/isolation and operator signoff independently for each provider/channel. Approval of WordPress publication does not authorize email/SMS/Slack. Private NOC API exposure is prohibited. Use the existing setup guides in NOC-126, NOC-127, NOC-128 and NOC-132 for exact field configuration. Store secrets through encrypted forms; no passwords/tokens in command arguments, worksheets or generic logs.

Record connection checks separately from actual submission/delivery evidence. A configuration row or last recorded timestamp can come from a fixture; the new readiness interface intentionally never converts it to a verified live result.
