# Durable monitoring investigation

This is software investigation evidence, not production capacity certification. Original NOC138 failures and all new failures remain retained. The final exact-SHA push/PR ledger in [PR144](https://github.com/treichhart1/nwo-noc/pull/144) is authoritative for subsequent execution. Do not infer a PASS from an optimization or a unit test.

## First controlled CI candidate:ea577010

|Run|Standard18 min/median/max seconds|Soak60 min/median/max seconds|Slow soak rounds|Jobs|
|---|---|---|---:|---|
|977 push|8.523/10.3685/11.822 PASS|9.078/13.921/32.467 FAIL|25|11PASS,2FAIL|
|978 PR|8.851/10.0355/10.771 PASS|8.873/12.733/16.411 FAIL|10|11PASS,2FAIL|

All18standard and60soak round measurements, diagnostic comparisons, query plans, CPU/GC/pool/checkpoint observations, journals and archive/file SHA256s are in attempts/RUN-977 and RUN-978. Both soaks preserved60000samples and60000unique receipts; returned connections, zero backlogs and exact per-device sample counts were checked every round. The host performance job failed; aggregate RF failure was downstream. No failed round is omitted or converted to a warning.

The initial read consolidation reduced SELECTs from7834to5834in every1000-device round. That resolves measurable redundant database work; it did **not** resolve sustained acceptance. The instrumented control/candidate comparisons are NOT TESTED for acceptance, regardless of timing. Other temporary-spool functional runs are also unqualified: run977 includes16.646s,with421ms fsync/370ms commit maxima and5.270s host full-I/O pressure. Their complete measurements remain in that workflow's RF job log.

## Distinct CPU and storage observations

Run978 late slow rounds48,51,53–60 consumed16.409–17.825process CPU seconds. Round60's alert/history processing alone consumed5.920thread CPU seconds; rule evaluation was0.388s. Its maximum GC pause was59.560ms,maximum fsync15.879ms,maximum commit33.448ms and host full-I/O pressure0.169s. Thus a multi-second GC stop or disk stall does not explain this late-round growth. History still contains every eligible sample; repeated complete validation becomes more expensive as history grows.

A separate, **single-thread** cProfile diagnostic repeatedly normalizes300real synthetic telemetry values,100times. It preserves JSON decoding and all original model validations. It attributes1.836million Pydantic model-field descriptor accesses to30,000normalizations,including repeated membership checks in radio/microwave provenance and availability validators. These are schema metadata lookups inside field loops,not additional monitoring evidence. The valid single-thread profile is separate from the earlier invalid threaded cProfile experiment,which remains retained and is never used for CPU attribution.

The correction snapshots each model's field dictionary **once per validation call**,reuses the same carrier field set inside that call,and constructs the same unit-scale dictionary once per radio validation. Every field,availability marker,source unit,finite-value check,original-value comparison and timestamp/profile constraint is still evaluated. No telemetry/projection/decision cache,no history truncation,no GC policy change,no schema change and no query/index/durability change is introduced.

Single-thread profiled CPU was4.7068s before/2.9602s after. Four alternating,unprofiled30,000-normalization diagnostics were:

|Pair|Before CPU seconds|After CPU seconds|
|---|---:|---:|
|1|1.986|1.389|
|2|1.946|1.395|
|3|2.007|1.387|
|4|1.984|1.377|

These measurements establish reduced validator work,not scheduler capacity or a guaranteed end-to-end percentage improvement. Raw times,profiles,source/script hashes,Python/Pydantic versions and the reproducible synthetic script are in diagnostics/. Run it with an explicitly isolated staging configuration and appropriate PYTHONPATH for each source revision;`--no-profile` disables profiling. It uses no database or network transport and is never acceptance evidence.

Run977 also demonstrates an independent storage-latency problem: round53 took32.467wall/16.642process CPU seconds,with maximum file/directory fsync6.046s,commit6.011s and14.903s host full-I/O pressure. Round5 had3.699s fsync/3.693s commit maxima. This proves observed synchronous I/O waits; it does **not** identify the responsible external process,physical device or universal cause. PostgreSQL checkpoint counters are retained,cumulative and potentially delayed; checkpoint write duration includes deliberate pacing and must not be interpreted as pure I/O stall time. They do not establish checkpointing as the cause of these spikes. No PostgreSQL or host-storage durability setting was weakened or tuned without evidence. Storage variability remains a release blocker whenever a qualifying round fails.

## Stability and correctness

Both failed soaks had0observed OOM events,balanced1034checkouts/checkins per round,peak8checked-out connections and0left checked out. RSS grew from129444to143092KiB(push) and129936to143480KiB(PR); tracked objects grew from roughly236000to239000while diagnostic reports/history accumulated. There was no recorded memory pressure. This30-minute observation does not prove an indefinitely leak-free process; all raw allocator/GC/memory counters remain available.

Forty provenance/availability differential scenarios compare the exact baseline validator methods with optimized methods,including malformed units,unknown fields,missing availability,nonfinite and Boolean originals. Five additional60-poll PostgreSQL sequences compare the exact baseline transaction outcomes across all five vendors,including uptime resets,mapping-context changes and a600-second gap. Full sample,receipt,alert,audit,attempt and job state are compared. Existing100randomized history/rule comparisons and concurrent fencing tests remain unchanged.

Executed after the validator correction:1785backend unit tests passed/1214skipped;84differential tests passed (44actual PostgreSQL transaction/locking cases and40validator scenarios);230additional vendor/reliability/history/gate regressions passed. New final full workflows are still required. Built control/candidate monitoring-module hashes now also must match their recorded sources,alongside matching package manifests.

Phase profiles are inclusive and overlap across threads. The combined history read now occurs in scheduler execution before alert processing; comparing that isolated alert phase with the control would therefore mix a phase-boundary change with actual work reduction. Compare end-to-end/process CPU and complete SQL evidence instead. The validator microcomparison executes the same normalization boundary in both versions.

## Acceptance and remaining risk

The final candidate must independently pass **both** final push and PR workflows:all18standard rounds and all60real-clock soak rounds<=15s,all60000soak samples/receipts,unchanged2ms/8threads/pool10/2CPU768MiB backend/2CPU1024MiB PostgreSQL/persistent ext4/fsync/full_page_writes/synchronous_commit. All13jobs remain mandatory. There is no blind retry to erase a slow round. Any final failure retains FAIL/NO-GO and its complete evidence.

Historical CPU frequency/scheduling and storage spikes are not universally explained by this one code correction. Final synthetic acceptance does not certify actual hardware or authorize production. Vendor-native security review,licensing,signing,real VPN/MFA/scanner,physical off-site recovery and live-equipment/provider acceptance remain separate inherited NO-GO requirements.
