# Projection-reader continuation — unqualified until final acceptance

Continue PR154, preserving its tested0c8ba80 source, every earlier failure and
the original88135f12 baseline. New feature development remains frozen.

## Measured problem and selected correction

The earlier same-thread diagnostic identified repeated driver JSON loading,
Python projection shape/finite checks, result materialization and allocation in
the full100-sample alert-analysis window. These are contributors, not a proven
sole cause of historical CPU-heavy and storage-heavy excursions. Customer count
alone did not explain them; the existing matched240-round Intel experiment did
not reproduce the failing profiles or prove isolation reduced aggregate work.

The selected correction returns **immutable JSON text** for the already guarded
PostgreSQL projection column. The existing locked pydantic-core2.33.2 dependency
parses and validates it in one pass into fresh point/metrics dictionaries.
Timestamp and source identity are attached to those newly created points.
There is no mutable trusted marker, observation cache or cross-transaction state.
Every call parses and validates again; modifying a returned metric cannot affect
the next read. Only a compiled schema and immutable JSON key strings are reused.

The exact source validator, timestamp and database digest expressions remain
unchanged. Version1 storage, all raw telemetry, the100-sample analysis window,
all alert evaluations, locks, savepoints, commits and filesystem fsyncs remain.
Unsupported native representations use the original stdlib decoder and guard
algorithm, including large integers, unusual legacy statuses and nonfinite
contexts. In particular, stdlib NaN identity must remain unchanged: silently
normalizing it could introduce false context resets. Invalid derived shapes
still trigger the canonical raw reread in the same transaction.

No dependency upgrade, migration, public API, GUI or native collector change.
Changing application source changes the existing validator identity: old tagged
projections deliberately fall back to raw telemetry until the **existing bounded,
transactional projection backfill** runs. Do not reseal old facts, bypass guards,
delete raw records or claim steady-state performance before preparation completes.

## Predetermined controlled experiments

Two separate A–B–B–A experiments ran sequentially on the same Cloud executor
(AMD EPYC9V74); no experiments overlapped. Each trial used the original1000
devices,40POPs,8threads,pool10,2ms transport,100 retained samples/device and6
complete measured polling rounds. This diagnostic populates the existing analysis
window; it is **not** a replacement for the required1000-depth/60-round combined
qualification. Cloud has3CPUs, unenforced container limits and overlay storage.
**None of these local timings constitutes qualified15-second acceptance.**

The first experiment used frozen intermediate objects. It showed a modest CPU
benefit but required extra object allocation and complexity; it was not adopted.
Its24 measured rounds, including slow baseline rounds, remain retained.

The second experiment used the simpler one-pass reader now selected:

| Reader trial | Mean poller CPU seconds | Wall maximum seconds | Above15s |
|---|---:|---:|---:|
| A1 baseline |13.2735|14.368|0/6|
| B2 one-pass |11.9793|15.129|1/6|
| B3 one-pass |11.4383|12.418|0/6|
| A4 baseline |12.7420|13.722|0/6|

Across **all**12 baseline versus12 candidate rounds, mean CPU13.00775→11.70883
seconds (9.986% reduction); median CPU13.04→11.4625. Mean wall13.06417→11.79692.
The candidate's first B2 round was slower and15.129seconds: it is retained,
not discarded or excused. Thus these controls support a targeted optimization,
**not a claim that the complete performance blocker is resolved**. Sequential
timing still permits temporal host variation; there is no isolated-host guarantee.

Every trial retained all6000 new samples and unique receipts plus100000 seed
records. SELECT count stayed5834 per round. No history, alert work, durability,
resource setting or workload intensity was reduced. Full results, including both
experiments and reproduction source with credential binding externalized, are in
[projection-reader-control](evidence/projection-reader-control/SUMMARY.json).

## Correctness and security

Before adoption,10201 differential cases passed, including10000 seeded numeric
precision cases, malformed shapes, strict bool/integer distinctions, large
integers, nonfinite values, surrogates, legacy fields and detached results. The
experimental reader also passed113 existing PostgreSQL projection/snapshot tests.

The adopted source passed2121 backend tests (1409 environment-dependent skips),
330 focused PostgreSQL/projection/history/grouping/snapshot differential tests,
and16 new reader tests against the frozen0c guard algorithm. These suites overlap;
do not sum them as separate unique cases. Ruff undefined-name checks passed.
Static review retained77 findings,0unreviewed,0HIGH. Source locks remain55runtime,
60test,33audit dependencies,72immutable action uses and6primary image pins.

All NOC138 security floors and the verified Go1.27.5 PostgreSQL helper update are
preserved. Historical vendor-native, licensing, signing and live-acceptance risks
remain open. Fresh exact-image scans and all original/new workflows are required
for this source; the0c scans and green original workflows are **historical**, not
verification of the continuation.

## Remaining acceptance — NO-GO

The0c source had88/360 combined rounds over15s; mature12/30, mature+support18/30,
extended14/120. Preserve all of them. The new source requires both full independent
500/1000/2500customer executions,60rounds/profile, and every original18standard/
60sustained round at unchanged resource/durability settings. Keep every new result,
including failures. No unchanged retry-until-pass strategy.

Qualified six-hour execution remainsBLOCKED,0measuredhours. The existing
[runner procedure](RUNNER-SETUP.md) and fail-closed kit remain applicable. Preparing
an isolated executor is independent of production access or deployment approval.
Do not issue approvedrc.2 or authorize installation while any required gate fails
or remains blocked. Native providers, equipment, customer communications and FCC
submission remain disabled/unexecuted.

### Pre-qualification malformed-text correction

Four additional negative cases demonstrated that malformed text initially raised
a JSON parser exception instead of `InvalidProjection`. The reader now preserves
that canonical-raw-reread signal without exposing payloads. The four before-fix
failures and sixteen after-fix reader passes are retained in the control evidence.
Workflows1063/1064 and supplemental8 were superseded for this concrete correction
before timed monitoring rounds; cancellation and partial results are retained.
No unfavorable timing prompted cancellation and no gate was weakened.
