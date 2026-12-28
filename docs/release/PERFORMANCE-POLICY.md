# Performance acceptance policy

Approved in writing by the owner on 2026-12-28. The approval changes **where** round time is judged, not **what** is required.

## Who decides what

| Question | Decided by | A slow round means |
|---|---|---|
| Is the software correct, durable, secure and installable? | GitHub Actions: 13 jobs on the push run and 13 on the pull request run, all on the first attempt | Recorded, see below |
| Is every round at most 15 seconds? | **Only** the dedicated Ubuntu 24.04 host that passes `qualification_preflight.py` | **The phase fails** |

GitHub assigns a different shared machine to each run. In [56 compared runs](NOC-143/PERFORMANCE.md#same-source-different-test-machines) of the same workload, the machine decided whether the limit was met.

## Shared-runner diagnostics

GitHub still runs the original standard profile (18 rounds) and sustained profile (60 rounds, 30 minutes) on every commit, with the same commands and limits as the dedicated host. `scripts/release/shared_runner_timing.py` then reads the result:

- **Still fails the job:** a lost sample or receipt, a missing round, a missing disk sync, weaker durability, other CPU or memory limits, a failed support load, a crash, an incomplete cleanup, or a summary that does not match its rounds.
- **Also fails the job:** a round longer than 30 seconds, because the sustained profile starts one every 30 seconds.
- **Recorded, does not fail the job:** a round between 15 and 30 seconds in an otherwise complete run. It appears as a warning, in the job summary, in `timing-standard.json` or `timing-sustained.json`, and in the candidate's `CANDIDATE.json`.

`WITHIN_TARGET` on a shared runner is not a qualification, and `OVER_TARGET` is not a pass. Do not push unchanged or documentation-only commits to get a faster runner.

## Unchanged requirements

- 1,000 devices, 40 POPs, every designated round at most 15 seconds
- Application 2 CPUs and 768 MiB, PostgreSQL 2 CPUs and 1,024 MiB, 8 polling threads, pool of 10
- `fsync`, `full_page_writes` and `synchronous_commit` on, with at least 3 disk syncs per sample
- Complete samples and unique receipts, and the existing history depths
- Every earlier failed measurement stays recorded as a failure

## Final acceptance criteria

All of these, for one exact commit and tree:

1. Push and pull request runs passed 13 of 13 on the first attempt.
2. `original`, `combined` and `six-hour` each ended with `PASS` on the dedicated host, after a passed host check.
3. Standard: 18 rounds. Sustained: 60 rounds in at least 1,770 seconds. Both with the support load.
4. Mature history: 6 rounds at each of 0, 60, 100, 1,000 and 2,000 stored samples per device.
5. Combined: two independent runs of 500, 1,000 and 2,500 customers, 60 rounds each, 360 in total.
6. Endurance: 721 rounds in one uninterrupted run of at least 21,600 measured seconds. Shorter or added-up runs do not count.
7. Every round in items 3 to 6 is at most 15 seconds, and every sample and receipt is present once.
8. Every report names the same source and the same two scanned images, without HIGH or CRITICAL findings.
9. The evidence is complete, its checksums match, and `collect_qualification.py` accepts it.
10. The owner has reviewed the results and accepted them in writing.

One slow round fails its phase. Keep the failed evidence. Do not repeat a phase on unchanged software to get a better number; first find the cause and record it.

Until item 10, every candidate stays `NOT QUALIFIED` and production installation is not authorized. After it, installation, live monitoring, production and LibreNMS retirement still each need their own written approval.

## How it is enforced

| Tool | Rule |
|---|---|
| `package_candidate.py` | Every CI candidate is `unqualified` and carries `NOT QUALIFIED` with both diagnostics, slow rounds included. The release job cannot build one without them |
| `qualification_runner.py`, `qualify_phase.sh` | Run the unchanged gates on the host, bind each report to the exact source, and stop when the host check is not `PASS` |
| `collect_qualification.py` | Accepts only complete, unaltered evidence of all three phases plus both CI runs |
