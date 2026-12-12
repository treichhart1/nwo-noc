# Performance protocol and interpretation

## Invariants

Original1000 devices,40 POPs,2ms transport,8 polling threads,pool10,backend2CPU/768MiB,PostgreSQL2CPU/1024MiB; persistentext4 database/outbox; fsync,full_page_writes,synchronous_commit enabled. Original18 standard and60 sustained rounds retain15s maximum for **every** measured round. All samples and unique receipts are mandatory. No history deletion, truncation, weaker locking, sample omission, RAM-backed storage or resource increase is allowed.

Full combined qualification adds mature1000-sample/device retained history, authenticated dashboard requests every10s, support diagnostics and canonical ticket handling, four verified LibreQoS GET bulk operations every300s, shared outages, and500/1000/2500 mappings. Each independent profile retains60 measured rounds; two complete independent executions retain360 rounds. The initial fixture cycle and full preparation history are not timed acceptance rounds. The process companion neither skips work nor waits before the normal timer. Existing minimum cycle/request assertions remain enforced.

## Matched profiling

`monitoring_matched.py` runs A,B,C,D,E,F,F,E,D,C,B,A blocks of10 real-clock rounds after the same mature preparation;120 rounds/layout,20/component. Inline and process layouts share the exact source/image, host boot identity, CPU model, quotas, PostgreSQL settings and ext4. `summarize_matched.py` rejects mismatched identities, incomplete scopes, integrity defects or escaped cgroups. It preserves every slow round instead of treating a diagnostic baseline failure as a reason to omit data.

Raw round profiles include process/thread CPU, generation-specific GC pauses/counts, SQL SELECT counts and duration, transaction commit/flush timings, storage fsync distribution, pool utilization, scheduler/outbox backlog, cgroup CPU/memory and pressure, CPU model/frequency, raw receipt/sample reconciliation. Companion cycles add synchronized UTC timestamps, round IDs, component mode, process/driver/ASGI-worker CPU, GC deltas, SQL/commit and actual JSON response rendering timings, bulk collection latency and canonical business results. Global rendering instrumentation is confined to the disposable child fixture and restored on stop. No production tracing, customer data or private message content is introduced.

Normal full F round labels are nonblocking metadata. Diagnostic component transitions finish the preceding in-flight cycle before changing mode and are explicitly outside the original acceptance protocol. Interpretation must distinguish these scopes and sequential layout timing. A GC heap control shows a contributor, not proof of all historical tails. Actual A–F measurements and acceptance conclusions remain pending until the new workflow completes.

## Six hours

The existing721-round/30-second real-clock diagnostic is retained. A qualifying run must additionally include the approved combined customer workload, mature history, verified exact scanned images/source, kernel-enforced quotas, persistentext4, actual elapsed>=21600s, every measured round<=15s, full sample/receipt integrity and no backlog/leaks. `collect_qualification.py` now rejects monitor-only evidence for this combined qualification. It never upgrades an old shorter diagnostic to acceptance.

The environment lease reserves at least8h for preparation+6h measurement+collection; it is an operator attestation, not proof of future uptime. Actual elapsed and runtime proof remain required. Historical six-hour, mature-history and combined failures remain retained in their original reports. There is no approvedrc.2 while any required gate is failed or blocked.
