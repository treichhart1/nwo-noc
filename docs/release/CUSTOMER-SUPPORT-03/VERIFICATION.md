# Automatic customer verification

Verification uses existing locally synchronized `CustomerAccount`/`CustomerService` records. Native Powercode lookup remains **BLOCKED** pending authoritative API documentation; no Powercode endpoint, customer creation or billing operation is added.

## Website

The visitor supplies an account reference and registered phone/email through the existing origin/CSRF/Turnstile protected support flow. The public role only appends a capability-scoped opaque verification request. Every matched, unmatched, suppressed or incompatible record receives the same public acknowledgement. No account existence, customer ID or private service detail is returned.

The isolated support worker requires a fresh canonical source record, exact normalized registered contact and one unambiguous current service. Multiple-service accounts require staff review/selection using the existing administrator-assisted workflow; the software never guesses a service. No OTP is delivered to a replacement address supplied by a visitor.

Delivery uses existing native Twilio/Telnyx or SendGrid/authenticated SMTP transports and the canonical notification outbox. An email verification envelope is an explicitly constrained alternative to marketing/operational email preferences; it does **not** create a verified preference or subscribe a customer. Existing email bounce/complaint/unsubscribe suppression is enforced, as is SMS STOP across providers. Staff-assisted verification remains accessible when either channel is unavailable or suppressed.

Codes are random six-digit values, bound by a keyed digest to the session capability, expire in5minutes, permit at most5verification attempts and3issues, with a60-second resend cooldown. Codes are single use; resend does not reset attempts. The encrypted delivery is bound to the current code hash so a superseded queued code is not transmitted. Only the protected synthetic harness reads fixture codes, outside artifacts. Production APIs never return an automatically issued code.

## SMS

From the registered telephone, send `VERIFY <account-reference>` to the independently approved support number. The acknowledgement remains generic. If all authorization/contact/source checks pass, the code is sent only to the registered number. Reply with the code. Code bodies and protocol messages are not inserted in public conversation history and are redacted from the generic administrator SMS review response.

After verification, SMS and web use the same diagnostic and ticket engine. Common issue/follow-up classification is deterministic and bounded. Source association changes, stale records, missing measurements or opt-outs prevent unsafe delivery. Missing evidence is reported as unavailable, never as healthy service.

## Explicit cross-channel handoff

An already verified website session can request a one-use16-hex-digit handoff code. It expires in3minutes and is bound to that exact conversation. From the **currently registered telephone**, send `LINK <code>` to the approved support number. The worker checks signed sender/destination, current customer ownership, source freshness, session expiry, one-use challenge and absence of suppression before binding SMS to that conversation. A replacement phone cannot redeem it. Existing history is not automatically exposed merely because a sender has the same claimed account reference.

A shared conversation does not authorize broadcast: a website event does not automatically send an SMS. Replies use the authenticated origin channel. Provider switching, staff assignment or return to AI cannot restore consent.

## Escalation and staff control

`TICKET` requests a short-lived explicit confirmation challenge. `TICKET <challenge>` confirms creation in the canonical ticket queue, with a service advisory lock preventing duplicates across conversations. Priority defaults to normal; administrator-only escalation remains enforced. Confirmed outage evidence avoids unnecessary troubleshooting and never provides an invented restoration estimate.

Authorized assigned staff can take ownership, pause automation, preview/review an exact SMS, add private notes, review ticket status and return to bounded assistance. A per-conversation advisory lock serializes takeover with provider submission across the intent commit. Requests during a pending response remain FIFO durable conversation events, within the20-message session bound. Human-request/human-required state persists until staff review. Expired/closed capabilities cannot be revived by changing state alone.
