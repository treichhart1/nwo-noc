# NOC-140A — monitoring scalability investigation (NO-GO)

Baseline: draft PR146, `b01514ff4a119005a1967dc710d8dc83e3c9a96c`. Correctness oracle: accepted NOC138A `27b55a7f9115173378cc52fe6af264c66f8cb62b`. This source checkpoint is not final qualification. Actual final commit/workflow/artifact identities and every executed measurement belong in the final PR ledger. Do not install, deploy, merge, enable integrations or submit FCC records.

## Confirmed baseline and investigation

Authenticated GitHub metadata rechecked on December6 confirms push987 (`47540228458`) succeeded and PR988 (`47540232042`) failed, both first attempts at the baseline commit. See preserved NOC140 reports and raw artifacts; no historical failure is removed or reclassified.

|Baseline measurement|Min/median/max seconds|Slow rounds|
|---|---|---|
|987 standard18|5.885 /6.6125 /7.332|0|
|987 sustained60|6.675 /8.327 /9.579|0|
|988 standard18|9.471 /10.527 /11.705|0|
|988 sustained60|9.623 /14.446 /18.262|27|
|987 separate120-round diagnostic|5.559 /9.4895 /12.703|0|

PR988 first10/last10 median11.4695→17.362s; first/last CPU11.616→20.586s. Historical vector calls1000→60000 while SELECTs remained5834. A query count is not its rows, JSON bytes, deserialization, validation or allocation cost. The reader repeatedly reconstructed the same immutable historical facts through the full radio/microwave validators. Required baseline/window calculations still need all selected observations; discarding those observations is not a correction.

The successful push used EPYC9V45, the failed PR EPYC7763. Same package-version inventories do not establish identical execution environments or binaries. CPU models/frequency, cgroup throttling, pressure, GC, process/thread CPU, SQL/commit/fsync and pool evidence remain in full reports. Hardware difference is a measured covariate, not permission to waive the failed result or a controlled proof of its sole cause.

## Candidate implementation under qualification

One additive migration,0038, preserves every byte of all37 historical migrations. It adds five nullable per-sample derived/guard fields and a nonunique `(job_key,sample_id)` receipt lookup index. Original receipt uniqueness, advisory/device/transaction locks, savepoints, fsync, synchronous commit, raw data and outbox ordering remain unchanged.

Recognized typed facts are derived through the accepted validators when the raw sample is inserted, within the same transaction. No rule result, baseline, freshness decision, approval or network status is cached. On every insert or update a PostgreSQL trigger maintains the actual raw/derived digest and validator identity. A CHECK independently verifies those values after all BEFORE triggers, failing closed if the guard is absent, disabled or incorrectly ordered. Historical reads compare the independently captured validation digest with this write-enforced guard, the canonical observation time and source validator identity; they no longer hash full raw JSON per read. Valid projections return compact facts; absent/changed/incompatible projections use original raw parsing. Rules and baseline calculations still run over the original100-observation/one-day window, in the original order. Unsupported or malformed raw data retains its original path. This is not raw-history retention truncation.

Validator identity includes application source, dependency lock, Python and Pydantic runtime versions. Source/runtime upgrades invalidate old derived facts; they cannot silently reuse stale projections. There is no process-resident history cache or warm-state dependency. Derived shape corruption falls back to raw data. Facts reconstructed for consumers are detached, with canonical sample identity and observation time.

Backfill is bounded to500 locked rows per transaction, read-only by default, explicitly enabled with `--execute`; it changes only derived columns using bound SQLAlchemy values. See BACKFILL.md before use. Raw payloads, timestamps, IDs and receipts remain authoritative. Older installations require reviewed backfill or gradual legacy fallback; an unbackfilled installation is not silently claimed to have optimized performance.

## Correctness and diagnostic evidence

Differential tests load the exact accepted138A source, compare historical facts and complete alert states/evidence for mixed valid, malformed, missing and stale observations, context/uptime resets and recovery. Existing snapshot/receipt/concurrent-worker/lease/outbox tests remain. Additional tests cover source/time/version invalidation, corrupt derived shapes, rollback, detached results, actual new Python process reads and bounded backfill. All original migrations are checked byte-for-byte.

Latest local focused execution:164 tests passed in102.20s, including the guard/insertion-hook/time-zone safety cases, real PostgreSQL, history equivalence, diagnostics and package qualification. Exact static inventories pass:77 application and25 installer results reviewed,0 unreviewed/0HIGH. Final workflow results must still be taken from the final head, not inferred from this checkpoint.

The first local exploratory standard run retained all18 rounds:12.433/13.5395/17.302s,2 over15s. It used overlay storage and overlapped prototype checks, so it is neither formal ext4 acceptance nor a controlled speedup. Two initial mature control attempts retained their fresh-data rounds but failed in a new diagnostic seeder because PostgreSQL needed explicit integer casts for generate_series. The casts and a five-device-family PostgreSQL seed/backfill regression were added; stderr retention was corrected. Those failures remain evidence, not accepted mature results.

A corrected controlled comparison uses identical measurement/seeding code, packages, CPU/memory/pool/transport settings and the same local PostgreSQL image; the old application/model is from the exact baseline and the candidate differs in derived facts/indexing. Measured rounds are sequential, with no concurrent builds or test suites. Brief correctness tests ran during the excluded 2000-depth preparation stage; its preparation timing is consequently not a controlled speed comparison. Local overlay and cached PostgreSQL16 are explicitly diagnostic, not a substitute for CI's ext4 and approved PostgreSQL security derivative. Preserve all results, including setup/backfill costs and failures.

## Mature and long-duration profiles

Separate mature diagnostics include0,60,100,1000 and2000 pre-existing samples **and receipts per device**. Legacy-format retained rows are created from validated steady synthetic fixtures with matching observation/receipt timestamps. The real bounded backfill runs before measurement, and its duration/counts are reported. Full raw history remains; existing analysis-window semantics are unchanged. Every measured poll still collects1000 devices across40POPs, creates all samples/receipts and evaluates alerts.

The original18 standard and60 real-clock sustained gates retain their maximum15s,8threads/pool10,2ms transport, backend2CPU/768MiB and PostgreSQL2CPU/1024MiB, persistent ext4 and full durability. The existing120-round diagnostic remains separate. Additional diagnostics are rejected by both original acceptance validators even if relabeled.

`--six-hour-diagnostic` targets721 real-clock rounds:720 scheduled30-second intervals plus final processing, at least six actual monitoring hours. It starts with1000 retained samples/device, records preparation separately, and retains all721000 new samples/receipts in addition to the million seeded pairs. It verifies an exact clean source checkout against the immutable tested backend's source hashes before running. No actual execution is claimed until complete report/journal evidence exists. A controller must permit more than six hours including preparation; no actual Proxmox access is necessary. See DIAGNOSTICS.md.

## Release packaging and production gates

Frozen rc.1 and its historical evidence remain unchanged. New packages default to `noc-140a-unqualified`. rc.2 requires authenticated metadata for two independent first-attempt exact-head workflows, all13 jobs successful in each, completed exact-source mature-data integrity/performance evidence, and completed exact-source long-duration integrity/performance evidence. It is still a controlled-test source package, never production signing or deployment authorization. Reuse the existing source-history, SPDX, scan/provenance, checksum and guided-installer utilities.

Native vendor findings, Redis/dependency/GIS/Fabric licensing, production signing and registry approval, actual VPN/MFA/TLS/scanner definitions, hardware/provider acceptance, owner visual review and physical off-site recovery remain open. All30 features,42 GUI views/themes, APIs, WordPress interfaces and FCC safeguards are preserved. Vendor review is in VENDOR-REVIEW.json; five gcc14/Noble advisory rows still say Vulnerable and no supported fixed revision is established. No native findings are suppressed or security floors reverted.

## First candidate workflow corrections

Push989/PR990 at3d845686cc34576c1cfbb5753a072a1d29d7293a are retained,
not rerun or called final acceptance. Their dependency gate detected30 newly
published filelock4.2.10 advisories (5MEDIUM/25LOW), all in audit tooling.
Official advisory ranges and PyPI metadata establish supported4.3.0 fixes;
only that audit-lock entry and its official wheel/sdist hashes changed.
Hash-enforced installation and dependency consistency passed. A fresh complete
runtime/test/audit source audit checked85 packages and found0 known
vulnerabilities. See FILELOCK-SECURITY.json. This is not a new container scan.

The host-package installer correctly refused its stale synthetic approval
manifest's0037 head against the actual0038 image. Updating the acceptance
fixture to0038 preserves exact-head enforcement; no installer bypass was added.
Backend and migration jobs passed; remaining conclusions must come from the
complete workflow ledger. No performance result is inferred from a job which
failed before benchmarking.
