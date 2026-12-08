# CUSTOMER-SUPPORT-04 — complete support workflow acceptance

Base: draft PR150, `efd23e9e03ac2d33ee2a7b92ffb6b4478a4cea83`. Both final baseline runs1023/1024 were independently checked:13/13 successful at that exact head. All existing worktrees were preserved; this work uses `feature/customer-support-04`. No applicable AGENTS.md was found.

## Decision

**Production NO-GO.** Qualified six-hour NOC-140A acceptance, historical strict failures, physical server/provider acceptance, native Powercode documentation, security/licensing/signing and independent physical off-site recovery remain requirements. Passing fresh synthetic tests cannot waive retained-history failures. No real customers, communications, providers, equipment, FCC portal or production server are used.

## Implementation inventory

- Existing Customer Communications now opens a scoped support center: bounded ticket inbox, website/SMS-linked conversations, verification state, failed/uncertain deliveries, assignment/state filters, page search, technician and follow-up views.
- Extends canonical `customer_support_tickets`: legacy `open` is displayed as New; assigned, in-progress, waiting-customer, waiting-technician, scheduled visit, resolved, closed and reopened. Existing routes remain supported. Reviewed priority, active staff assignment, revision checks, idempotent actions, timezone-aware future appointments and required resolution categories prevent unchecked transitions.
- One additive migration **0042_support_workspace**, parent0041; historical migrations unchanged. Encrypted ticket activities are append-only under a database trigger. Parent-key erasure renders old activity ciphertext unreadable under existing retention policy. History and raw telemetry are never deleted by this milestone.
- Capability-scoped verified messages support customer confirmation, optional satisfaction and reopening the same canonical ticket. Current customer/service matching and existing per-service serialization prevent a second open ticket. Closed conversations still require fresh verification; ticket reopening never reactivates an old browser capability.
- Bounded private analytics label real timestamp metrics, human-reviewed resolutions, encrypted issue counts, documented tower associations and linked channels. AI causation, validated abuse rates and service-area mappings remain unavailable where source evidence does not establish them. No artificial zero is substituted.
- Optional reviewed weekly/weekend/holiday office schedule; IANA time zone, finite holiday list, next-office-opening metadata and unsent staff follow-up. Office opening is not a promised response time. Deterministic outage/maintenance/ticket/human authority remains intact. After-hours model activity is gated by policy.
- Approved support knowledge extends existing immutable revisions; optional citations require an approved, scanner-trusted revision of an existing Maintenance document. No second document store or unreviewed AI publication.
- Existing manual SMS review is retained; individually reviewed SendGrid/SMTP follow-up requires separate support-purpose verified email permission, current registered address, suppression, allowlist, pricing, provider/host authorization and budgets. Email replies default off. No consent inference from OTP, SMS or provider switching.
- Existing native Slack plans accept sanitized support-ticket, conversation, failed-delivery and actual rate-limited-inbound sources. Draft creation does not authorize delivery. SMS/email operator notices are persisted as blocked review-only drafts in the same canonical plan store, with no recipients/deliveries and an explicit submission guard. Staff SMS/email recipient mapping is not invented by treating employees as customers; those recipient contracts remain an explicit operator/integration limitation.
- Existing signup WordPress plugin gains a separately enabled support shortcode/block using the same approved HTTPS origin, pinned diagnostics and restricted-gateway iframe. No private API or customer message is stored in WordPress. No live website changes.

## Evidence and reproducible commands

Use only a separately authorized disposable PostgreSQL controller. The test fixtures create/drop random owned databases; never point acceptance commands at real customer data.

```sh
cd backend
python -m pytest -q tests/test_support_conversations.py tests/test_support_channels.py tests/test_support_workspace.py tests/test_customer_support.py
cd ../frontend
npm ci
npm run typecheck
npm run build
npm run build:signup
npx playwright install chromium
cd ..
python scripts/support/acceptance.py --isolated-synthetic --phase04 --output /tmp/nwo-support04-preview
```

`SUPPORT_INTEGRATION_DB_URL` must be supplied through the protected environment for a disposable loopback PostgreSQL instance. Keys/passwords/codes are synthetic, randomly generated and removed from uploaded evidence. Native fixture mode cannot fall back to real provider I/O.

The final exact-head push and PR job conclusions, image identities, scan counts, complete benchmark observations and artifact URLs are recorded in the draft PR acceptance ledger once workflows finish. Pending or skipped checks are never claimed passed. Existing13-job gates are preserved, including standard18, sustained60, all three WordPress suites and independent Ubuntu reboot/second-host recovery.

## Performance evidence

Historical PR1018 sustained17.015s/3slow rounds; PR1020 sustained17.744s/2slow; PR1022 sustained16.019s/2slow are retained in Phase3 evidence. Final baseline push1023 mature diagnostic19.428s and extended120-round diagnostic18.349s are retained too. These are not attributed to support or CI hardware without matched controls.

The push adds a separately labelled paired mature diagnostic using the same committed backend, PostgreSQL digest, original resource limits, durability, volumes and retained depths0/60/100/1000/2000, with support disabled and enabled. Each profile preserves all six measured rounds, samples, unique receipts, SQL/CPU/GC/fsync/commit/connection/resource observations and query plans. Comparison rejects unmatched source/images/settings and incomplete support work. Sequential execution is not randomized causal proof. No threshold, resource limit, retained-history window or monitoring logic was changed.

The original1000-device/40-POP/eight-thread/pool10/2ms/ext4/2CPU768MiB backend/2CPU1024MiB PostgreSQL profile remains unchanged; fsync, full_page_writes and synchronous_commit stay enabled. Both final workflows must execute all18standard and60sustained rounds with every round≤15seconds. All results, including failures, remain retained. No qualified six-hour result is claimed.

## Guides

- [Operator handbook](OPERATOR-HANDBOOK.md)
- [Technician handbook](TECHNICIAN-HANDBOOK.md)
- [Public website and WordPress](PUBLIC-WEBSITE.md)
- [Scenario acceptance](END-TO-END.md)
- [Security/privacy](SECURITY.md)
- [Consolidated blockers](PRODUCTION-BLOCKERS.json)

## Historical closure upgrade correction

Migration0042 normalizes tickets with an existing authoritative `closed_at` to closed status. Migration0040 originally defaulted pre-status records to open; historical migrations remain unchanged. The real disposable PostgreSQL upgrade regression passed (1 test), preserving original creation/closure timestamps and ciphertext byte for byte, without inventing a resolution timestamp.

## Retained performance investigation

See [PERFORMANCE.md](PERFORMANCE.md) for all current executed failures and the corrected per-depth measurement protocol. A successful final CI result does not erase1031/1026 failures or qualify six-hour operation. Additional diagnostics preserve failed required gates; they do not bypass them.
