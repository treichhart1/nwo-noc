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

## Completed diagnostic comparison and correction checkpoint

Complete raw reports, including failed and aborted attempts, are archived under
[evidence](evidence/SHA256-MANIFEST.json), compressed losslessly with SHA256
identities. `CONTROLLED-INVESTIGATION.md` states the local filesystem, nested
cgroup and excluded preparation limitations. These are not formal acceptance.

|Retained samples/device|Baseline median / max s|First prototype median / max s|Write-guard prototype median / max s|
|---|---|---|---|
|0|12.240 /12.827|13.3165 /13.963|14.067 /14.612|
|60|18.020 /18.908|16.5835 /17.253|16.0775 /17.972|
|100|22.881 /23.515|18.011 /19.084|17.822 /19.282|
|1000|22.809 /24.333|19.2525 /20.349|17.487 /19.517|
|2000|23.566 /24.739|22.627 /28.366|20.0955 /21.737|

Every profile has six rounds, all preserved. Each implementation has24 slow
mature rounds; none is relabeled PASS. Fresh-data overhead increased, while
retained-data CPU work decreased. The guard prototype's CPU medians at100,
1000 and2000 samples/device are17.7075,17.5265 and19.7735s respectively.
That residual increase is not fully explained or attributed solely to CPU model.
Plans use the device/time index, limit historical results to the unchanged100
observations, and use the new job/sample receipt index. Full plans, allocations,
GC, SQL, commit/fsync, memory and sample/receipt counters remain in raw reports.

Historical vector reconstruction still runs for every selected observation.
Only repeated full typed validation is replaced by verified derived facts;
all rule, baseline, freshness, uptime/context and alert evaluations remain.
The construction microprofile is separately labeled, never full polling capacity.

PR992 at19c3e115dc41245c301a84030de33301c470febc passed the original18 standard
rounds (7.186 /8.147 /8.849s min/median/max) and60 real-clock sustained rounds
(6.768 /8.3775 /9.830s), preserving60000 samples and receipts. CPU: EPYC9V45.
First/last10 medians were7.4295/9.327s; first/last process CPU8.273/10.484s.
Push991 also passed both original gates, with its full diagnostic job still
running at this checkpoint. These do not establish final complete CI success.

PR992 finished11 jobs successfully and failed RF PostgreSQL integration plus
its downstream offline gate. PostgreSQL tests themselves passed; the original
500/1000-device RF API benchmark then found an orphan guard function after
metadata dropped its tables. The correction pairs table teardown with an
exact-definition-checked function drop, without CASCADE. A regression first
reproduced the leak, then verified cleanup and preservation of an unrelated
function. The unchanged500/1000-device RF benchmark passed locally afterward.
Latest focused suite:165 passed; full local discovery1845 passed/1276 skipped.
Final CI must still verify this correction; skipped tests are never passes.

Current19c exact-image scans have65 backend findings (60MEDIUM/5LOW/0HIGH/
0CRITICAL), with0 findings in frontend/PostgreSQL/Redis. Seven additional native
rows, official sources and pending vendor dispositions are recorded in
VENDOR-REVIEW.json. No supported Noble fix was established for those additions.
The host artifact honestly labels its builder `local-unverified` because sudo
omits CI metadata; it is not production attestation. Production signing and
independent trust remain mandatory.

The final source and workflow/diagnostic ledger is maintained in
[draft PR147](https://github.com/treichhart1/nwo-noc/pull/147). This checkpoint
cannot authorize installation. No rc.2 has been prepared; the actual six-hour
run and final-head complete workflows are still required. Preserve NO-GO.


## Immutable input sealing before final qualification

Additional real PostgreSQL tests reproduced two adapter edge cases: a custom
JSON encoder could rewrite raw telemetry or derived facts while the old SQL
seal was encoded through that same adapter. The final producer instead captures
immutable standard JSON, validates a private canonical parse, and binds only the
captured SHA256 bytes. Backfill independently captures the validated projection
text before its JSON adapter. Actual database bytes still pass the trigger and
CHECK; any changed encoding/value causes raw fallback, never stale fact reuse.
No raw telemetry is rewritten. Original ORM serialization failures retain their
original path. Default Unicode encoding and alternate encoders are covered.

This removes per-insert SQL expression construction, duplicate wire payloads
and redundant deep copies without bypassing any historical profiling wrapper,
validator or alert. The unprofiled same-interpreter alternating ten-pair
microdiagnostic retained every result:1000 constructions median CPU0.248776s
before/0.060495s after, with identical facts. It excludes database/network and
must not be presented as a full polling speedup. Profiles and raw measurements
are in evidence/IMMUTABLE-SEAL-MICRO.json and the compressed evidence manifest.

Final local checkpoint:170 focused tests passed in48.43s; full discovery1845
passed/1281 skipped in22.74s. Static review remains77 application/25 installer
findings reviewed,0 unreviewed/0HIGH. The five normalization dependency files
are byte-identical to accepted NOC138A; differential tests use that source under
the current security-maintained runtime, not an old unpatched image.

The earlier mature-data tables describe the explicitly identified prototypes,
not this later immutable-seal source. Final-head CI, mature-data measurements
and the actual six-hour journal must be read from PR147's qualification ledger.
No pending or skipped test is promoted to PASS and production remains NO-GO.

## Diagnostic image binding

Qualification now requires immutable backend/PostgreSQL identities in both
mature and long reports. Package assembly requires those actual identities in
hash-verified raw scan/SPDX indexes and matching-source build provenance; a clean
summary for an unrelated image cannot qualify the run. Five negative tests
cover unscanned or mutable identities. Packaging/qualification tests:39 passed;
full local discovery1850 passed/1281 skipped. No original performance or security
threshold changed. A cached local PostgreSQL diagnostic cannot substitute for
an unbuilt/unscanned security derivative. The selected cloud's Alpine host
request did not take effect after runtime replacement; final CI remains the
source of exact rebuilt-stack installation/recovery evidence.
