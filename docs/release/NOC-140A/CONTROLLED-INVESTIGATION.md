# Controlled investigation checkpoint — NOT QUALIFIED

The historical run 988 failure is retained: 27/60 sustained rounds exceeded
15 seconds; maximum 18.262 seconds. SELECT count stayed at 5,834 while
history-vector normalization increased from 1,000 to 60,000 calls.

The local controlled study uses baseline b01514ff4a119005a1967dc710d8dc83e3c9a96c
and a prototype, with identical diagnostic harnesses, runtime dependencies,
1000 devices, 40 POPs, eight polling threads, pool 10, 2ms fixture transport,
backend 2 CPU/768 MiB and PostgreSQL 2 CPU/1024 MiB. The host reports Intel
Xeon Platinum 8573C. Local persistent volumes report overlay, not ext4. The
cached PostgreSQL 16 diagnostic image is not the final security derivative.
These results cannot certify the mandatory CI installation or performance gate.
Docker HostConfig requests 805306368 bytes and 2000000000 NanoCPUs, but this
cloud's nested container exposes a parent cgroup memory.max of 8589934592 and
cpu.max of 200000/100000. Docker stats likewise appears to report shared parent
usage rather than poller RSS. Requested limits are not proof of independently
enforced 768 MiB here. Process RSS and original CI cgroup reports are retained;
formal qualification must use genuinely enforced original limits.

Baseline maximums at retained depths 0/60/100/1000/2000 are respectively
12.827 / 18.908 / 23.515 / 24.333 / 24.739 seconds. All thirty rounds and raw
profiles are retained in `controlled-before-mature-fixed.json` and its journal.
The first prototype comparison completed: maximums13.963/17.253/19.084/20.349/28.366s. No failures are discarded.
Earlier seeder failures are also retained: explicit PostgreSQL integer casts
corrected an ambiguous generate_series overload, with a real-database test.

At depth 100, the six-round median baseline/prototype elapsed times were
22.881/18.011 seconds, process CPU 22.581/16.5525 seconds and history-vector
phase 6753.5/1214.9 ms. The SQL execution phase remains large. Concurrent
inclusive phase durations overlap and must not be summed into wall time.
This establishes useful but insufficient improvement, not resolution.

## Subsequent correctness and query-cost work

Per-read integrity hashing still accessed full raw JSON and derived JSON for
every historical row. A second prototype moves that work to database writes.
A BEFORE trigger maintains a digest of actual raw/derived bytes and validator
identity; a CHECK verifies it after all BEFORE triggers. Readers compare that
guard with an independent digest captured from validated input and the
canonical observation timestamp. Raw corrections invalidate the projection;
missing, disabled or misordered guards fail closed. No history window,
raw retention, alert rule, baseline or transaction durability is weakened.

New tests first reproduced three unsafe edge cases in the first prototype:
mutable insert-hook inputs and naive timestamp interpretation. Independent
snapshots and canonical raw fallback address them. These are prototype defects
caught before publication, not claimed baseline defects. Database guard,
rollback, worker restart and differential tests remain required before adoption.

## Required final evidence

The second prototype timings and regression checkpoints are in README.md. It still requires final immutable-image scans, both independent 13-job workflows, all original 18+60
strict rounds and the actual six-hour diagnostic. No rc.2 or production GO is
issued at this checkpoint. Historical rc.1 remains intact.
