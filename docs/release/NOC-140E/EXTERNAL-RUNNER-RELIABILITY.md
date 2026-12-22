# External qualification runner reliability correction

## Reported external evidence and root cause

The operator reports Ubuntu24.04/8vCPU/16GB/210GB SSD-backed disk, overlay2/cgroupv2, all eight enforcement checks passing and exact716940a source/image identities. This supersedes the earlier absence of an operator VM; it does not establish storage or performance acceptance.

Retain **both** original external attempt directories unchanged, including their checksums, input approvals, logs and observer records. Raw attempt files were not supplied to this implementation session. The following is operator-reported evidence, not a claim that a new local archive contains those files:

1. `PermissionError: [Errno 13] Permission denied: '/diagnostic/storage_polling_fixture.py'`. Source created under umask077 had mode0600; changing the file to0644 resolved the failure without changing bytes/checksum or Git status. The old controller directly bind-mounted that inode into a UID10001 container. File mode survives the bind: clean Git content is not proof of readability by the container UID. This is a confirmed fixture packaging defect.
2. After that workaround, `docker start --attach` exceeded1800seconds in the six-round baseline path. Successful commits/fsync activity near the deadline was retained, but no complete baseline or comparison exists. The deadline wraps the entire fixture process, including imports, database/schema preparation, one million retained samples and receipts, derived-projection backfill, six monitored rounds, full-history integrity assertions, schema cleanup and serialization. It is not a1800-second deadline per monitored round. No raw phase timeline has been provided that identifies the dominant phase. The existing timing-event wrappers start only after seed/backfill; if the reported events are those fixture events, they establish that measurement preparation was reached, not that all six rounds or integrity checks finished. Seed/backfill and full-history validation remain plausible contributors to total elapsed time, not proven causes. No attribution to Proxmox, CPU, PostgreSQL defaults or external storage is established.

## Small correction, immutable application

- Stage byte-identical fixture and runtime-helper copies inside an owner-private0700 temporary directory; individual bind-mounted files are0444, read-only in the container. Never chmod the checkout or expose its parent directory. Record hashes and verify read/compile under the image's actual default user before database/volume initialization.
- External fixture wrappers report database initialization, schema metadata creation, historical seeding, projection backfill, each monitoring round, post-round and final integrity, serialization and cleanup. They call the original functions and restore hooks. No raw telemetry, SQL, parameters or exception messages are added to progress output. The benchmark uses metadata creation, **not Alembic migration execution**; progress labels do not pretend otherwise.
-15-second periodic heartbeat, elapsed time, phase, current round and last completed phase/fully verified round. Monitoring start hooks precede the original timer; integrity hooks follow it. All original timing, receipt/sample and fsync assertions remain. Additional progress is diagnostic observer overhead, never evidence of improved performance or a substitute for acceptance.
- Keep the1800-second monitor-only deadline and7200-second combined storage diagnostic deadline unchanged. On timeout, request bounded graceful termination so partial fixture events can flush, retain private0600stdout/stderr and a concise `.attach.json` summary, stop/exit/OOM evidence, resource snapshot and bounded periodic private CPU/memory/I/O resource records while the poller is active. Deadline progress is retained separately from termination/cleanup progress. Existing PG16 sampler retains synchronized PG/kernel/cgroup observations. Partial final JSON lines are marked incomplete; complete records and durable round journals remain. No timeout becomes PASS.
- Best-effort nonce-scoped cleanup retains failures and attempts remaining owned resources; cleanup errors fail the run. No global prune or unrelated resources are touched.
- Separate bounded `storage_smoke.py` readiness command exercises read/compile, a disposable PostgreSQL transaction and file/directory fsync with original CPU/memory caps. It is **not** the six-round baseline or qualification and does not lower retained history in those paths. Each subprocess/readiness wait is bounded; allow approximately ten minutes including failure cleanup. The full eight-trial controller also runs this smoke before its first trial. B/C/D remain rejected and are not promoted or automatically rerun by publication.

No backend application, Dockerfile, package floor, frontend, migration, production PostgreSQL default or one-pass projection implementation changed. Existing exact images remain usable after fresh scans. The runner source commit changes; its SOURCE.json must match the corrected checkout, while backend source hashes still match the unchanged application in the existing image.

## Operator sequence — same isolated VM

First preserve both failed attempts privately and verify the new runner archive hash and its innerSHA256SUMS/SOURCE.json. Use the corrected source commit supplied in the final PR ledger, not a moving branch. Fetch/check out that commit in a new clean directory, leaving the original checkout and evidence intact. Use the exact already-approved backend/PostgreSQL image IDs, refreshing their full scans and reviewed inputs for the new source as shown in the existing handoff. Never edit an old input file to change its approval, scan hash or lease.

From the corrected source, with Q pointing to private persistent-ext4 evidence storage, BACKEND_IMAGE/POSTGRES_IMAGE set to exact scanned IDs and a newly reviewed private input file:

```bash
set -euo pipefail
umask 077
python3 scripts/release/storage_smoke.py --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" --output "$Q/smoke.json"
# Review PLAN ONLY, then authorize disposable smoke changes:
python3 scripts/release/storage_smoke.py --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" --output "$Q/smoke.json" --execute
python3 scripts/release/qualified_environment.py --inputs "$Q/inputs-corrected.json" --evidence "$Q/evidence" --phase matched --probe-runtime --output "$Q/preflight-corrected.json"
# Only after both pass, run ONE baseline A diagnostic. Retained history and1800s deadline are unchanged.
python3 scripts/release/pilot_benchmark.py --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" --output "$Q/baseline-A-corrected.json" --storage-profile A
```

Do not immediately start the complete eight-trial matrix or retry unchanged failed baselines. Review active phase/elapsed time, last verified round, `.attach.json`, protected logs, `.rounds.jsonl`, storage observations and any interrupted records. Return that private packet for phase-specific analysis. If it again reaches1800seconds, report the actual phase rather than increasing the limit. B/C/D cannot be adopted on the basis of this readiness correction. Full original18/60, mature profiles,360combined rounds and six real measured hours remain pending and retain all original quotas, durability and15-second limits.

Use the existing whitelisted private evidence-export procedure; include the new smoke, attach files and partial journals as well as both old attempt manifests. Never export fixture env files, private keys or credentials. No approvedrc.2, merge, release, deployment or live integrations are authorized.

## Regression and security scope

Focused runner/storage/qualification suite:214passed/3environment-dependent skipped. Stable full local backend suite:2203passed/1410environment-dependent skipped/3warnings. Final CI is recorded in the PR ledger after execution, not fabricated here. An initial local suite with inappropriate staging/offline test overrides produced2existing settings-test failures; those two pass with normal test settings. Earlier root-directory invocations omitted PYTHONPATH/config and failed collection; these are retained local invocation errors, not passing regression evidence.

New runtime-helper Bandit findings are three LOW subprocess warnings (B404/B603/B607): the runner intentionally invokes local Docker with an argument list, `shell=False`, a freshly generated owned container name and no customer-supplied command. The operator's trusted PATH must resolve the approved Docker executable. No HIGH/MEDIUM new helper findings were observed; this is not a full updated container vulnerability scan. Keep all existing scanner gates and lower-severity/vendor/licensing decisions. All source/image/scan identities and final statuses must be reviewed before qualification.

The first published correction is retained in history; review then corrected smoke volume setup to chmod while root still owns the directory before transferring ownership (CAP_FOWNER is deliberately unavailable). A dedicated minimal-capability regression verifies this ordering. Progress/final-record writes share a lock so concurrent heartbeat output cannot corrupt JSON lines. No application image or benchmark timeout changed.

Evidence preservation correction: an existing report/journal/attach prefix (including a dangling report symlink) is now rejected before any Docker work. Report and journal creation is exclusive0600/O_NOFOLLOW, preventing an accidental repeat from overwriting a failed attempt. Three regression cases verify refusal and byte preservation. This does not alter workload or timing.


### Permanent-server readiness and smoke diagnostics

The bounded smoke initially used a Unix-socket readiness check. That can accept Docker PostgreSQL's temporary initialization server before database creation finishes or while that server is about to stop. It now reuses the original benchmark's `pg_isready -h127.0.0.1` contract: the bootstrap server has TCP disabled, so subsequent SQL waits for the permanent server. A synthetic temporary-server regression verifies no SQL executes before that readiness succeeds. The bounded smoke also retains an exclusive0600redacted `.smoke.stderr.log`, failure phase and last completed phase. Superseded CI smoke failures remain recorded; their in-progress job-log download returned HTTP404, so this source-contract defect is not falsely claimed as the measured sole cause of those runs or of the operator's separate1800-second baseline timeout.

Static preparation work explains why six timed rounds alone are not a whole-trial cost estimate: depth1000 x1000devices creates one million raw samples and receipts, then scans up to2001backfill batches/transactions (500rows/batch including the terminating empty batch), followed by all six full-history integrity checks. This is verified source-path work, not a measured attribution of the operator timeout. No preparation/history/assertion is skipped and no timeout is increased. The next single instrumented A trial must supply the phase timing before changing any budget or database behavior.
