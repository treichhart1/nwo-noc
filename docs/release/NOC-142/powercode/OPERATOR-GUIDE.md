# Installed Powercode read-only integration

This increment targets the supplied **Powercode UAPI V26.12.18 / OpenAPI 3.0.3** contract. It is not authorization to contact the billing server, activate a provider, provision accounts, change billing or deploy to VM106. The accepted baseline remains e0176a85dbdbf9250f633b24792953e9c1515ca8 until final-source acceptance is recorded separately. Existing full-platform production NO-GO gates remain.

## Contract and authority

The complete supplied export is 1,036,963 bytes, SHA256 `032243f42be441c9dcc97517694c743c4cd2c30776175550b4ee9c9e6d5d3d68`. Its title is Powercode UAPI; it contains 160 paths and 270 operations: 113 GET, 71 POST, 42 DELETE, 31 PUT and 13 PATCH. It declares no component response schemas and mostly describes successful Response values generically as objects. The installed direct-list/nested envelopes below come from the owner's observations and are retained alongside that documentation rather than rewritten as vendor schemas.

No license grant appears in the export metadata. The original remains outside Git and CI artifacts. CONTRACT.json contains derived metadata/operation inventory; development fixtures contain fictional records only. Redistribution permission for the original remains unverified.

The generic security description says API-key username/blank password and also documents administrative Basic authentication and `_key` query authentication. The installed Version 2 behavior verified by the owner is instead:

`Authorization: Basic BASE64(API_KEY alone)`

No colon is appended. The owner reported HTTP401 for the key-plus-colon form and HTTP200/Success=true for key-only encoding. The adapter implements this profile explicitly, does not use generic BasicAuth, and rejects query credentials and administrator-password alternatives. No live authentication was performed during development.

## Closed operation inventory

| GET operation | Parameters used | Installed response |
|---|---|---|
| /uapi/customer/byStatus | status=Active | Response direct list |
| /uapi/customer/customers | status=Active | Response.customers |
| /uapi/customer/equipment/equipment | customerID=positive ID | Response direct list |
| /uapi/equipment/equipments | none | Response.equipment |
| /uapi/network/sites | none | Response.sites |
| /uapi/tickets/tickets | explicit page/pageSize, TicketID ASC, optional updatedSince | Response.tickets/totalCount/page/pageSize |

All other GET operations and every external POST/PUT/PATCH/DELETE are denied. In particular, the customer-equipment path also has destructive vendor methods; sharing its path does not authorize them. Native account provisioning, service activation/cancellation and ticket mutations remain disabled.

Ticket pages start at1 and request100 rows, the documented maximum. The local initial limit is10 pages per pass. Two bounded passes must agree on minimized content and IDs; only the documented changing IdleTime counter is excluded from stability comparison. Changing totals, incomplete pages, duplicates and invalid ordering fail rather than publishing a partial success. This is a consistency check, not a claim that the vendor supplies a transactional snapshot.

Incremental timestamps are inclusive, server-local and have no timezone suffix. Configure the actual Powercode IANA timezone. Cursors advance only from parsed provider LastActivity values with a120second overlap, never merely from the NOC clock. Unknown formats, ambiguous/nonexistent DST times and future/skewed provider timestamps do not advance the cursor. Full periodic reconciliation remains necessary. The actual installed timezone and timestamp examples still require operator confirmation.

## Connection preparation

Use the existing private Customer Impact / Powercode workspace. The installed-profile section configures the origin, explicitly approved private backend address, server timezone, polling intervals and reviewed units/status mappings. The existing credential form stores a new raw API key encrypted and never returns it.

The owner's actual origin, private backend address and AI NOC source address are kept in private records, not in this repository. Example values: origin `https://billing.example.com:444`, backend `203.0.113.41`, source `203.0.113.10`, paths under `/uapi/`. Enter the origin without `/uapi/`; paths are fixed in code. Authelia/public ingress is unchanged.

The transport connects to the exact independently allowlisted private IP, preserves the DNS hostname for Host/SNI/certificate validation, requires certificate verification/TLS1.2+, and rejects redirects, literal-IP HTTPS identities, link-local/loopback/metadata destinations, wildcard origins and unapproved parameters. There is no DNS fallback or certificate bypass.

Server-controlled settings, disabled by default:

- POWERCODE_NATIVE_ENABLED=false
- POWERCODE_ALLOWED_ORIGINS: exact independently approved origins
- POWERCODE_ALLOWED_ADDRESSES: exact independently approved backend IPs
- CUSTOMER_PII_ENCRYPTION_ENABLED: required before native imports
- Existing INTEGRATIONS_ADMIN_APPROVED and offline/stop-latch controls

Saving GUI configuration does not grant host egress. Only the signed host authorization described at the end of this page can. The optional worker template is not a signed production activation grant. Do not hand-edit policy guards, connect the internal installation network externally or bypass the existing host authorization workflow. Actual VM106 acceptance still needs separate review and approval.

## Canonical privacy migration

Migration0048_customer_private_fields is additive. Original0001–0047 must remain byte-identical. It expands canonical name/phone/email/address storage for ciphertext, adds keyed email/SMS lookup indexes, extends the existing connection and adds a private encrypted source-evidence cache. It does not create another customer, ticket or notification system.

Migration `0049_pushover_notifications` follows it. It only adds the Pushover provider, message and receipt tables; `0001`–`0048` are unchanged.

Canonical private fields use authenticated AES-SIV with field-separated keys derived from the existing private notification-vault key. Equality is deliberately visible within a field to preserve exact phone comparisons/deduplication; this is not full-volume encryption. Email lookup uses a keyed index. SMS lookup uses the existing independently keyed callback identity, not an unkeyed phone hash. Source records/ticket content use existing per-record envelope encryption and the existing signup private key. Observation approval digests are keyed. Generic logs/AI/public gateways receive no raw exports or ticket text.

Before enabling native ingestion, quiesce integrations/communications, take the existing encrypted backup with all keys under independent custody, keep offline mode enabled, enable canonical private-field encryption through the reviewed deployment configuration, and run the workspace's bounded offline backfill. Each call handles at most1000 records and reports remaining legacy/index records. Native ingestion refuses a missing key, disabled encryption or incomplete conversion. Keep notifications, SMS and email workers stopped during maintenance.

**Returning offline does not mean turning encryption off.** Preserve the encryption setting and keys through restart, upgrade and restoration. Attempts to rewrite migrated private fields as plaintext fail closed. The existing core read-only worker preserves this non-activation setting while disabling unrelated provider/job flags.

The existing one-way SMS opt-out capability has an additive three-argument overload carrying the keyed phone identity. Verified STOP/provider opt-outs still update encrypted canonical accounts, durable suppressions and queued deliveries atomically. The legacy overload remains for old snapshots. The optional gateway-role script grants only the same one-way capability, not customer/credential reads or consent restoration. Restore/bootstrap reapplies both function ACLs after no-privileges restoration. Do not run mixed old/new workers after conversion.

## Synchronization and review

An Active-only response is **never** fed into full-export tombstone reconciliation. Native imports use stable source UUID plus vendor customer/assignment IDs. Directory duplicate IDs are reconciled without counting repeated rows as subscribers; conflicting variants and mismatched ID sets enter review. Missing records remain stored and become unobserved/unknown; they are not deleted, suspended or archived.

Directory-only rows remain encrypted source evidence with missing-account review status; they do not create accounts. Existing canonical customers with matching contacts require explicit administrator association. Existing imported services also require reviewed assignment links; the integration must not create a second service merely because a legacy external ID has a different format. CSV fallback remains available for unowned records and cannot tombstone or overwrite native-owned associations.

The directory address is account-level evidence, not a verified installation location for every service. It stays in encrypted source evidence. New services have no inferred address; independently reviewed existing service addresses survive synchronization. Multiple services may belong to different premises, and untyped nested addresses must not be guessed.

Internet assignment identity is its ID, not the package ServiceID. Vendor spellings Discription and Quanity remain in the adapter. Quantity is not multiplied into invented subscriber connections. Referral discounts/VoIP and unverified monthly items remain source evidence, not fabricated internet services. Unknown BillingStatus values remain unknown until an administrator reviews their local mapping. Powercode remains authoritative; local status mapping never changes the actual account or service.

Account membership is obtained from the documented Active query and reconciled against the observed Active directory. The account's raw Status representation is retained without guessing numeric meanings. Conflicting source rows and non-internet billing items cannot be made valid internet assignments merely by approving an association. An existing customer association cannot be moved with a one-field edit; a separately reviewed reassociation migration must preserve customer, service and ticket history.

Equipment/site IDs, IPs, MACs, missing parents, cycles, duplicate addresses and unreferenced sites are reviewed independently. A source site is not automatically an active tower. IP/MAC/name similarity never authorizes a canonical association. Use the existing reviewed tower/device/sector mapping workflow; unverified accessPoint/backhaul/address relationship lists are not interpreted by guessing their members.

External tickets remain encrypted source observations with keyed source/kind/row binding checked on each private read. They may be linked to an existing canonical ticket after customer verification; synchronization never changes that ticket's priority/status/lifecycle. Administrator classifications are separate from vendor fields and are invalidated when relevant ticket content/customer changes. Raw imported text is untrusted and is never an instruction or general AI prompt.

## Speeds and health

The supplied service-write descriptions explicitly identify MaxIn/download, MaxOut/upload and burst/slow rates in kbps. Advertised write fields are described in Mbps, while observed read values such as25000.000 appear consistent with kbps. Therefore advertised read normalization requires a **separate** reviewed unit choice. Null is never zero. TechnologyType0/70 and RateMultiplier are preserved without speculative effective-policy/FCC inference.

Keep separate: raw values, configured sustained package limits, advertised limits, bursts, equipment overrides, LibreQoS shaping limits and measured throughput. Package-to-shaper differences are observed configuration-value differences requiring review; unknown equipment overrides mean effective policy is not established. Idle/low traffic is not a failed speed test or an outage.

Existing Customer Health profiles reuse canonical service mappings, current UISP/MikroTik/network evidence and retained LibreQoS history. Native source observations must form a coherent current customer/assignment pair; missing/conflicting/stale source records remain unknown. Support receives only safe advisory booleans, never ticket descriptions, private IPs, credentials or traffic details. Fixture evidence cannot authorize proactive customer communications. All consent, suppression, A2P, quiet-hour, fingerprint, budget and human-review gates remain.

Changing reviewed units, status mappings or server timezone invalidates the current source interpretation until a fresh inventory synchronization. The last successful snapshot remains retained for review, not silently treated as current. Timezone changes reset the incremental ticket cursor so the next ticket collection is a bounded full read. A manual association approval cannot bypass this refresh requirement. Credential rotation and emergency disable serialize their revision updates while still revoking in-flight reads before commit.

Operator-reviewed recent complaint classifications can be correlated with current performance findings. This is correlation, not proof of fault or customer sentiment. Unparseable dates remain unavailable. Retained external ticket counts include all statuses and are not the canonical open-ticket queue.

## Scheduling and reliability

The optional powercode-readonly one-shot worker follows the existing isolated optional-worker pattern:0.25CPU/256MiB/64PIDs, two bounded DB connections, no published ports and read-only key/spool mounts. It does not run with the monitoring scheduler or on dashboard refresh.

Defaults: full bulk inventory/services every30minutes; tickets every5minutes in a separate atomic operation; one oldest customer-equipment reconciliation on other timer ticks. Full interval is review-configurable15minutes–24hours, ticket interval5–60minutes. At one customer per minute,429 initial equipment associations take several hours; authorized on-demand refresh is bounded to one reviewed customer. These are operational scheduling limits, not measured production capacity or guaranteed freshness.

A native reader permits32 logical requests, at most50 by explicit local configuration, one concurrent request,2 retries for transient failures,2MB wire/decompressed JSON per response and a30second network budget. Authentication failures are not retried within a request; automatic polling suspends until credential rotation. Contract/shape failures and five repeated transient failures pause the affected operation for administrator review while independent inventory/ticket operations can continue after backoff. Configuration/key review resets these operation holds. Backoff, transaction advisory locks and per-request/final authority checks prevent overlapping runs and revoke in-flight work before commit. HTTP200/Success=false, nested errors, malformed JSON and response limits fail safely. The last successful snapshot is retained. No integration error becomes a customer outage.

Per-endpoint HTTP envelope acceptance is distinct from final snapshot reconciliation. Review the overall last failure as well as endpoint timestamps. Large actual byStatus responses may exceed the fixed budget; actual authorized size/latency acceptance is still required. Do not increase limits or invent projection/pagination parameters to hide that failure.

## Upgrade, rollback and recovery

Use the existing verified installer/upgrade/backup tools; do not rebuild VM106, reinstall Docker or create another customer import stack. Run migrations before the new application. No schema downgrade or ciphertext truncation is supported. Before conversion, image rollback remains subject to the existing supported matrix; after conversion, restore the matching complete database/configuration/key backup and matching application rather than pointing an old image at ciphertext it cannot read.

Back up canonical ciphertext, source identities, observations/review links, credential ciphertext, service status history, support conversations/outbox and FCC snapshots using the existing encrypted workflow. Preserve notification, signup, SMS callback and other existing keys independently of the backup encryption key. A database dump alone cannot recover these values. Disposable second-host CI restoration is not physical off-site recovery or proof of independent custody.

Latest source-evidence cache entries are not billing records and do not supersede Powercode retention policy. Licensed data retention/deletion, storage encryption, off-site custody and production authorization still require operator security/legal review. Native stale/inactive source records are not silently purged to manufacture reconciliation or performance results.

## Exact remaining operator evidence

No credentials or real customer records are needed for development. Before eventual live acceptance, confirm:

1. Installed server's IANA timezone, clock synchronization and sanitized Created/LastActivity formats.
2. Sanitized nonempty contacts/phones/address/accessPoint/backhaul/equipmentStatus shapes and relationship IDs; the export has no useful response schemas for them.
3. Actual BillingStatus values/semantics, advertised read units, equipment override units/null/inheritance and multiplier semantics before effective-policy comparisons.
4. Authorized endpoint response byte counts/latencies, TLS trust chain and allowed source/destination/port under the supported host policy.
5. API key ownership/revocation procedure, licensed retention/export permissions, backup/key custody and explicit read-only activation authorization.
6. Continued LibreQoS entitlement/connectivity and the separate documented /urgent/status capability. The owner's /urgent_status404 is not substituted with a guessed route.

Keep PR156 draft. Do not merge, deploy, notify customers, submit FCC filings, change billing/shaping/equipment or retire LibreNMS. Consult LIBRENMS-READINESS.md and the consolidated NOC-142 matrix; offline software acceptance, controlled installation, live integration acceptance and production authorization are separate decisions.

## Installed host authorization

The [signed host authorization](../../NOC-143/SIGNED-HOST-SCOPE.md) names the server with the `synchronize`, `tickets` and `customer_equipment` operations, each approved separately. Live reads can be enabled in the private screen only while the exact origin and address are in the active signed file.
