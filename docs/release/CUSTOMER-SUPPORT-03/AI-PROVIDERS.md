# Restricted AI support configuration

All AI providers are disabled by default. No AI server or paid account is needed for acceptance. The existing deterministic diagnostics, evidence freshness, approved troubleshooting and ticket authorization remain authoritative.

The language adapter receives **only** a bounded list of administrator-approved public response variants for the deterministic guidance class. It never receives raw customer messages, account identifiers, addresses, credentials, topology or private monitoring JSON. Customer follow-up context is handled by the canonical conversation engine. The model returns a strict approved response ID, not arbitrary prose or a tool call. Unknown IDs, extra keys, malformed responses, external actions and unsafe output are rejected. This intentionally limits conversational variety; it is not an open-ended autonomous support agent.

## Local model

The approved adapter uses the documented Ollama `/api/chat` contract at the fixed private service `http://ollama:11434`. Operators provision an approved model and isolated internal network, not an arbitrary user-supplied URL. No external HTTP fallback or discovery exists. Requests disable streaming, bound context/prediction, impose3-second request/1-second connect timeouts and an8KiB response bound. A slow/unavailable model falls back to deterministic guidance. A separately authorized host must enable `CUSTOMER_SUPPORT_AI_ENABLED`; the optional support Compose example keeps this false. Do not expose Ollama publicly.

## Optional cloud adapter

OpenAI Responses uses fixed `https://api.openai.com/v1/responses`, certificate verification, no redirects/environment proxy credential forwarding, no tools, strict JSON schema, `store:false` and a bounded output. Store its API key only through the write-only encrypted support credential control. Both `CUSTOMER_SUPPORT_AI_ENABLED` and independent `CUSTOMER_SUPPORT_CLOUD_AI_APPROVED` host authorization are required, in addition to current administrator-reviewed support settings. Current model availability, account terms, data handling, pricing and provider behavior require separate authorized acceptance. No live account was accessed.

Official source commits/checksums are in `SDK-REFERENCES.json`; direct portal access limitations are retained. No model performance or deliverability claim is inferred from fixtures.

## Approved knowledge and budgets

Add an immutable reviewed company knowledge revision in Customer Communications. Approved response classes are scope, wired comparison, indoor-router lights, human review, billing routing and reported resolution. The validator rejects private addresses/contact details, commands, unsafe resources and unsupported operational claims. Human review must also confirm the content is appropriate to its class. Knowledge changes revoke policy authorization.

Confirmed outage, maintenance and stale-data authority are not overridden by a model. Requests for a person or explicit ticket confirmation do not invoke the model. Human takeover and pending human review pause automation until staff explicitly return it. There are no provider tools, network commands, router reboots, billing actions or predicted restoration times.

Configure daily call cap, a reviewed maximum estimated cost per call and a daily estimated spending budget. Unknown pricing blocks AI use. A reservation is committed on one independent bounded database connection **before** model I/O and is not undone by a later conversation rollback. A separate global advisory lock limits model concurrency to1. Provider concurrency is independently1; the support worker has pool1, bounded statements/locks,0.25CPU and256MiB in the supplied optional Compose profile. The extra short-lived reservation connection is documented separately from that pool. No model runs in the monitoring scheduler.

Estimated budgets are not actual provider invoices. Actual billed AI cost remains unavailable; account-level provider limits and reviewed model/token pricing are operator requirements. No customer-open tracking or surveillance is added.

`CUSTOMER_SUPPORT_DELIVERY_FIXTURE` is false by default. When explicitly enabled in offline/staging/synthetic acceptance, only injected mock HTTP/SMTP transports and the approved language-selection fixture are permitted. Missing fixture transports fail closed rather than falling through to real email/SMS. Simulated envelopes cannot be promoted to native delivery.
