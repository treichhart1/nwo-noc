# NOC-140B — integration corrections and qualification evidence

**NO-GO. Qualification is incomplete. No installation, live integration, production release, filing, merge or deployment is authorized.**

Baseline: draft [PR152](https://github.com/treichhart1/nwo-noc/pull/152), source `e9d121a02f1a3aea0ec414aa8fbc2662cf8d2a06`, tree `8e75b2956ac623eef51c62ddafeab1f8553acd9f`. New stacked branch: `feature/noc-140b-release-qualification`. Existing worktrees and historical evidence were retained. No migration, dependency lock, image pin, production setting, approved GUI design or external provider contract was replaced.

## Reconciled baseline

[Push1043](https://github.com/treichhart1/nwo-noc/actions/runs/48830777104) and [PR1044](https://github.com/treichhart1/nwo-noc/actions/runs/48830790727) each finished13/13 successful jobs. All26 names, conclusions and URLs are in [the ledger](evidence/BASELINE-JOB-LEDGER.json); complete job/step metadata is preserved alongside it. PR checkout `52e7f11fa016331962c52948c391059bae86f4ff` is a synthetic merge with the same tree, not a direct checkout of e9d121a. The original Microsoft APT403 exit100 in the PR RF job and its single job-only retry are retained losslessly; accepted performance jobs were not rerun.

|Original measurement|Minimum / median / maximum seconds|Over15 seconds|
|---|---|---|
|1043 standard18|8.383 /9.4185 /10.127|0|
|1043 sustained60|8.513 /10.1865 /12.428|0|
|1044 standard18|7.433 /8.078 /8.714|0|
|1044 sustained60|7.390 /8.961 /10.000|0|
|1043 mature30, five depths|8.360 /12.037 /15.554|1, depth2000 round1|
|1043 mature + matched support30|8.756 /11.609 /14.251|0|
|1043 extended120, real-clock60min|8.157 /10.936 /12.134|0|

Every underlying round, SQL count, CPU/resource/stability/GC and inclusive transaction/fsync profile is retained in compressed raw reports and the unabridged host log. Standard/sustained use5834SELECTs per1000-device round; both sustained executions preserve60000samples and unique receipts. Passing required jobs does not erase a diagnostic failure. NOC140A six-hour failure, Support03 mature/extended failures and Support04 mature15.425s remain historical blockers; no six-hour success is inferred.

The40 baseline artifacts, identities and GitHub-reported hashes are indexed [here](evidence/BASELINE-ARTIFACT-INDEX.json). Artifact ZIP digests from API metadata have not been independently downloaded/verified in this environment. Baseline independent VM recovery evidence remains attributed to its original source/images: source powered off, signed synthetic transport, separate receiver boot and both reboot checks. This is not physical off-site recovery or evidence for a newly built candidate image.

## Verified corrections

* Customer support and health readers now respect the canonical impact engine: only recent `confirmed` customer associations under an active confirmed episode establish a confirmed outage. `probable`, `unknown` and `not_affected` cannot be silently promoted. This preserves documented redundant-path exclusions. The original four failing PostgreSQL regressions are retained.
* Both canonical account and service synchronization timestamps must be current and not in the future. Parent expiry invalidates correlation. Fresh CPE observations distinguish offline, degraded, recurring link interruptions, observed-up and unknown states. Fresh canonical RF alerts remain visible without legacy ping timestamps; a set-based projection of enabled/error-free durable jobs adds telemetry-observed evidence without asserting reachability. Stale, future, disabled and mismatched-device job evidence remains unknown. Observed-up is explicitly **not** end-to-end service certification. Missing/stale telemetry never establishes health.
* Set-based, private service projection and a role-protected summary reconcile distinct active accounts and active services. Multiple-service accounts are not double-counted. Canonical open tickets are linked and reused. Paginated fleet reads use twoSELECTs; scope totals use twoSELECTs, independent of500/1000/2500 mappings.
* Existing Customer Health GUI displays scope totals, unknown counts, recorded state and canonical ticket references in its approved layout. No redesign or live collection enablement.
* Pure monitoring processing avoids eager allocation of discarded rule defaults, recomputation of the unchanged first-four reference median, and composite-key grouping overhead. Derived baselines live only within one rule invocation and reset at precisely the existing context/uptime/gap reset. Every original point, validator, rule, baseline, lock, receipt, raw row and durability operation remains.
* Six-hour qualification now rejects overlay/XFS/tmpfs and unverified runtime limits. It requires actual ext4 for both volumes and checks the actual running PostgreSQL and monitoring poller cgroup quotas and memory limits against Docker configuration. Existing qualification, image/source, sample/receipt and independent-workflow requirements remain mandatory.

The actual browser fixture previously used nonexistent impact classification `affected`. It now uses canonical `confirmed`, without relaxing the browser assertions or accepting invalid production classifications. The frozen transaction oracle now imports its own required `defaultdict` rather than depending on an incidental current-module import; its baseline source and assertions are unchanged.

## Executed candidate checks

Local Python3.12.14; frontend local Node24 (CI remains pinned Node22). All results below are component diagnostics, not complete release qualification.

* Frozen-source backend:2077passed,1404skipped (earlier checkpoint2059passed/1396skipped retained); optional infrastructure skips are not passes.
* Focused health/native/real-PostgreSQL/permission suite:75passed, including18focused integration/capacity cases and the demonstrated durable-RF/legacy-ping disconnection regressions.
* Monitoring pure grouping/history/qualification checks:238passed.
* Frozen-source PostgreSQL projections, SMS administrator regression and shared-schema companion:74passed at the first checkpoint; the expanded projection/transaction/companion/ACL suite is118tests;44transaction/concurrency differential tests passed after repairing the independent oracle namespace. The initial35NameError oracle failures are preserved, not counted as behavioral failures or discarded silently.
* `npm ci`, TypeScript and production build passed. Full npm audit, including development dependencies:0findings. Static source review:77reviewed,0unreviewed,0HIGH; immutable dependency/image/action checks passed. Final CI and freshly built image scans must be reconciled separately.
* Actual ASGI/PostgreSQL/compiled frontend browser suite:7checks,30PNGs; dark/light1920 desktop,2560 desktop,1024tablet and390mobile, viewport/full-page, zero unintended document overflow, actual role isolation. [Local manifest](evidence/CUSTOMER-HEALTH-GUI.json); final GitHub artifact is `nwo-noc-customer-health-preview`. Full existing application GUI/recovery remains in unchanged CI.
* Pure-rule controlled20alternating pairs: median CPU0.293147→0.201281s per1000calls (about31% lower). Grouping CPU0.042086→0.037612s (about11% lower). Every pair and reproduction source is retained. These are **not** end-to-end polling results or proof that A111-12 is resolved.

## Development failures retained

The broad PostgreSQL development run recorded3449passed,3failed,3skipped. Two committed-worker projection checks crossed application-file edits: the fresh child process correctly rejected the old parent validator identity. With frozen source the complete69projection tests passed, including both restart variants. The third error was `role "nwo_noc" does not exist`: this local disposable cluster was created with `postgres`,while the ACL restore fixture explicitly targets owner `nwo_noc`. Creating that missing **NOLOGIN test role in the disposable cluster**,without changing application security or assertions,resolved the fixture prerequisite. The exact three cases then passed together; complete failure and follow-up logs are retained. These are not unexplained benchmark failures or grounds to disable source validation/ACL enforcement.

## Qualification limitations

Current Cloud Docker reports cgroupv2 with driver `none`,3CPUs,VFS; workspace is overlay. `python scripts/release/qualified_environment.py` correctly exits2/BLOCKED. No qualified six-hour test was executed. Exact missing requirements and the procedure are in [PERFORMANCE.md](PERFORMANCE.md). The shared-schema combined diagnostic is implemented and its4PostgreSQL component tests pass; genuine full simultaneous monitoring/support/health/LibreQoS/ticket acceptance remains NOT TESTED pending execution; isolated capacity and baseline matched support are not substitutes. A suitable disposable executor requires no production credentials, live shaper or Proxmox access.

No qualified next release package or rc.2 is created. Historical rc.1 and the existing unqualified packaging machinery remain intact. Do not relabel an ordinary CI installation package as qualified. Final push/PR conclusions, candidate scans and all new performance results belong in the final PR ledger at the exact head.

[Feature inventory](FEATURE-INVENTORY.json), [health/LibreQoS acceptance](HEALTH-ACCEPTANCE.md), [security/licensing](SECURITY-LICENSING.md), [operator handbook](INSTALLATION-HANDBOOK.md) and [four-level blocker matrix](PRODUCTION-BLOCKERS.json) separate software evidence, controlled installation, live acceptance and production authorization.

## Final-workflow fixture correction

Push1045 and PR1046 reproduced the same support-browser failure: the expected known-incident heading was absent. The synthetic browser seed used `IncidentCustomer.classification=affected`, which is not a canonical impact-analysis result. The production impact engine emits `confirmed`, `probable`, `unknown` or `not_affected`; the new diagnostic deliberately accepts only current `confirmed` impact. The seed now uses `confirmed`. No browser assertion, production freshness predicate, approval or resource limit was weakened. The differential negative test now also rejects the legacy noncanonical `affected` value. Both failed workflow logs remain retained in the PR evidence ledger.

Correction verification:19PostgreSQL integration cases passed. The actual compiled private/public application browser acceptance passed9checks and produced20PNGs, including known-outage response, ticket confirmation, human takeover and mobile overflow checks. First local browser attempt lacked the separately built public bundle and returned404; after the existing `build:signup` prerequisite, the complete unchanged browser suite passed. Local execution uses Node24; required final CI remains Node22.
