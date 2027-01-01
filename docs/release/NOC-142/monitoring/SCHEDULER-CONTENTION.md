# MikroTik poll contention: root cause, correction and evidence

Baseline `0c97fcb351ab020a45e217987bd4d3829ffc14d4`, tree `75c87534f70f3a04e28514725bac30b9972aee1c`. Synthetic collectors and disposable PostgreSQL only; no equipment was contacted. **Production and LibreNMS retirement remain NO-GO.**

## Baseline qualification

Push run 1180 (`52156169422`) finished before any source change. With PR run 1181 (`52156176995`), all **26 of 26** required jobs passed on the baseline.

| Run 1180 profile | Rounds | Min / median / max seconds | Over 15 s | Classification |
|---|---:|---|---:|---|
| Standard | 18 | 7.372 / 7.9985 / 8.705 | 0 | Required gate PASS |
| Sustained | 60 | 7.556 / 8.4755 / 9.400 | 0 | Required gate PASS |
| Mature history | 30 | 7.340 / 9.7135 / 10.771 | 0 | Diagnostic, not acceptance |
| Mature history + support | 30 | 7.382 / 9.7425 / 11.772 | 0 | Diagnostic, not acceptance |
| Extended | 120 | 7.514 / 9.044 / 10.316 | 0 | Diagnostic, not acceptance |

Values are from the executing job's log. The raw artifact (`18003581549`) was not downloaded or rehashed: artifact storage is not reachable from this environment.

### Retained earlier failures

These remain failures. Later passes do not replace them.

| Source | Run | Failure |
|---|---|---|
| `de1931c` | push 1178, `52154103025` | Independent VM recovery: `Core TLS fixture telemetry/alerts deadline` |
| `e7de1fc` | PR, `52153562719` | Same check; RF release acceptance failed downstream |
| `92cf2b7` | push 1174, `52152411988` | Matched support-load diagnostic step failed; cause not established |

Both VM failures had two healthy RouterOS fixtures that did not each reach three samples and raise alerts in 210 seconds. Their attempt lists contain repeated `overlap_skipped` results. The next commit changed no monitoring code, so its passes did not show a correction.

## Root cause

1. `Runner` leased every due job, up to eight at once.
2. RouterOS reads share one transaction advisory lock (`860002`) and run one at a time. The lock attempt does not wait.
3. Every router that lost the attempt went through `fail()`. That increased its failure count, reset its success count, recorded a collection failure and delayed it by at least a full interval, although no request had been sent.
4. The winner and losers then became due at nearly the same time again, so the collision could repeat.

Three samples need two further intervals, about 122 seconds. One skip moves that to about 182 seconds; two skips exceed 210. The check therefore passed or failed by timing. Three consecutive skips also raised a false `collection_failure` alert.

The 1,000-device benchmark uses `synthetic` jobs, which never take this lock. It could not detect the fault.

## Correction

`backend/app/services/monitoring_scheduler.py`:

- `Runner` and `run_batch` lease at most one RouterOS job at a time, oldest due first. Waiting routers stay due, with no lease or attempt spent. Other collectors use the remaining worker slots.
- If the lock is still busy (another process, or another reader of the same device), the poll is **deferred**: retried after one second with its original slot, counts, alerts and last error unchanged. The attempt is stored as `lock_deferred`.
- While another process holds the lock, `Runner` probes once per second for the whole fleet, not once per router.
- A router deferred for a whole interval is recorded as an `overlap_skipped` failure, as before. A stuck lock still alerts.
- Whether the lane is free is decided from the worker's own running tasks, not from database leases. A crashed worker's unexpired lease does not stall other routers.

`backend/app/services/monitoring_health.py`: deferrals are excluded from `failures_24h` and the success rate, and reported in the new field `deferrals_24h`.

Unchanged: one RouterOS read at a time, eight worker threads, row and device locks, lease fencing, slot/receipt uniqueness, durable outbox replay, operator stop, `claim()` default behaviour, all other collector kinds, intervals, thresholds and database settings. There is no migration.

## Changed files

| File | Change |
|---|---|
| `backend/app/services/monitoring_scheduler.py` | Lane admission and deferral |
| `backend/app/services/monitoring_health.py` | Deferral accounting |
| `backend/tests/test_mikrotik_contention_postgres.py` | 16 new PostgreSQL tests |
| `.github/workflows/ci.yml` | Adds those tests to the required `rf-postgres-integration` job; nothing removed |
| `docs/release/NOC-142/` | This record, completion entry D033 and the continuity proposal |

## Executed evidence

### Real-clock trials of the 210-second criterion

Two code versions ran side by side. Each trial used its own database, the production `Runner`, the real 60-second interval, a 0.31-second synthetic read and the read-only worker's 0.5-second loop delay.

| Profile | Baseline | Corrected |
|---|---|---|
| 2 routers due together, 12 trials | 9 pass, **3 fail**; passes at 181.5–182.0 s | **12 pass** at 122.3–122.8 s |
| 60 routers due together, 1 trial | **Fail**: a router had 0 samples; 206 skips; 41 active false alerts | **Pass** at 155.2 s; 0 skips; 0 alerts |

These trials reproduce the scheduling fault. They do not replace the independent VM job, and the 60-router result is a single trial.

### Tests

| Check | Result |
|---|---|
| First four contention tests on the baseline | **4 failed**, as required for reproduction |
| All 16 contention tests on corrected source | Pass; also passed 3 repeat runs and 1 run with the CPU saturated |
| Default backend suite | 2,514 passed, 1,553 skipped (tests that need PostgreSQL) |
| Test files from the `rf-postgres-integration` job, in four parallel shards | 2,870 passed, 3 skipped, 0 failed |
| Support performance-window protocol tests | 5 passed |
| Migrations to `0048` and `alembic check` | Pass, no drift |
| Supply-chain check and backend Bandit gate | Pass, 0 unreviewed |

The PostgreSQL shards cover monitoring, customer health, alerting, notifications, radio, microwave, support, Powercode and LibreQoS.

Runs that gave no usable result, and why:

- A first batch of 16 real-clock baseline trials exhausted PostgreSQL's lock table while creating schemas. One trial finished (pass at 182.1 s, 2 skips). The batch was discarded and rerun with a larger lock table on the scratch server only.
- One shard first stopped because a test path was wrong in the local script. It was rerun in full.
- One loaded repeat was cut off by a 90-second local limit. The later loaded run finished in 105 seconds and passed.
- After the shards ran, one test's synthetic read delay was raised from 0.3 to 1.0 seconds to make it reliable on slow machines. The repeat and loaded runs used the final file.

Not run locally: browser, installer, container-image, performance and independent VM jobs. GitHub Actions runs them on the pushed commit.

Claim query on 1,000 due jobs, 150 repetitions: baseline medians 10.72 and 11.07 ms; corrected 10.38 and 12.15 ms; corrected with 250 routers 12.68 ms. This is a local comparison, not performance qualification.

Raw files and SHA256 values are listed in [evidence/MANIFEST.json](evidence/MANIFEST.json).

## Limitations and remaining blockers

- **Serial capacity.** RouterOS reads still run one at a time. The registry accepts 256 routers, and that many cannot be read every 60 seconds at about 0.3 seconds each. Overload now appears as queue delay, not false failures. Allowing more than one read at a time needs separate review.
- **Slow routers.** One unresponsive router can hold the lane for up to its 40-second deadline. Others wait in due order.
- **Other kinds.** `radio` and `microwave` jobs still record `overlap_skipped` when their device lock is busy. That behaviour also protects their minimum poll spacing, so it was not changed.
- **Benchmark coverage.** The 1,000-device benchmark still has no RouterOS jobs. The new tests cover the lane; they do not measure 1,000-device performance.
- **This environment cannot qualify performance.** Docker uses cgroup v1, the disk is mounted `nobarrier`, there is no KVM and free space is under 80 GiB. The 15-second gates and independent VM job run only in GitHub Actions.
- **Still open:** combined 360-round and six-hour qualification, unexplained historical timing misses, vendor contracts, live acceptance, signing, licensing, VPN/MFA, off-site custody and owner authorization.
