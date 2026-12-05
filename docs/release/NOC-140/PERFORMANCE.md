# Durable monitoring and extended diagnostic

## Verified NOC139 baseline

|Run|Standard18 min/median/max(s)|Sustained60 min/median/max(s)|Over15s|
|---|---|---|---|
|983|7.122 /7.8185 /8.378|7.144 /9.9335 /12.058|0|
|984|7.379 /8.189 /8.929|7.461 /10.217 /13.465|0|

Every raw round and JSONL journal is retained in NOC139/final-evidence; all historical failed NOC138/138A runs remain preserved. Standard workloads retain all250/500/1000-device records, with18 measured1000-device rounds. Each sustained run retained60,000 samples/unique receipts,3000 per-round file/directory fsync calls,5834 SELECTs per measured1000-device round, pool peak8 and ending checked-out0.

Baseline growth remains observable: first10/last10 median process CPU seconds were9.3415→12.9405 (983) and9.631→14.231 (984). RSS grew130104→143044KiB and129932→143568KiB. Later rounds have more retained history within the existing100-sample/one-day query window. Constant query counts do not imply constant bytes returned or normalization work. This association is not proof of a leak or a sole causal explanation; preserve CPU/GC/ORM/SQL/fsync diagnostics and do not blame the runner without evidence. No history truncation, unsafe caching or security rollback is justified by these figures.

## Separate120-round real-clock diagnostic

`app.monitoring_extended` reuses the exact durable scheduler benchmark with1000 devices,40POPs,2ms synthetic transport,8 threads/pool10, backend2CPU/768MiB, PostgreSQL2CPU/1024MiB and persistent database/outbox. It executes120 rounds on the existing30-second real-clock schedule (approximately60minutes), retaining120,000 samples and receipts and going beyond the existing100-sample recent-history bound. No telemetry is discarded; the bound is unchanged existing analysis semantics, not a new retention limit.

Only this diagnostic adds per-round, outside-timing database-size and actual recent-window row-count observations, scheduled start delay and processing-over-interval evidence. Existing CPU/RSS/GC/ORM/SQL/commit/fsync/pool/backlog/duplicate/missing sample diagnostics and query plans remain. All phase times are inclusive/concurrent; do not sum them as wall time. Disabled PostgreSQL timing counters mean unavailable, not zero I/O latency.

```sh
python3 scripts/release/pilot_benchmark.py \
  --backend EXACT_LOCAL_BACKEND_IMAGE --postgres EXACT_LOCAL_POSTGRES_IMAGE \
  --output /PRIVATE_EVIDENCE/extended.json --extended-diagnostic
```

Those two image references and private output path are operator inputs, not credentials. The driver resolves immutable identities before execution and creates only owned disposable resources on an internal-only network. Use a disposable lab/CI host with persistent ext4 for meaningful storage comparison; local overlay runs are diagnostic and cannot certify ext4 acceptance.

The push workflow runs this separate diagnostic **after** unchanged standard and sustained acceptance. The PR workflow still independently runs all original18+60 rounds; it does not duplicate the additional60-minute diagnostic. Host job wall-clock allowance is extended to180minutes; CPU/memory/storage/thresholds are unchanged. Failures retain available report/journal data. Integrity/backlog/connection errors fail the job; latency over15seconds is preserved and reported as a diagnostic limitation, never transformed into an acceptance PASS.

`--extended-diagnostic` is mutually exclusive with `--require-target`, `--soak` and stack profiling. Reports are explicitly `target_status: NOT TESTED` with separate diagnostic integrity status. Both original acceptance validators reject extended evidence even if someone relabels/truncates rows. Differential gate tests verify this boundary.

## Final results

Final NOC140 push/PR18+60 results and the push120-round diagnostic must be read from the final commit's `pilot-performance-evidence` artifacts and PR ledger after execution. They are **NOT TESTED at this source checkpoint**. Compare first/last cohorts and window saturation, DB bytes/sample, CPU/RSS slope/plateau, SQL statement counts, pool balance, scheduler delay, backlog and all sample/receipt assertions. Preserve every slow round. Report any long-history limitation explicitly; a finite synthetic pass is not a production capacity or indefinite stability guarantee.
