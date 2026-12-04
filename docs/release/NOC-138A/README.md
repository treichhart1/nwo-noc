# NOC-138A — durable monitoring performance and stability

Baseline: PR143, `415125e94cba15d9d720229d99d4405f17f02c18`. Branch `feature/noc-138a-durable-performance`. Original working trees/unfinished work, NOC138 security floors, license/SBOM reports, all migrations, APIs and42 enterprise views are preserved. No deployment, equipment/provider access, communications or filing is authorized.

## Baseline failures and evidence

Freshly retrieved job144304981790/run973 and144305026401/run974 logs confirm the exact source revision. Full reports are retained in historical/, with file SHA256s in HISTORICAL-EVIDENCE.json. NOC138 RUN971/972 full reports and prior workflow failures remain untouched.

|Execution|Profile|Rounds|Min / median / max seconds|Slow rounds|
|---|---|---:|---|---:|
|973|Standard1000-device|18|6.722 /7.6155 /8.710|0|
|974|Standard1000-device|18|10.440 /13.284 /20.366|3|
|973|Sustained|60|7.109 /10.729 /16.721|1|
|974|Sustained|0|Not executed after strict failure|NOT TESTED|

Run974 failed repeat1/round3=15.717,repeat3/round3=20.366 andrepeat3/round4=18.623. The slowest had7834SELECTs,12.087process CPU seconds,no observed throttle/OOM,7.504s host full-I/O pressure,max fsync565ms/commit649ms. Run973 soak34 consumed16.721wall/17.574process CPU seconds,versus adjacent10.528/10.442wall and11.905/11.430CPU; its max fsync30.773ms/commit33.081ms does not establish the same storage cause. These observations do **not** prove runner contention, GC or one universal root cause.

## Investigation and corrections

Diagnostics preserve original timed work and resource/durability settings. Default per-round evidence adds GC generation counts/pause durations, process/thread CPU, context switches/page faults, guest-visible CPU model/frequency/ticks, allocator/tracked-object counts, ORM loading/creation counts, pool checkout/checkin/peak, aggregation-lock acquisition delay, cumulative PostgreSQL checkpoint counters and sample/receipt/backlog checks. Missing host measurements remain unavailable. CPU frequency and lock-acquisition snapshots cannot independently attribute a delay. Checkpoint statistics may lag and are not forced/reset.

An optional10ms stack sampler records registered-worker code locations only, never frame locals, SQL parameters, payloads or credentials. Samples are GIL/scheduling-biased wall stacks, **not function CPU seconds**; actual thread/process CPU is recorded separately. Sampling runs are labelled NOT TESTED and explicitly rejected by acceptance validators. Early cProfile experiments exposed CPython3.12 process-wide profiler conflicts and inconsistent threaded timing attribution; their diagnostic measurements are retained separately, never used to certify acceptance or as valid function CPU evidence. The replacement sampler does not serialize collectors or alter GC thresholds.

Measured baseline:7834SELECTs/round,balanced connections/peak8; repeated network-link materialization is also visible. GC pauses in local diagnostic rounds were subsecond, not proof about the historical uninstrumented spike. Statement construction and database-driver/wait stacks are visible; reducing read round trips is supported, but not every observed delay is thereby explained.

Two equivalent read operations are combined:

1. The leased job snapshot obtains the device advisory lock in the same round trip. A **MATERIALIZED row-locking CTE** executes Job FOR UPDATE SKIP LOCKED before the conditional advisory function. Fenced/disabled/expired jobs retain their earlier behavior; native MikroTik's additional global lock remains. BigInteger arithmetic preserves existing large identifiers. A plain advisory expression evaluated before SKIP LOCKED was deliberately rejected. Real independent-connection tests prove skipped/fenced jobs do not acquire the device lock.
2. Receipt duplicate lookup and the unchanged100-row/day history snapshot share one statement. The uncorrelated scalar lookup runs before adding this attempt's receipt, including when history is empty; all rows, ordering, timestamp/context/uptime/baseline semantics and typed validation remain. Alerts still acquire fresh FOR UPDATE locks. No telemetry, decisions or history are cached.

An intermediate candidate reduced SELECTs to5834 but was slower locally because rebuilding its more complex expression graphs added overhead. It is retained, not hidden. Reusable **immutable SQL structure** now uses fresh bound parameters on every execution, eliminating repeated graph construction/cache-key traversal; this is not a row/decision cache. Differential full-transaction tests compare six-poll sequences across five vendors and normal/weak/timeout/stale/missing/invalid data with the exact baseline. Fresh-row, cutoff, concurrent parameter, SKIP LOCKED/fencing and large-identifier tests protect equivalence. Network-link reference caching was not adopted: its concurrent association freshness was not established.

## Controlled comparison and strict acceptance

CI builds a pinned415125e application control with only the same benchmark/profiling overlay and current security Dockerfile/lock. It compares OS/Python package-manifest fingerprints with the candidate and retains exact image IDs, source/overlay hashes and all diagnostic rounds. The control is **not an approved release** and is never installed. Old packages/security floors are never restored for speed. Separate control/candidate sampled runs cannot replace standard or sustained acceptance, regardless of timing.

The original standard profile remains three independent repeats of250/500/1000devices,six rounds each:all18 measured1000-device rounds must be<=15seconds. Additional soak:60real-clock rounds,1000devices/40POPs,30-second cadence,60000samples/unique receipts. Both final push **and** PR workflows must pass independently. Preserve2ms synthetic transport,8threads,pool10,backend2CPU/768MiB,PostgreSQL2CPU/1024MiB,persistent **ext4** database/outbox volumes,fsync/full_page_writes/synchronous_commit and3000file/directory fsyncs per1000-device round. No RAM-backed replacement, extra resources, GC disabling, workload reduction, changed target or omitted slow round.

Per-round integrity probes occur after the unchanged timer and verify exact cumulative samples/receipts,zero due/leased/outbox backlog and returned pool connections. Existing unique-receipt and recovery assertions remain. Read-only EXPLAIN ANALYZE/BUFFERS captures history/receipt and actual combined/materialized plans **after all measurements**, not as a warm-up. No index or migration change. Sustained journals persist after each round and are retained on failure. Existing interrupted-worker/outbox replay and actual Ubuntu reboot/second-host recovery suites remain mandatory.

Local Docker volumes are overlay, not qualified ext4; local sampled timing is diagnostic only. It is never presented as strict durable acceptance or hardware certification. Final CI artifacts provide ext4, exact tested PostgreSQL derivative and resource evidence. Every local diagnostic experiment and its limitations are retained; final numerical acceptance and all13job conclusions belong to the exact-SHA PR ledger and retained artifacts, not an unexecuted source claim.

## Results and remaining gates

See [ROOT-CAUSE.md](ROOT-CAUSE.md) for the executed first-candidate failures977/978,the growing validator CPU cost,controlled metadata optimization,all repeat measurements and remaining storage uncertainty. Full failed CI artifacts are retained in attempts/. This candidate does not cache or omit historical telemetry. Final post-correction results must be reconciled in [PR144](https://github.com/treichhart1/nwo-noc/pull/144).

Executed local regression evidence: backend unit suite1736passed/1209skipped (database-dependent cases require their separate PostgreSQL job); latest focused actual PostgreSQL differential/reliability/diagnostic suite103passed. Required static analysis passes; Bandit retains76reviewed results,zero unreviewed andzero HIGH. These functional checks do not establish performance acceptance. CI explicitly includes the new differential and diagnostic tests in its PostgreSQL regression job. No advisory suppression or static-analysis waiver was added.

Initial candidatec048c91 push975/PR976 independently passed Python/npm vulnerability audits but their dependency jobs failed retrieving pinned historical NOC119 artifacts with HTTP503. The original archive remains available and its independently retrieved SHA256matches6db763a917fd36ac58cd467e425e9b6103b72e2fa2661e8ba4fd8082568f9a50. A bounded read-only download helper retries only429/5xx/timeouts, never403/404 or content/digest failures. Partial downloads cannot become evidence; existing files are not overwritten. All existing pinned archive hashes and historical failure assertions remain unchanged. Original workflow outcomes remain in the PR ledger.

Source status is **NO-GO pending executed final acceptance**. PRODUCTION-BLOCKERS.json preserves all inherited vendor-native, licensing/Redis, signing, actual VPN/MFA/scanner, equipment/provider documentation and physical off-site recovery gates. Per-workflow readiness may mark the monitoring row PASS only after both of that workflow's strict gates pass; global reconciliation additionally requires the final push and PR to pass. CI success does not grant production or live-pilot GO and cannot prove future performance on real equipment.

Artifacts: pilot-performance-evidence/{control-source.json,control-sampling.json,candidate-sampling.json,benchmark.json,soak.json,soak.rounds.jsonl,readiness.json}; original failures remain. Security/SBOM/license,actual GUI and independent VM artifacts use the existing gates. Final source SHA, complete before/after rounds, CPU/GC/SQL/transaction/fsync/checkpoint/memory profiles, sample/receipt counts and all job/artifact links will be recorded in the new stacked draft PR. No unrelated GUI feature, migration or integration activation is introduced.
