# NOC-140E — PostgreSQL storage and transaction diagnostics

**NO-GO. No database tuning is approved by this diagnostic implementation.**

Baseline: draft PR154, source `f5bdaac742e03b8837e9cc15a4596585ac841a89`, tree `03808948950873d88308af7bc320c2eb94efe4d8`. Original push1065/PR1066 passed all26 jobs. Combined execution1/500 retained failures19.175s and15.934s; execution2 passed. All360 integrity checks passed, but358/360 timing passes are insufficient. Preserve [the baseline ledger](https://github.com/treichhart1/nwo-noc/pull/154), all raw artifacts and historical failures.

The successor isolates new instrumentation from the old branch's automatic combined workflow: do not rerun unchanged failed workloads hoping for a better executor. The one-pass projection reader, all guards/fallbacks,100-observation analysis window,43 migrations, APIs, GUI and security floors remain unchanged.

## Evidence and limits

The old full-run WAL observations cannot reconstruct per-round WAL flush latency: timing was disabled and only whole-run snapshots were retained. Two failed rounds correlate with host I/O pressure and long filesystem fsyncs; that does not identify the responsible process. Lagging checkpoint counters alone are not causal evidence.

An exploratory **unqualified** local6-round/100-history/1000-device run uses actual PG16.16,1-second read-only observations and bounded individual commit/fsync timestamps. All6000 new samples/receipts and100,000 seed records reconcile. Times:12.669,11.749,11.250,11.550,11.943,13.121s. This Cloud host has3CPUs,unenforced Docker quotas,VFS/overlay, not the required executor. These results cannot certify performance or justify deployment.

In its77-second observation window PostgreSQL reported31,546,150 WAL bytes,6409 WAL syncs/3227.838ms,6418 WAL writes/103.563ms,5 full-page images,0 checkpoints,22,740 background-writer buffers,25,162 backend-written buffers and168 background-writer limit hits. Counters include observer/autovacuum work, are asynchronous and do not constitute exact transaction attribution. The new sampler also records per-table update/HOT estimates, kernel writeback, per-device queue counters and the **actual PostgreSQL container cgroup**. It never substitutes the observer's cgroup.

The million-retained-sample functional smoke subsequently preserved1,006,000 samples/receipts,24,211 bounded events and636 observer snapshots without errors/overflow. Six times12.235,11.349,12.691,12.152,11.525,12.298s are retained, not qualification. Its bracketing measured window reported54,100,733 WAL bytes,2861FPIs,7623 WAL syncs/4121.854ms,20,075 background-writer buffers,112,283 backend-written buffers and145 writer-limit hits. The collector began during preparation, so do not compare whole-run totals against the100-depth run as a controlled experiment. These unqualified observations are hypotheses only.

This evidence supports testing buffer churn and group-commit behavior. WAL compression cannot be ruled out by the initial5-FPI observation: the deeper run has moreFPIs. However, observed backend data-file buffer writes substantially exceed WAL byte volume, so the fixed first protocol prioritizes buffer allocation and transaction synchronization. No compression or checkpoint change is promoted. Zero checkpoint-counter deltas do not prove no ongoing checkpoint work; the qualified observer retains actual checkpoint-start/complete log timestamps as well. The existing projection guard is already a BEFORE INSERT trigger plus CHECK; there is no extra sample-seal UPDATE to remove. Receipt/savepoint/alert/state writes remain intact.

## Predetermined controlled protocol

Order, fixed before matched execution: **A–B–C–D–D–C–B–A**.

| Profile | shared_buffers | commit_delay | Purpose |
|---|---:|---:|---|
| A |128MiB|0µs|Existing baseline|
| B |256MiB|0µs|Buffer allocation within unchanged1024MiB PG quota|
| C |128MiB|250µs|Supported group-commit delay; may worsen latency|
| D |256MiB|250µs|Combined experimental configuration|

All profiles explicitly hold `wal_buffers=4MB` and `commit_siblings=5` constant. Other checkpoint/WAL settings remain unchanged. The250µs candidate is approximately half the exploratory mean WAL sync time; it is a hypothesis, not a recommended default. PG16 documentation explicitly warns that commit delay can increase latency.

Each trial uses fresh ext4 volumes, identical immutable scanned images/source/hardware boot,1,000 devices/40POPs,1,000 retained samples/device,6 additional original diagnostic rounds,8 threads,pool10,2ms transport,backend2CPU/768MiB andPG2CPU/1024MiB. Every sample, receipt, lock, alert, history record and3,000 fsyncs/round remains required. This is **48 diagnostic rounds**, never a replacement for18standard/60sustained/360combined rounds or six measured hours.

The short controls isolate the monitoring/PostgreSQL path and do **not** include the Customer Health/support/LibreQoS companion; they cannot establish the cause of the execution1/500 failure alone. The same runner supports `--combined-customers 500` (or an independently approved1000/2500 profile) for eight **full60-round real-clock combined controls**, with unchanged fixed60-minute preparation and original concurrent workload. That480-round program requires an isolated executor with at least20hours reserved, cannot run on a six-hour GitHub-hosted lease, and still is not the separate two complete180-round combined qualifications (360total) and qualified-six-hour acceptance program. No clock wait, activity or quota is reduced to fit a shorter runner.

All variants use identical observer overhead. Individual UTC/monotonic commit/fsync events stay in bounded memory until measurement ends; only original durable journals write during rounds. PG observers add read-only queries and process activity; counters can lag at least1second. Preserve raw observations, all slow measurements, failed trials, missing counters and reset boundaries. Disabled timings are `null`, not zero. Do not sum nested concurrent timings or stacked block devices. Approximate live/dead tuple estimates do not replace exact integrity assertions.

Predeclared review criterion: at least5% improvement in both mean and median across both trials of a candidate, zero rounds>15s, and maximum no worse than baseline. CombinedD additionally needs at least2% mean gain beyond the best eligible individual change. Unsuccessful candidates remain rejected. Even an eligible result requires crash recovery, independent restoration, all original gates, two complete combined passes and qualified six-hour testing before acceptance.

## Current acceptance ledger

The first storage workflow (`49065202904`, source `b751ef3840b9bd882bc60938132fc765c75e308f`) built/scanned the exact images and completed the disposable storage assessment. It then failed before any matched round: the pre-existing qualification runner incorrectly passed `opener` to `Path.open`, which Python does not support. Both reviewed-input and command-log creation now use exclusive built-in `open` with mode0600 and `O_NOFOLLOW`. Real-file regression tests verify permissions, existing-file/symlink preservation and failed-command evidence retention. This is a runner correction, not a PostgreSQL tuning change or a retry of failed benchmark rounds. The original failed workflow and assessment remain historical evidence.

That assessment exposed another qualification limitation: the GitHub virtual disk was ext4 but mounted with `nobarrier` (also `data=writeback`, `journal_async_commit` and `commit=30`). Available capacity and successful fsync calls alone do not verify crash-safe backing storage. Official Linux6.14 documentation explains that barriers enforce journal commit ordering and that safely disabling them depends on protected storage. No such backing-storage evidence is available here. The qualification and assessment preflights now fail closed on disabled barriers/recovery and preserve an exact remediation; they never remount the host. This is not evidence that these flags caused the historical slow rounds. Historical timing results remain retained, while physical flush guarantees remain unverified. See [versioned source excerpts](STORAGE-AUTHORITY.json). Direct kernel/PostgreSQL documentation URLs returned Tunnel403; the official read-only GitHub source was available.

Local verification before the first CI push:2,179 backend tests passed,1,410 environment-dependent checks skipped; the focused diagnostic/qualification suite passed130 tests with1integration skip. A separately supplied real disposablePG16 database passed all19 storage-contract tests. Suites overlap and must not be added as unique totals. Python compilation, undefined-name checks and pinned supply-chain checks passed. The first full-suite command used the wrong working directory and failed collection; the corrected CI-equivalent invocation passed without weakening any test. Failed fixture startup logs and all measurements remain retained.

| Requirement | Status |
|---|---|
| PG16 official statistics contract / isolated SQL observation |Offline tested|
| New counter, privacy, CLI and durability rejection tests |Local tests; final CI pending|
| Controlled A/B/C/D matched execution |Pending; no setting promoted|
| Current-source original13push+13PR jobs |Pending|
| Two complete combined qualifications after remediation |Not run; baseline remainsFAIL|
| Qualified six-hour test |BLOCKED on current Cloud executor|
| Production authorization / approvedrc.2 |NO-GO|

Final executed results belong in the PR ledger and retained CI artifacts, bound to their exact tested commit. Do not retroactively relabel baseline failures or claim an unexecuted experiment passed.

## Official PostgreSQL16 references

- [Statistics](https://www.postgresql.org/docs/16/monitoring-stats.html), including `pg_stat_io`, `pg_stat_wal`, `pg_stat_bgwriter`, `pg_stat_database`, freshness and snapshot caching.
- [WAL configuration](https://www.postgresql.org/docs/16/runtime-config-wal.html), including group commit and checkpoint behavior.
- [Reliability](https://www.postgresql.org/docs/16/wal-reliability.html).
- Direct documentation requests returned Tunnel403 on2026-12-13. The authorized GitHub connector retrieved the official [PostgreSQL16 documentation source](https://github.com/postgres/postgres/blob/REL_16_STABLE/doc/src/sgml/monitoring.sgml), Git blob`bb9acb62bf3d65677be819131b06982db3268108`, and [configuration source](https://github.com/postgres/postgres/blob/REL_16_STABLE/doc/src/sgml/config.sgml), blob`341872823b36cebabe1aefdcf7d8b9c7a9ae88d2`. Version-specific excerpts and retrieval metadata are retained. The branch reference can advance; preserve the acquired blob identities.

## Security and operational gates

Baseline tested-image findings: backend110MEDIUM+5LOW,frontend6lower,PostgreSQL0,Redis0;0HIGH/CRITICAL. New exact-image scans must independently pass without suppression. No application dependencies, package floors or production defaults are relaxed. Ubuntu advisory Tunnel403 is unavailable evidence, not proof of a fix/non-exposure. Redis/dependency/GIS/Fabric licensing, production signing/publication, VPN/MFA/TLS, malware definitions, live hardware/provider acceptance and physical off-site recovery remain separate operator requirements.

See [STORAGE-RUNBOOK.md](STORAGE-RUNBOOK.md). No production access, deployment, provider activation, communications, FCC submission or merge is authorized.
