# Support operator guide

## Controlled configuration

Use only separately authorized isolated staging and synthetic records. Retain the existing private dashboard, restricted signup gateway role, HTTPS ingress, Turnstile and encrypted signup key procedures. Apply the complete migration chain through0040. Never grant the public role access to customer, service, telemetry, ticket, conversation or event tables; apply the reviewed execute-only function grants in `examples/signup/public-role.sql`.

Configuration defaults are disabled:

```dotenv
CUSTOMER_SUPPORT_ENABLED=false
CUSTOMER_SUPPORT_WORKER_ENABLED=false
CUSTOMER_SUPPORT_AI_ENABLED=false
CUSTOMER_SUPPORT_AI_PROVIDER=disabled
CUSTOMER_SUPPORT_AI_MODEL=operator-provisioned-model
CUSTOMER_SUPPORT_AI_DAILY_CALLS=100
CUSTOMER_SUPPORT_SOURCE_MAX_AGE_SECONDS=86400
CUSTOMER_SUPPORT_REQUEST_LIMIT=20
```

The public gateway, private application and support worker require the same existing `SIGNUP_PII_KEY_FILE`, mounted read-only at an absolute non-symlink path with private ownership/permissions. Never put keys, passwords, tokens or conversation bodies in shell arguments or logs. Missing keys fail closed. Use existing encrypted backup/key-custody procedures.

The optional `examples/signup/support-worker.compose.yml` requires an independently reviewed immutable backend image and existing internal database network. Inspect that network's `Internal` property before attaching it. Provision only after reviewing the actual environment-file and secret mount paths. Its0.25CPU/256MiB/one-connection limits are separate from unchanged monitoring resources. It starts only with profile `support`; no installer automatically starts it. Do not enable it on a production host from this milestone.

## Identity and customer lookup

A visitor supplies an account reference and registered US phone or email. All syntactically valid claims receive the same generic response; no public account search exists. A private administrator reviews the claim against the synchronized canonical record, selects the correct service belonging to that account, independently confirms the registered delivery channel, then issues a five-minute code. Read the code only through the reviewed registered contact; never deliver it to an unverified caller-supplied replacement address. The code is returned once to the administrator, stored as a scoped HMAC, never logged, and redeemed once. Three issuance attempts/session and five verification attempts limit abuse. Public support does not require SMS marketing consent.

Automatic OTP transmission is not implemented or authorized. Accessible alternatives are staff-assisted verification through the office and the existing unverified callback form. An unverified callback is a request for review, not account verification or a service change. New conversations require a fresh CAPTCHA/nonce; resume a valid session through its existing cookie.

Powercode native compatibility remains BLOCKED without authoritative API/authentication/field documentation. This feature reads local canonical synchronized records only. It does not create customers, activate service, change billing or require a new Powercode gateway.

## Guidance and diagnostics

Ask scope questions before customer-side checks. Use approved, non-disruptive indoor observations. Do not ask customers to reboot radios, change settings, expose credentials or disconnect safety equipment. Confirmed incident evidence can explain the selected service's association without publishing private tower names, addresses, IDs, customer counts or restoration estimates. No fresh evidence means unknown/stale, never operational by inference.

Review the diagnostic inventory before promising any capability. Mapping must be verified. Canonical account/service source data must be fresh. The worker refreshes bounded snapshots; the public presenter independently expires old snapshots. Conversation messages carry timestamps so historical guidance is distinguishable from current evidence.

## AI provider configuration

The shared provider protocol reuses the existing RF explanation boundary. Supported native option is the existing loopback-only Ollama structured-plan adapter; `disabled` is the default. Provision an approved local model manually in the worker's network namespace, with separately constrained model CPU/memory. No model is downloaded automatically. Do not expose Ollama publicly or weaken endpoint/TLS/egress controls. There are no cloud-provider adapters or cloud API credentials in this milestone.

After separate model/resource/security review, set provider/model and explicitly enable AI. The model receives only a generic rule and allowed check IDs, never free-form visitor input or customer/topology data. Its strict response may reorder those IDs; unsupported responses/timeouts use approved deterministic guidance. Requests have bounded timeout/output and a global atomic daily reservation. No external paid-provider billing is supported; spending/cost information must remain unavailable rather than invented. A future paid adapter requires reviewed pricing, atomic cost reservations and independent activation.

Emergency stop: stop the separately configured support worker, disable the support/AI settings and restart only the affected approved containers. Do not change monitoring settings, firewall, equipment or customer service state. Staff takeover suppresses AI for that conversation.

## Tickets, human review and SMS boundary

The customer must explicitly confirm ticket creation. The existing ticket queue records the canonical customer/service relationship, available diagnostics, transcript and normal priority. Concurrent sessions for the same service reuse an open ticket. Staff can assign/take over, record replies, review status/priority with a reason, and close/revoke conversations. Closing a conversation does not silently close its canonical ticket. Technicians are assignment-scoped; high priority and identity issuance are never automatically authorized.

The conversation request contract and idempotent event IDs are channel-independent foundations. Future Twilio/Telnyx inbound normalization must validate native signatures/account ownership/replay and canonical identity, then reuse this engine and existing notification outbox/consent controls. No SMS route, sender, delivery worker or consent bypass is activated here.

## Retention, backup and recovery

Set an operator-approved retention/legal-hold policy. Administrators can explicitly redact a closed conversation and closed linked ticket; active cases cannot be redacted through this endpoint. Audit metadata remains, while selected encrypted content/keys are cleared. Review other linked conversations and legal obligations separately; no broad automatic deletion runs. Preserve existing customer/service status history.

Use the existing age-encrypted PostgreSQL/config/document/key backup and second-host recovery runbooks. New tables are included by the existing full-database backup. Support sentinel probes validate ciphertext decryption, verification state, transcript, ticket and canonical foreign-key relationships after recovery. This does not establish physical off-site recovery or actual operational key custody.

Migration0040 adds state; do not downgrade an installation containing conversations. Recover through reviewed backups into a separate disposable destination first. Never silently restore over newer data or delete existing databases.
