# Performance investigation and remaining qualification

Retain all original18standard and60real-clock sustained rounds in both final workflows.1000devices/40POPs,2ms transport,8polling threads,pool10,2CPU/768MiB backend,2CPU/1024MiB PostgreSQL,ext4 persistent database/outbox,fsync/full_page_writes/synchronous_commit ON,all samples and unique receipts,maximum15s every round. No resource/workload/threshold change is introduced.

The1043 mature depth2000 first round15.554s has16.637s process CPU,~1281.7ms GC,4432INSERTs versus2032steady-state and5834SELECTs. Inclusive concurrent alert/storage/fsync/commit durations overlap and cannot be summed. No throttling was recorded for that round. Many initial alert inserts are real work, not permission to skip evaluation. Subsequent depth2000 rounds12.066–14.481s do not invalidate the slow first round. It is not established that runner contention is the cause.

Controlled pure-function comparisons retain20alternating pairs, the exact e9d121a baseline rules and original grouping oracle. They isolate avoidable allocation/median/grouping costs. Full application throughput, storage, query/transaction and combined-workload improvement remains unqualified until exact-image evidence executes. Application-source changes invalidate old derived monitoring projections by design: bounded reviewed backfill or original raw fallback is mandatory. See ../NOC-140A/BACKFILL.md. Raw history is never truncated.

Reproduce local function diagnostics from repository root using the locked Python test environment:

```sh
PYTHONPATH=backend:backend/tests python docs/release/NOC-140B/evidence/history_rule_profile.py
PYTHONPATH=backend:backend/tests python docs/release/NOC-140B/evidence/history_grouping_profile.py
```

These require ordinary application test environment variables and write diagnostic JSON only; never use production credentials. They are not durable acceptance.

## Genuine six-hour executor

Current observed rejection: `Qualified executor requires enforced cgroup v2 limits and at least four CPUs`; Docker driver `none`,3CPUs,VFS. Workspace overlay is not persistent ext4. The command exits2 without creating a qualification test. No memory/CPU enforcement or real six-hour elapsed duration can be claimed. Querying repository self-hosted runners returned403 `Resource not accessible by integration`, so no suitable alternate executor has been verified. GitHub-hosted six-hour lifetime cannot fit six actual monitoring hours plus image setup, million-row preparation and final verification.

Use a separately authorized **disposable isolated** executor, not a production server. It needs supported Docker with cgroupv2/systemd or cgroupfs,at least4CPUs,actual ext4 database and outbox volumes, sufficient persistent disk/RAM for images and1000pre-existing rows per1000devices, and lifetime longer than setup+21600measured seconds+verification. Exact source checkout must be clean and image source/runtime verified. Scan exact images, preserve full SPDX/provenance and zero-HIGH/CRITICAL gate before execution. Do not provide paid/live credentials.

```sh
python scripts/release/qualified_environment.py
python scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/mature.json --mature-diagnostic
python scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/six-hour.json --six-hour-diagnostic
```

Image names and private output directory are explicit disposable-controller inputs. The driver resolves immutable IDs, verifies source and records actual filesystem/cgroup proof. It executes721real-clock rounds with at least21600s elapsed, preserves the original100-sample analysis window and complete million-row retained history. Retain every progress journal, CPU/GC/SQL/query-plan/resource/pressure/checkpoint/commit/fsync observation and slow round. Runtime cgroup proof is read from the actual poller, not a substitute probe container. A failed prerequisite or any slow round preserves NO-GO.

Separate combined-workload qualification still must execute500/1000/2500 approved canonical mappings alongside the original monitoring workload, mature history, support activity, bulk four-GET shaper fixtures, health requests, shared outages and canonical tickets. Report end-to-end freshness/latency, resource isolation, pool/backlog/integrity and database growth. Do not relabel the isolated capacity tests as this experiment. Existing matched mature support diagnostics remain active in CI and are retained separately.

## Combined diagnostic implementation

`app.monitoring_combined` now runs the actual original scheduler against1000devices/40POPs with1000pre-existing samples/receipts per device, separately at500/1000/2500 canonical customers. A bounded companion uses the **same schema and same backend2CPU/768MiB limit**: one workload driver,one bounded ASGI request worker,one separately bounded DB connection,ten-second health/support requests and300-second read-only four-GET bulk shaper fixtures. The original polling pool remains10 and the eight collector threads/workload are unchanged. No additional monitoring devices,samples,jobs or receipts are inserted by the companion.

The companion executes actual set-based health projections, recorded shared-outage associations, deterministic support diagnostics/guidance and the canonical confirmed/reused trouble-ticket function. It calls the actual private ASGI routes with real JWT/role validation and ordinary freshness clocks. It does not call live AI,paid providers,publicInternet endpoints or the SMS network. Those component boundaries are explicit; the existing20-peer support outbox/provider fixture remains separately exercised by original standard/sustained/matched-support tests. The new diagnostic is not a public HTTP-abuse capacity certification or live AI load claim.

```sh
python scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/combined.json --combined-diagnostic
```

All three profiles require60real-clock rounds each,original durability,actual ext4,actual runtime cgroup proof,exact image/source verification and maximum15s every round. The dedicated verifier rejects partial collections,missing cycles,unreconciled customers,duplicate tickets,leaked connections,missing samples/receipts,insufficientfsync and any slow round after retaining evidence. It cannot replace standard,sustained,mature or six-hour acceptance. A separate push workflow builds and scans one immutable image pair,transports that same pair with checksums to three independent150-minute executors,and aggregates all180rounds only after each60-round profile passes. The original13-job workflow and300-minute host budget remain unchanged. The additional workflow is not a substitute for either final main workflow or six-hour qualification.

Local shared-schema PostgreSQL companion checks passed all three500/1000/2500 profiles and the isolation/bounds rejection test (4passed). These short component checks include the real private HTTP routes but are not the three full concurrent monitoring executions; final combined evidence remains pending. The existing package qualifier now additionally requires a passing exact-source combined report,its source tree and actual scanned image identities. Missing combined evidence cannot produce rc.2.

The separate combined mode declares a fixed60-minute future fixture start before preparing retained history,then waits in bounded chunks for that start. Preparation overrun fails before timing. This permits real-clock authenticated ASGI dashboard requests and preserves a populated analysis window without shifting or rewriting any historical timestamp. Initialization and alignment wait are reported separately from the60measured rounds. Original standard,sustained,mature and extended clock behavior is unchanged. Combined journals label every round with its500/1000/2500customer profile,including a partially completed failing execution. Local development runs across source edits are retained as unqualified debugging,never baseline/candidate qualification.

The fixed preparation/alignment budget is60minutes,declared before seeding; it is not an extension of the15-second measured-round target. Measured runtime remains60real-clock rounds per capacity. Waiting avoids rewriting synthetic raw timestamps or testing a stale/future dataset and does not replace original immediate-after-preparation mature diagnostics. The initial local six-round development run used unqualified storage/unverified limits and a pre-correction clock: its first500-customer profile retained6rounds,18.137/19.6195/22.182seconds minimum/median/maximum,all6over15. Those measurements remain failures in diagnostic scope; none is claimed as accepted or discarded.

## Supplemental workflow and evidence collection

`.github/workflows/noc140b-combined.yml` runs on the final branch push. Its producer builds the existing Dockerfiles,requires complete zero-HIGH/CRITICAL scans,SPDX and provenance,and exports checksummed test-only images. Three independent150-minute jobs load that exact same pair,verify identities and execute500/1000/2500profiles. An aggregate job validates all180rounds and each actual resource proof,requires identical image/source/workload identities,and retains `noc140b-combined-workload-evidence`. Individual reports,journals and failed profiles remain separate artifacts. The producer security/SBOM artifact is `noc140b-combined-image-security`. Original main CI remains13jobs with its original300-minute host budget; supplemental results do not replace it.

The preparation anchor is60minutes in the future,declared before seeding. Actual preparation plus alignment wait is excluded from and reported separately from the60real-clock measured rounds. It preserves unmodified synthetic history timestamps and the original populated analysis window while actual ASGI routes use their ordinary current clock. No production freshness bypass or injected public API clock exists. An overrun fails before timing; it does not discard a measured slow round. The temporary test image transport is not a production signed release or registry publication approval.

The completed unqualified initial development experiment retained all18rounds (six per capacity):500customers18.137/19.6195/22.182s with6slow;1000customers15.317/16.1135/16.587s with6slow;2500customers14.111/14.831/15.829s with2slow. Every profile preserved1006000total samples and unique receipts,including6000new observations. All14slow rounds remain explicit failures. The source evolved during preparation and its fixture clock/HTTP coverage was subsequently corrected; it is neither a controlled comparison nor qualified container evidence. Complete reports,journals and initial source fingerprints are retained separately. No experiment was stopped or slow measurement removed.
