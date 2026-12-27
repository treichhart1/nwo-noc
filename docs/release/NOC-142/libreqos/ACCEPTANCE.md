# Installed Node API implementation and acceptance ledger

> **Superseded for Pushover (2026-12-27):** the official documentation was obtained and native Pushover is implemented and tested with synthetic responses. See D038 in `COMPLETION.md`. Text below is kept as history.

Baseline: `62e0e193b4e678f67482d4108648304c4b5fa807`, existing draft PR156. This is an incremental M034 extension, not another customer database, polling engine or notification queue. Production remains **NO-GO**. Final workflow evidence belongs to its exact tested commit and must not be substituted with baseline results.

## Existing implementation audit and correction

The previous adapter deliberately accepted only LibreQoS3.0.10 /lqos_api0.2.0, with four `/api/v3` GETs. That is a different contract from the supplied installed-node API. It required nonempty shaped-device inventory to establish legacy device digests, persisted only associated circuits and retained30days without configurable local historical aggregation. Those choices could not describe the supplied root-path contract, empty shaped inventory or unassociated active circuits. The original adapter remains supported separately.

The new explicitly selected profile uses the supplied export's18 typed bulk GET operations and `x-bearer`, preserves existing canonical associations/vault/history/support workflows, and does not probe a fabricated version endpoint. Product identity is operator-reported; OpenAPI metadata0.1.0 is not the product version. The source checksum and operation/schema inventory are in `CONTRACT.json`; the Proprietary original is not redistributed.

## Requirement and capability inventory

| Capability | Implementation and offline evidence | Remaining limit |
|---|---|---|
| Multiple independent shapers | Existing10-source registry, encrypted write-only credentials, explicit profile and source-isolated sample keys; PostgreSQL same-circuit/two-source test | Actual authorized endpoints/firmware/entitlement untested |
| Bulk circuit metrics | Fixed18 requests at500/1000/2500 synthetic circuits; unbound current and previously observed circuit IDs persisted | Fixture capacity is not licence or production-capacity certification |
| Throughput and plan limits | B/s to Mbps; plans alreadyMbps; no speed-test or offered-demand claim | Missing values stay unavailable |
| Directional RTT / TCP | Nanos to ms; same-sample retransmit ratio scaled once; supplied percentages preserved | Not end-to-end packet loss |
| Configured / active / device / unknown populations | Separate typed source counts; no sum into customer totals | Unknown addresses are not necessarily customers |
| Shaped / unshaped traffic | Directional rates, reported shaped share, derived unshaped share; zero-total share unavailable | Exact unmapped traffic unavailable |
| Unknown IP detail | Typed count and local count history | Opaque text response needs authoritative row schema/fixture |
| Logical topology and capacity | Bounded node pages, capacity preview, unique same-source parent correlation | No invented physical tower/AP/backhaul association |
| Queue / ECN | Server totals and logical-node supplied CAKE percentages | Customer-specific backlog/delay/drops/ECN unavailable |
| QoO | Circuit scores, global15-block observations and constant0/100 indicator retained | Unverified; excluded from findings, scoring and proactive eligibility |
| System | Per-coreCPU, RAM, scheduler, bakery, Stormguard, urgent status and warning levels/hashes | Missing optional capabilities unavailable; raw warning bodies not retained |
| Mapping intelligence | Exact host IPv4/IPv6 candidates, ambiguity, explicit current-digest administrator review | Names/prefixes/dynamicIP are not authorization; stable device identity not invented |
| History | Existing tables; live/day/week/month UTC queries, counts and directional metrics, configurable30–3650day retention, bounded pages/points/SQL and pruning | No history reconstructed after deletion; counter means not rates; count means not unique customers |
| Customer/network correlation | Existing canonical health, tower/AP entry points, suspected parent-pressure finding and private support projection | Correlation does not establish causation or endpoint reachability |
| SMS review | Existing source fingerprint/outbox/consent/approval/provider/cooldown controls; fresh native LibreQoS findings can qualify | Fixture/stale/missing/QoO-only evidence cannot; no message sent |
| Security | Exact HTTPS origin and closed GET paths, protected transport, independent ingress example, bounded response/time/retry/backoff | Named key not proven read-only; approved independent ingress and host release profile required |
| Shutdown / recovery | Disable invalidates current eligibility without deleting keys/history; profile/origin cannot reuse recorded source history; encrypted recovery fixture extended | Exact-source installed-archive/reboot/second-host results require CI; no physical off-site claim |

`all_circuits`, `unknown_ips`, `current_throughput` and per-circuit raw-queue routes have opaque text response declarations. Component names elsewhere in the export are not an endpoint contract. These individual gaps do not block the verified bulk/system foundation. `/urgent/status` is the documented route; `/urgent_status` is neither guessed nor retried.

## Actual local execution

All data and API transports are synthetic; PostgreSQL databases are independently created on a loopback disposable controller. No live server, production API key or customer record was used. Separate suite invocations overlap and are not summed as unique tests.

- Full backend collection: **2405 passed,1519 skipped**,3warnings,159.94s. Skips are not passed PostgreSQL,VM or browser gates.
- Installed-node plus legacy contract/security tests: **74 passed**,38.56s (34 installed-node and40legacy tests). Includes oversized responses, unavailable/TLS/timeout sanitization, unauthorized paths/writes/query rejection, authentication failures, exact-host ambiguity, units/null/zero and QoO isolation.
- Existing/new health and communications PostgreSQL group: **36 passed**,2warnings,245.12s.
- Installed-node PostgreSQL tests: **8 passed**,2warnings,68.41s; the final explicit UTC-offset assertion additionally passed1focused PostgreSQL test in22.71s. Covers unbound persistence, missing/empty inventory without deletion, fail/backoff/recovery, transaction rollback, two-source identity, live binding review, long local retention, daily/weekly/monthly null/zero and scalar count aggregation, private-role denial, key rotation/emergency disable and source-history reuse rejection.
- Synthetic capacity500/1000/2500: **18 HTTP requests each**,3.5013/3.4453/3.5956s respectively. These parser/mock-transport observations are not native shaper or monitoring benchmark results.
- Frontend TypeScript and production build: **PASS**. Actual PostgreSQL/compiled-app Chromium checkpoint: **11 workflow checks,46 original PNGs**, desktop1920/QHD2560/tablet1024/mobile390, dark/light, zero unintended document overflow and uncaught page exceptions. The final local browser run also passed immediate configuration-invalidation, write-only credential, missing-RTT and source-switch metric checks. Its source hashes and ZIP digest are retained with the local evidence; final exact-commit CI remains independently required. No response interception, replacement DOM or screenshot-only styling.
- Undefined-name audit and supply-chain pin validation: **PASS**;55runtime/60test/33audit locked packages,85immutable action references,6immutable base-image references.
- Static security review: **79 reviewed results,0 unreviewed,0 high-severity**. This is not an image scan. Current-source image, installation, upgrade and recovery conclusions must come from the final CI artifacts.

## Failures retained and corrected

The local evidence manifest preserves compressed successful and failed logs with compressed and uncompressedSHA256 values. An initial new index duplicated an existing server-history index name; the additive migration now uses a unique name. A pruning review limit of10 missed legacy test rows beyond10; bounded review now detects more than100 rather than silently ignoring them. Two release tests assumed46migrations; they now verify the additive47th head and unchanged ancestry. A pure fixture's QoO-only test inadvertently retained nonzero TCP retransmits; the fixture was corrected, not the finding rules. Explicit accessible select names fixed a browser selector failure. A configuration browser fixture omitted its allowed origin and correctly received422; its synthetic host allowlist was corrected. Scalar history exposed PostgreSQL's ambiguous `avg(unknown)` for NULL; an explicit SQL cast fixed it. Failed logs are retained, not described as passes.

The latest-record panel refreshes when administrator configuration changes so a prior current assessment is not retained after disable/reconfiguration. Ordinary tab refreshes are committed-database reads; opening the overview does not fetch hidden circuit/history pages or contact the shaper. Historical network samples omit duplicate current inventory dictionaries while retaining every circuit observation and its identity digest.

## Follow-up contract correction

The supplied QoO schema says score, without a100 maximum. A controlled same-fixture comparison against5878c0b reproduced an unnecessary `invalid_response` for101.5 while100 was accepted. The correction preserves both finite nonnegative scores, leaves the input immutable, and keeps QoO excluded from findings and automated messaging. The new regression passed with all26installed-contract tests. This does not establish what the score means or validate the observed0/100 pattern. Superseded5878c0b workflows1166/1167 remain retained and are not final-source acceptance.

## Final edge-case correction

UTC daily/weekly/monthly grouping now specifies the timezone in PostgreSQL itself and returns UTC bucket timestamps. A session switched to America/New_York must produce the same bucket as UTC, including the00:30UTC month boundary; the final dedicated test passed. Missing metrics produce an explicit unavailable state instead of an empty plot. Switching away from a circuit resets the history metric to a valid server metric. The actual browser exercised a second shaper with wholly missing RTT and46screenshots.

Installed-contract packet/byte/RTT counters reject fractional values, numeric JSON addresses cannot be reinterpreted as IPv4 candidates, and invalid Unicode identifiers fail before persistence. Invalid warning Unicode marks that optional capability unavailable without a worker exception. An initial malformed-wire fixture failed in httpx's UTF8 JSON encoder; its retained correction sends the escaped wire representation and the complete74-test group passed. Legacy normalization and all core monitoring projection semantics remain unchanged. Superseded source workflows are preserved, not substituted for final-source qualification.

## Existing browser regression and correction

Required PostgreSQL jobs in workflows1166–1171 reached the original Customer Health browser and failed because `.health-summary` now matched both the canonical64-account summary and native traffic cards. The API reconciliation had succeeded; the native browser was skipped afterward and missing-artifact errors were downstream. All six raw job logs and their hashes are retained in `evidence/CI-SELECTOR-FAILURES.json`. This was a selector ambiguity introduced by the new pane, not an image vulnerability or database failure.

Canonical and native totals now have distinct accessible group names. The original test still requires64accounts,64services and the exact unknown-service count, scoped to the canonical group. No assertion, permission or required job is removed. Actual compiled-app/disposable-PostgreSQL local runs passed **9legacy checks/34PNGs** and **11native checks/46PNGs** sequentially on the corrected build, with dark/light desktop/tablet/mobile, original ticket/map/filter/first-run/role checks and zero document overflow. Frontend TypeScript/build passed. Final exact-source workflows are required; superseded failures are not relabelled passes or retried unchanged.

## Migration, installation and remaining acceptance

Migration `0047_libreqos_node` is additive after0046: contract profile, per-source retention and failure/backoff state plus a circuit-retention index. Original0001–0046 are unchanged. No public grants, database defaults, monitoring history window or durability settings change. Existing installer/release manifests use the actual single migration head. Existing encrypted backup/recovery fixtures now verify the new profile/retention/failure fields alongside keys, bindings and observations; destructive downgrade is refused.

Both natural push and PR workflows must run all13existing jobs. The original1000devices/40POPs,18standard/60sustained rounds,15second maximum, transport/threads/pool, resource quotas, ext4/fsync/full_page_writes/synchronous_commit and receipt/sample checks remain unchanged. No unchanged performance test was manually retried for a favorable result.

Live connectivity, independent HTTPS ingress, post-trial local access, actual sustained shaper collection and licence review remain unexecuted. The managed offline installation intentionally does not authorize native enablement; do not edit its runtime policy to bypass it. Required combined360 and qualified six-hour tests, retained timing failures, Pushover authoritative API, Powercode26.12.18 authoritative API, radio-write authorization, signing/licensing and production authorization remain open. See `../PERFORMANCE-BLOCKERS.md` and the PR's exact-source CI ledger. No approved release, production deployment, network writes, shaper modification or live customer message is claimed.
