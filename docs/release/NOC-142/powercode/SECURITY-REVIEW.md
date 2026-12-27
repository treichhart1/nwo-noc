# Powercode data minimization and security review

The adapter has six explicit method/path/query contracts. Every other operation is denied, including vendor writes on an otherwise allowed path. A GET is not considered safe merely because it is a GET. Host origin, private destination IP, hostname/SNI verification, no redirects, response limits and per-request/final revocation checks are separate controls.

The Version2 header encodes the API key alone. Credentials remain in the existing encrypted vault, are accepted through the existing write-only control and are never returned to the browser. No query-string credentials, administrative Basic passwords, original response dumps or real customer fixtures are included.

## Persistence and access

| Data | Persistence and access boundary |
|---|---|
| Canonical name, telephone, email, service address | Authenticated field encryption when explicitly enabled; native ingestion requires complete offline conversion and valid private keys. Existing authorized customer/support workflows remain scoped. |
| Exact telephone/email lookup | Deterministic ciphertext / keyed indexes; equality leakage is documented. SMS identity uses its existing independent callback key. These are not unkeyed hashes. |
| Selected source account, assignment, package, equipment, site and ticket fields | Existing per-record envelope encryption in a private source-evidence table; keyed source/kind/ID binding verified on private reads. Administrator review is bound to the current digest. |
| External ticket text | Private administrator evidence only, React-escaped, untrusted data. No new ticket lifecycle, automatic priority, raw AI prompt, public status or notification publication. |
| Generic diagnostics and audit | Static failure codes, aggregate counts, reviewed operation/source references; no credentials, contacts, raw provider body or unrestricted notes. |
| Customer support | Existing verified-customer engine receives safe advisory diagnostic facts, not raw ticket content, private infrastructure details or traffic information. |
| Public WordPress/signup/status/callback roles | No new private table SELECT or Powercode API access. SMS capability can suppress only; it cannot restore consent or reveal accounts. |

Recursive explicit allowlists execute before source persistence or canonical projection. SSNs, security answers/codes, credentials/hashes, RADIUS/SNMP/MFA secrets, birth dates, IMSI, payment fields, unrestricted notes and unverified nested contact/address/relationship structures are excluded. Complete raw responses are not stored. Approved contact flags are not interpreted as messaging consent.

## Atomicity and recovery

Inventory and ticket synchronization commit independently under existing advisory locks. Failed/partial snapshots retain prior evidence; omissions do not delete, suspend or disconnect customers. Unknown account status, ambiguous identities, duplicate relationships and stale observations remain review/unknown states. Ticket paging has explicit bounds and two-pass content/ID consistency; it is not a vendor transactional-snapshot guarantee.

Credential/configuration revision checks run before requests and again before commit. Configuration/key revocation is linearized with the final short row lock. Automatic authentication retries stop until credential review. Contract failures pause the affected operation; bounded transient retries/backoff do not authorize failover or writes.

The existing encrypted backup must retain database, configuration, source/review links, support/outbox/FCC history and all notification/signup/SMS identity keys. Restoration reapplies the narrow function ACLs because no-privileges restoration can otherwise restore default PUBLIC execution. New encrypted observations and contact identities are included in the recovery sentinel. The final independent installation/recovery jobs remain required.

Field encryption is not full-volume encryption, elimination of equality leakage, legal approval or verified independent key custody. Real data retention, licensed export rights, storage encryption, operator permissions, physical off-site recovery and live connectivity require separate acceptance. Returning offline must preserve private-field encryption and key custody; it must not convert existing ciphertext back to plaintext.
