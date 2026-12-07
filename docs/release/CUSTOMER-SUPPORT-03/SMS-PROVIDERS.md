# Dedicated support telephone numbers and provider acceptance

No live provider is enabled by this change. Do not purchase or activate a number as part of development. A separately authorized operator must supply existing approved numbers and provider registration evidence. Marketing remains outside the support purpose.

## Configure in order

1. Review the existing NOC-126 Twilio/Telnyx and NOC-132 email operator guides. Verify sender ownership, account/profile/service ownership, current provider rules, test recipients and pricing.
2. In existing SMS administration, configure the provider with its **notification** `sender`, `approved_senders`, account/service identifiers, exact HTTPS callback URL, encrypted credentials and callback verification key. Add the separately approved **support** number to `support_senders` and `approved_senders`. At most one dedicated support number per provider; it cannot equal the notification sender. Saving settings/credentials revokes provider authorization.
3. Twilio uses Account SID, API Key SID/secret for outbound API requests, Messaging Service SID, approved `From`, and the existing webhook Auth Token. API credentials are not the webhook Auth Token. Native endpoints remain fixed under `https://api.twilio.com`.
4. Telnyx uses its API key, organization identifier, Messaging Profile UUID, approved sending number and independently configured Ed25519 callback public key. Native endpoints remain fixed under `https://api.telnyx.com/v2`. Confirm required ownership fields against sanitized events from the approved account; an incompatible response remains blocked.
5. Deploy **only** the existing restricted callback ASGI gateway (`app.notifications.sms_gateway:app`) behind reviewed HTTPS ingress. Routes are `/callbacks/sms/twilio` and `/callbacks/sms/telnyx`. Never publish `/api/*` or the private NOC dashboard. Preserve body-size, time, rate, database-role and reverse-proxy restrictions. Do not alter production ingress in Codex.
6. In Customer Communications → Two-way customer support, configure the selected provider and dedicated number, automatic verification, replies, hours, approved public contact and usage limits. Review the exact revision and record an independent authorization reference. Each configuration/knowledge/credential revision revokes authorization.
7. Host support/worker flags, native transport/egress permissions, provider activation, registered recipients and support policy authorization are **independent**. A settings approval does not activate a host, provider, sender, paid AI model or recipient.
8. Conduct separately authorized allowlisted acceptance. Compare actual inbound/outbound identifiers, signatures, delivery callbacks, STOP/HELP behavior, timeouts and provider console evidence. Do not assume fixture success certifies an account, sender or carrier.

Credentials are write-only in existing encrypted vault controls. Never paste passwords/tokens into shell arguments, issue bodies, screenshots or generic logs. Do not rotate identity/encryption keys without the existing reviewed migration/recovery procedure: suppression HMACs and encrypted history must remain recoverable.

## Provider compatibility and evidence

| Contract | Offline evidence | Remaining acceptance |
|---|---|---|
| Twilio classic `X-Twilio-Signature` | Existing complete-parameter HMAC-SHA1 verifier and signed synthetic inbound fixtures; account/service/sender ownership | Exact external URL/proxy behavior, account mode, registered number, real callbacks |
| Twilio shared-key/SHA256 webhook mode | Explicitly rejected; no insecure fallback | Separate documented adapter review if this mode is required |
| Telnyx Ed25519 | Verify exact timestamp bytes + `|` + raw request body, ±300s; organization/profile/number checks | Real account schemas, current timestamp behavior on retries, trusted public key and clock |
| Outbound SMS/status | Existing native transports and normalized monotonic callbacks, provider/message/contact identity, orphan callback association | Carrier acceptance, deliverability, provider-reported charges and actual recipient eligibility |
| STOP | Existing gateway immediately records shared suppression, including when support/native delivery is disabled | Actual carrier/provider opt-out behavior and legal review |
| START | Recorded for separate consent review; never restores consent automatically | Independently verified consent evidence |
| HELP | Default `provider_managed`: record for review and avoid a second NOC reply. `noc_reviewed` permits the explicitly approved company help response | Verify actual provider auto-response configuration before selecting NOC ownership; no duplicate acknowledgements |

Twilio classic signatures have **no authenticated timestamp**. Persistent Message SID/event deduplication prevents replay of previously recorded events; it cannot prove the age of a never-before-seen correctly signed classic request. Expiring single-use OTP/handoff/ticket challenges, ownership checks and limits protect subsequent privileged steps. Do not describe this as a timestamp replay window. Telnyx timestamp checks and immutable event IDs are separate controls, not assumed identical retry guarantees.

Signed traffic to an approved notification number does not automatically enter support. Only the current dedicated support destination is routed to the support engine. Unknown senders receive no account confirmation; any permitted reply is generic, independently allowlisted and budgeted. Account-specific diagnostics require verification.

## Registration and compliance

An operator must review current applicable A2P10DLC brand/campaign registration for US long-code traffic, applicable toll-free verification, sender ownership, consent, STOP/HELP rules, transactional support use, permitted content and provider restrictions. Neither the software nor synthetic tests establish legal, carrier or provider approval. Do not hardcode old fees/prices. Use reviewed current per-segment estimates and daily/monthly caps; actual billed costs remain unavailable unless supplied by verified provider evidence.

Official source inventory: `SDK-REFERENCES.json` pins public vendor SDK/documentation commits and content checksums. Direct documentation portals remained inaccessible through the workspace proxy (`DOCUMENTATION-ACCESS.json`); no TLS bypass was used. Existing NOC-126 contracts were reused, with additional acquisition of current official Twilio validation, Telnyx webhook/message resources and strict synthetic acceptance. Current portal/account/registration review remains an operator requirement.

## Failure, disable and recovery

Emergency shutdown increments/revokes the support policy; existing notification emergency controls are also checked. STOP continues to be recorded. There can be a bounded already-started provider request that cannot be recalled. Never promise cancellation of an accepted SMS.

Only explicitly non-accepted provider rate limits receive bounded retries. Timeout, malformed response or process death after committed intent becomes `reconciliation_required`. No support provider/channel failover occurs. Staff may record a review and retain quarantine or abandon without resending; this does not turn an operator note into provider rejection evidence. Existing verified callbacks can supply later evidence. Uncertain submissions must be checked against the authorized provider account before any new manually reviewed communication; do not manufacture a second send.

After restoring an older backup, keep all native delivery/AI and egress disabled and reconcile possible external acceptance after the backup timestamp before resuming queues. A database restore cannot roll back an SMS already accepted by a provider.
