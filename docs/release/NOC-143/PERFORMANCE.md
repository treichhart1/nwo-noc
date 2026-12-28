# Performance qualification

**Result: NOT QUALIFIED.** The six-hour run was not performed. Its blocker is a missing qualified host, not missing software.

Round time is judged only on the dedicated host: [policy](../PERFORMANCE-POLICY.md). Limits are unchanged: 1,000 devices, 40 sites, every round at most 15 seconds, application 2 CPUs / 768 MiB, PostgreSQL 2 CPUs / 1,024 MiB, full durability, complete samples and unique receipts.

| Profile | Status | Where |
|---|---|---|
| Standard, 18 rounds | **Not run on the dedicated host.** CI records a diagnostic for each commit | [Workflow results](README.md#workflow-results) |
| Sustained, 60 rounds | Same | Same |
| Mature history, 30 rounds | Same | Same |
| Worker check, 210 seconds | Runs in CI for each commit | Same |
| Combined, 360 rounds | **Blocked**, needs the qualified host | [Host procedure](QUALIFICATION-HOST.md) |
| Six hours, 721 rounds | **Blocked**, needs the qualified host | [Host procedure](QUALIFICATION-HOST.md) |
| Mixed collectors with other work | Correctness tested, timing **not** accepted | Below |

## Mixed-collector workload

`backend/tests/test_combined_collectors_postgres.py` adds what the original benchmark lacks. The original profiles are untouched.

One round polls 1,000 synthetic devices at 40 sites: 20 MikroTik, 200 SNMP, 400 ICMP, 360 radio and 20 microwave. At the same time it runs a Powercode import, two UISP imports, a LibreQoS poll, Customer Health, tickets, dashboard reads and the notification queue worker.

- 1,000 of 1,000 receipts, each unique, with no failed job.
- The round took 18.5 to 20.1 seconds in six runs on the development host. That is **above 15 seconds**.

This is not a pass. The host is unqualified, the device delays are invented, and routers are read one at a time by design. It shows that nothing is lost or duplicated under load. It does not show the cause of any slow round, or how fast the owner's equipment answers. The notification queue was empty, so message throughput was not measured.

`RF_SCHEDULER_ROUTER_LANES` (1 to 4, default 1) is the existing control for router delay. [Earlier measurements](../NOC-142/monitoring/ROUTER-LANES.md) cover it.

## Failures kept

| Source | Round time | Cause |
|---|---|---|
| Baseline `ef49e82`, mature history, round 1 | 17.115 s | Unknown |
| Baseline, extended, round 14 | 17.092 s | Unknown |
| Baseline, extended, round 96 | 15.447 s | Unknown |
| Baseline, extended, round 118 | 15.035 s | Unknown |
| `62e0e19`, extended, round 6 | 15.968 s | Unknown |
| `6cd66fc`, PR run, **required sustained gate**, round 25 | 15.421 s | Storage pause. See below |
| `e3db08b`, [PR run](https://github.com/treichhart1/nwo-noc/actions/runs/52231140806), **required standard gate**, rounds 1 and 2 | 17.792 s, 19.898 s | Slow storage on the test machine. See below |
| `e3db08b`, [push run](https://github.com/treichhart1/nwo-noc/actions/runs/52231135301), **required sustained gate**, round 48 | 15.234 s | Processor slowdown on the test machine. See below |
| `0322c04`, [push run](https://github.com/treichhart1/nwo-noc/actions/runs/52234494243), **required standard gate**, last round | 16.225 s | Slow storage on the test machine. See below |
| `cd0b099`, [push run](https://github.com/treichhart1/nwo-noc/actions/runs/52260568531), **required sustained gate**, rounds 48 and 54 | 15.020 s, 15.101 s | Slow processor on the test machine. See below |

For the first five, storage delay was seen at the same time, but no controlled experiment proves it as the cause. See [the full record](../NOC-142/PERFORMANCE-BLOCKERS.md).

## The `6cd66fc` failure, reproduced

[PR run 52210176512](https://github.com/treichhart1/nwo-noc/actions/runs/52210176512) failed the 30-minute gate on one round of 60. The [push run](https://github.com/treichhart1/nwo-noc/actions/runs/52210168386) passed the same gate on the same source. [Figures for every round](evidence/round25-6cd66fc.json).

- **What happened:** all threads together waited 18.0 s for disk syncs, against about 6 s normally. Processor time (10.2 s) and the application's own writes (4.1 MB) were normal. All samples and receipts arrived.
- **Why it shows:** a normal round is already limited by the processor, at about 10 s. A pause in which every thread waits for the disk is added on top. About 5 s of pauses is enough to pass 15 s.
- **Reproduced:** pausing storage for 5 s in total, with the workload unchanged, raised rounds from 11.2-12.1 s to 15.4-17.0 s, with a similar sync wait (17.5-25.1 s) and no lost sample.
- **Not known:** what paused the disk inside that machine. PostgreSQL checkpoint syncs did not; they took 71 ms in the whole run.
- **No code correction was made.** Changing the thread switch interval did not help. The avoidable processor work that remains is roughly 5%, too little to absorb such a pause. Fewer syncs, weaker durability or a higher limit are not allowed.
- **The same source passes on other machines:** see the comparison below.

### Same source, different test machines

GitHub assigns a different machine to each run. The required 1,000-device rounds of 56 runs were [compared](evidence/runner-storage-comparison.json). Workload and limits were the same in all of them.

| Average disk sync in the run | Runs | Over 15 s |
|---|---:|---:|
| Up to 1.71 ms | 49 | 3, all with high processor time |
| 1.88 ms and more | 7 | 7 |

- All seven storage misses ran on machines with an EPYC 9V74 processor in `eastus2` or `westus2`. Seven other runs on that processor type passed.
- For six of the seven commits, the other run passed the same gate on another machine. For `e3db08b` the other run failed too, because of its processor.
- **The three processor misses** (`ed7c7af`, `e3db08b` push, `cd0b099` push) had normal storage. In round 48 of `e3db08b` every step took about 25% longer with the same work. `cd0b099` ran on an older processor and missed by 0.02 and 0.10 s. An earlier version of this page wrongly put all recent misses down to storage.
- These misses came from the assigned machine. That does not turn a failed run into a pass, and the limit stays.
- **Code checked again for a correction.** In the slow rounds the extra time is disk syncs, commits, and file operations waiting for the disk. Other file sequences for the delivery spool that keep all three syncs per sample saved at most 0.03 s per 1,000 samples in a test. Even without any extra file handling, the 19.898 s round would miss the limit.
- **Rounds slow down during the sustained test**, by about 0.6 to 1.8 s from the first ten rounds to the last ten. Each poll reads up to the last 100 samples of its device, so the growth stops at 100.
- **A faster history reader was built, tested and withdrawn.** Its results were identical, but it saved processor time only in the benchmark's own stopwatch (4.07 to 3.80 ms per poll). Without the stopwatch there was no gain (3.52 against 3.58 ms). Shipping it would have improved the test figure, not the product.
- **New commits are not a way around this.** Pushing until two fast machines come up would be choosing favorable results. A lasting answer needs a test machine with known storage and processor.

**Consequence for the owner:** fast processor cores and steady, fast storage are real requirements of this software, for the test machine and for VM106.

## To remove the blocker

The owner approves and supplies one disposable machine as described in the [host procedure](QUALIFICATION-HOST.md) for about 25 hours of runs. The procedure also measures the mixed-collector round there.
