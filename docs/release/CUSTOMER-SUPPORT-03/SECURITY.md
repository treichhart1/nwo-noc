# Security, abuse prevention and operational boundaries

## Authorization boundaries

Public support uses its existing HttpOnly/SameSite capability, CSRF/origin controls, Turnstile or explicit isolated fixture, request budgets, bounded bodies and session lifetime. It has no direct customer, ticket, telemetry, support policy, binding, envelope or knowledge table access. Two new SECURITY DEFINER functions pin `search_path=pg_catalog`, qualify objects, validate bounded inputs, lock the owned session and revoke PUBLIC execution. New private endpoints retain administrator/operator/assigned-technician boundaries. Provider and callback credentials remain encrypted/write-only; SQL parameter logging is disabled on the application and support-worker engines.

Account claims and automatically delivered codes never reveal account existence. Registered contact/service checks occur privately; SMS binding additionally requires an authenticated provider event and exact owned destination. Handoffs and ticket challenges expire and are single use. A caller cannot select another customer/service in message JSON. The canonical customer, service, consent, notification and ticket records remain authoritative.

## Abuse and privacy controls

- Existing public IP/session/contact budgets, CAPTCHA/Turnstile and an accessible staff-assisted alternative.
- Same100-active-session admission lock/cap for web and SMS;30-minute sessions and20customer messages. SMS adds6inbound events/contact/minute and30/half-hour, plus the existing signed-gateway budget.
- Shared cross-provider STOP and customer suppression. START never silently restores consent. HELP ownership is explicitly configured to avoid duplicate provider/NOC acknowledgements.
- Administrator-authorized dedicated numbers, existing native registration/recipient allowlists, shared provider/global SMS frequency and spending caps, per-customer support caps and daily/monthly support limits. Unverified generic replies also need a signed inbound solicitation and approved recipient.
- Body/destination/OTP stored in encrypted support extensions; generic plans contain only a redacted placeholder. Message-content fingerprints are keyed, not an offline-brute-force hash of a six-digit code.
- No raw customer prompt, private diagnostic JSON or arbitrary tools at a model endpoint. Output is limited to approved variants; deterministic evidence and escalation remain authoritative.
- Retention redaction clears encrypted conversation/channel/source-message/delivery content after closure and linked-ticket review, while retaining audit/receipt/suppression evidence and canonical billing/customer records.

## Durable delivery and concurrency

Canonical `NotificationDelivery` and `NotificationAttempt` are reused. Existing mock/native SMS/email consumers exclude support envelopes to prevent competing delivery. The support consumer locks and persists intent before I/O, rechecks source/contact/configuration/suppression/limits/emergency controls and never fails over a support submission. A committed reservation is counted once, including during final recheck. SMTP Message-ID is stable per delivery; this is not a provider exactly-once guarantee.

An interrupted pending lease, network timeout or malformed acceptance becomes quarantine. Only a proven non-accepted rate limit is eligible for bounded retry. Signed status callbacks preserve provider evidence and prevent state regression. An operator review can keep quarantine or abandon without resend; it cannot assert external rejection. Late verified evidence is retained. Historical backup restoration needs separate external-provider reconciliation, not an automatic replay of an old queue.

Per-conversation advisory locks serialize staff takeover with provider I/O without holding the global notification transaction lock during remote calls. Conversation row locks preserve message counts/history across web, SMS and worker processing. Bounded SMS bursts remain FIFO events and do not clear a pending backlog prematurely. A separate provider lock limits concurrent support requests to1; a separate AI lock limits model calls to1. Diagnostic lookups use existing read-only records, not device scans or configuration writes.

No software can recall an already accepted or already-started provider request. Emergency disable is rechecked before each request; STOP is honored even while support is disabled. Actual VPN/MFA, HTTPS ingress, accurate clock synchronization, provider ownership/registration, sender/email-domain acceptance, key custody and operator review remain required.

## Test evidence policy

Automated tests use synthetic registered records, signed Twilio/Telnyx fixtures, mocked native HTTP, disposable PostgreSQL and local SMTP fixtures (including existing actual STARTTLS/TLS rejection tests). The actual browser harness uses compiled UI + real ASGI + restricted PostgreSQL role + support worker. It does not use response interception, replacement HTML or screenshot-only CSS. Runtime verification captures and keys are excluded from artifacts.

The strict monitoring18/60-round gates remain unchanged and gain bounded concurrent support load on the same durable PG instance. This does not waive qualified six-hour performance, hardware, provider or physical off-site recovery acceptance. Native security scans/SBOMs, all13 CI jobs, WordPress/FCC boundaries and independent VM recovery remain required; no scanner ignore or test assertion was weakened.

The runtime-role bootstrap now reapplies the support function ACLs after `pg_restore --no-privileges`: PUBLIC execution stays revoked, `noc_signup` receives only the capability functions if provisioned, and `noc_app` receives the verification function required by the private SMS worker. Recovery probes verify this boundary as the actual runtime role. The optional Compose example now matches installer-generated `/etc/nwo-noc/runtime.env` and `/etc/nwo-noc/keys` → `/run/nwo-noc-keys`; no private files are assumed at the obsolete example paths.
