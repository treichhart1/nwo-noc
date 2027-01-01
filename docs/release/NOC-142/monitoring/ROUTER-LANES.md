# RouterOS lanes: bounded parallel reads

Follow-up to [the contention correction](SCHEDULER-CONTENTION.md). **Default unchanged: one RouterOS read at a time.**

## Finding

With one lane, one slow router delays every other due router. This was reproduced.

## Change

`RF_SCHEDULER_ROUTER_LANES` accepts 1 to 4 (default 1). Each lane is a PostgreSQL advisory lock; a read must hold one. Unrestricted parallel reads are impossible.

Unchanged by the setting: one read per device at a time (device lock), lease fencing, one receipt per poll, the durable spool, `RF_SCHEDULER_CONCURRENCY`, per-device authorization, and deferral without a false failure when every lane is busy.

## Measurement

Raw values: [router-lanes.jsonl](evidence/router-lanes.jsonl). Synthetic, local, one run per row: 30 routers at 0.5 s each with one 10 s router, plus 120 SNMP and ICMP jobs. This is a comparison, not performance qualification.

| Lanes | Receipts | Failures | Same-device overlaps | Most reads at once | Median router finish | Last router finish | Last other job |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 150 of 150 | 0 | 0 | 1 | 18.25 s | 25.87 s | 10.43 s |
| 2 | 150 of 150 | 0 | 0 | 2 | 8.46 s | 13.34 s | 10.35 s |
| 4 | 150 of 150 | 0 | 0 | 4 | 2.83 s | 5.66 s | 10.33 s |

`backend/tests/test_monitoring_mixed_capacity_postgres.py` keeps this under test with mixed collector kinds. It adds to the original 1,000-device benchmark and changes nothing in it.

## Remaining

- Raising the default needs a supervised pilot on the owner's routers. Try 2 first.
- The setting can hold at most four reads of up to 40 seconds each. Very large fleets with many unresponsive routers can still queue; that shows as queue delay, not as an outage.
- Radio and microwave jobs still record `overlap_skipped` when their device lock is busy, which also protects their minimum poll spacing.
- The 1,000-device benchmark still contains no RouterOS jobs.
