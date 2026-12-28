# Performance qualification

**Result: NOT QUALIFIED.** The six-hour run was not performed. Its blocker is a missing qualified host, not missing software.

Limits are unchanged: 1,000 devices, 40 sites, every round at most 15 seconds, application 2 CPUs / 768 MiB, PostgreSQL 2 CPUs / 1,024 MiB, full durability, complete samples and unique receipts.

| Profile | Status | Where |
|---|---|---|
| Standard, 18 rounds | Runs in CI for each commit | [Workflow results](README.md#workflow-results) |
| Sustained, 60 rounds | Runs in CI for each commit | Same |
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
| `6cd66fc`, PR run, **required sustained gate**, round 25 | 15.421 s | Storage pause; its origin is unknown. See below |

For the first five, storage delay was seen at the same time, but no controlled experiment proves it as the cause. See [the full record](../NOC-142/PERFORMANCE-BLOCKERS.md).

## The `6cd66fc` failure, reproduced

[PR run 52210176512](https://github.com/treichhart1/nwo-noc/actions/runs/52210176512) failed the 30-minute gate on one round of 60. The [push run](https://github.com/treichhart1/nwo-noc/actions/runs/52210168386) passed the same gate on the same source. [Figures for every round](evidence/round25-6cd66fc.json).

- **What happened:** all threads together waited 18.0 s for disk syncs, against about 6 s normally. Processor time (10.2 s) and the application's own writes (4.1 MB) were normal. All samples and receipts arrived.
- **Why it shows:** a normal round is already limited by the processor, at about 10 s. A pause in which every thread waits for the disk is added on top. About 5 s of pauses is enough to pass 15 s.
- **Reproduced:** pausing storage for 5 s in total, with the workload unchanged, raised rounds from 11.2-12.1 s to 15.4-17.0 s, with a similar sync wait (17.5-25.1 s) and no lost sample.
- **Not known:** what paused the disk. PostgreSQL checkpoint syncs did not; they took 71 ms in the whole run. The GitHub runner's shared disk is possible, but not proven.
- **No code correction was made.** Changing the thread switch interval did not help. The avoidable processor work that remains is roughly 5%, too little to absorb such a pause. Fewer syncs, weaker durability or a higher limit are not allowed.
- **How often:** 5 of the 44 earlier CI runs that were checked missed the 15 s limit in a required gate. In four of them storage waits were high; in `ed7c7af` processor time was high instead.

**Consequence for the owner:** steady, fast storage is a real requirement of this software, for the test machine and for VM106.

## To remove the blocker

The owner approves and supplies one disposable machine as described in the [host procedure](QUALIFICATION-HOST.md) for about 25 hours of runs. The procedure also measures the mixed-collector round there.
