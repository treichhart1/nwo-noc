# Separate monitoring diagnostics

Use only an authorized disposable controller and synthetic data. No live endpoints, providers or actual Proxmox server are required. Backend and PostgreSQL image references below are operator inputs, resolved to immutable identities by the existing driver. They must be reviewed images; local diagnostic results do not certify a different image or storage medium.

```sh
python3 scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/mature.json --mature-diagnostic
python3 scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/extended.json --extended-diagnostic
python3 scripts/release/pilot_benchmark.py --backend REVIEWED_BACKEND_IMAGE --postgres REVIEWED_POSTGRES_IMAGE --output /PRIVATE_EVIDENCE/six-hour.json --six-hour-diagnostic
```

Mature diagnostics run all five retained-history profiles, six measured polling rounds each, with seed/backfill preparation separately recorded. The original standard/sustained workloads are unchanged. The120-round mode is the retained existing60-minute diagnostic; six-hour mode uses721 rounds with a populated100-sample analysis window and a million pre-existing raw observations/receipts. All histories remain stored during the test. Both modes preserve real-clock scheduling, original container limits, PostgreSQL durability and file/directory fsync.

Place evidence outside the checkout. Six-hour mode rejects dirty source or a backend whose Python source/requirements hashes differ from the exact checkout. Allow preparation plus at least six actual monitoring hours and final integrity checks. A GitHub-hosted six-hour job cannot safely fit six full monitoring hours plus setup, so use a separately authorized disposable controller with a longer lifetime, or a reviewed segmented implementation. No segmented continuity or six-hour success is claimed merely because this command exists.

Retain JSON, per-round journals, complete measured durations including failures, resource/CPU/GC/SQL/fsync/commit observations, query plans, database bytes, pool balances, sample/receipt counts and any protected failure logs. Generic logs contain no production credentials or customer records; these fixtures are synthetic only. The driver cleans up only resources it creates. Never delete unrelated volumes or databases to recover a failed test.

`target_status: NOT TESTED` identifies diagnostics. It does not mean each measured value was below15s. Calculate and report every slow round independently. Neither diagnostic can be relabeled to satisfy original acceptance. Original acceptance additionally requires actual ext4 on both volumes and every18+60 round below15s in both final independent workflows. Overlay results remain diagnostic and physical storage flush/power-loss guarantees remain an actual hardware acceptance requirement.

Compare CPU model/frequency and scheduling/pressure counters rather than blaming a runner. Inclusive concurrent phase times overlap and cannot be summed as end-to-end latency. Disabled PostgreSQL I/O timings mean unavailable, not zero. Finite RSS stabilization is not proof of indefinite leak freedom. Report actual wall duration, preparation time, window saturation, delayed starts, missed/duplicate samples, backlog, connections and any worker interruption separately.
