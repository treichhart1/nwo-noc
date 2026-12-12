# NOC-140C — combined workload remediation and qualification runner

**NO-GO. New feature development remains frozen.** This change preserves NOC-140B's application, migrations0001–0043, enterprise GUI, provider restrictions and release packaging. No production release candidate is approved or generated here. Base is PR153, `88135f12ecec598e6cd68839260a200179a91410`.


## Continued software remediation

[Projection-reader continuation](PROJECTION-READER.md) records the new controlled
CPU experiment and one-pass read-path correction. Its final source/image
acceptance must be verified independently; earlier0c results remain historical.
Production and release qualification remain **NO-GO**.

## Historical evidence

Original workflows1047/1048 each passed13 jobs; additional combined workloads failed twice. Six complete original combined reports (360 measured rounds, including every failure) are retained as deterministic gzip files in [evidence](evidence/). `historical-evidence.json` contains their uncompressed identities and all profile summaries. These records are historical acceptance evidence, not new test results.

| Execution | Customers | Minimum | Median | Maximum | Rounds >15s |
|---|---:|---:|---:|---:|---:|
|48889483249|500|9.018|9.823|18.555|5|
|48889483249|1000|10.285|10.781|11.907|0|
|48889483249|2500|12.423|12.7025|13.603|0|
|48892201561|500|11.592|13.4155|16.932|4|
|48892201561|1000|10.611|11.1475|12.861|0|
|48892201561|2500|9.083|10.4695|12.596|0|

The five initial slow500 rounds were39,45,46,47,49; the final four were1,32,33,36. All retained sample/receipt totals reconcile. Customer count does not explain the non-monotonic observations. CPU, GC and commit tails warrant investigation; host variation alone is not an established root cause.

## Correction and limits of the evidence

The synthetic combined harness previously loaded the entire ASGI application into the monitoring interpreter. On the same local interpreter/hardware,20 explicit full-generation collections had median process CPU0.102716s before and0.171660s after API import; tracked objects208819→370578 and peak RSS87872→197504KiB. This establishes avoidable heap scanning cost, **not the sole cause of the nine historical excursions**. Raw results and the exact diagnostic source are retained. These are unqualified CPU diagnostics, not monitoring acceptance.

The API workload now runs in one spawned interpreter **inside the existing monitoring container/cgroup**, retaining the aggregate2CPU/768MiB ceiling. Production web/monitoring workers were already separate processes; no production API contract or worker allocation changes. Parent and child cgroup membership, inode, CPU and memory quota are reconciled before and after. The extra interpreter is charged to the same original memory budget. A shared integer only labels rounds; normal qualification never waits for an API cycle before starting the monitoring timer. No GC policy, history window, telemetry retention, alert evaluation, database locking, durability setting, polling rate or workload is weakened.

Differential tests compare the frozen baseline companion business output with the new process: canonical customer/service associations, LibreQoS samples, health summaries and the single canonical support ticket. Local PostgreSQL tests passed9 cases, including500/1000/2500 customers. Final local qualification/packaging tests passed71 cases. The full backend suite in the normal CI environment passed2096 tests with1409 environment-dependent skips. The earlier local invocation with global synthetic-staging flags was stopped after three configuration-test failures (530passed/17skipped); those flags contradicted the tests of default settings. Its log is retained and the corrected invocation used the unchanged CI defaults. Final integration/workflow results remain pending. No timing qualification is inferred from these tests.

## Independent qualification plan

`.github/workflows/noc140c-performance.yml` builds and scans one immutable backend/PostgreSQL pair. Six isolated jobs execute two predetermined complete qualifications, each500/1000/2500 customers×60 real-clock rounds. Both180-round reconciliations must pass. A separate same-host job profiles120 rounds per layout, forward/reverse A–F order,20 observations per component. Every timing is retained, including slow rounds. This is not a retry-until-pass strategy.

Matched scopes are A monitoring with idle companion fixture; B support; C direct Customer Health; D LibreQoS bulk collection; E authenticated dashboard request including serialization and health calculation; F complete workload. C and E deliberately overlap in underlying health work; their costs must not be added as independent components. Mode transitions wait only in the clearly identified diagnostic experiment; full F acceptance uses nonblocking round labels. Layouts run sequentially on one boot/image/resource profile; residual temporal host variation must still be considered. No root-cause resolution is declared before reviewing the executed data.

## Qualified environment and release disposition

The current Cloud has3 CPUs, cgroup driver `none`, VFS and overlay storage. It cannot enforce the required profile or prove persistentext4. **Qualified six-hour execution: BLOCKED,0 measured hours.** No shorter or overlay diagnostic substitutes for it. [Runner setup](RUNNER-SETUP.md) provides a reproducible isolatedUbuntu24.04 procedure without production access. The kit is explicitly unqualified and contains no image, key, credential or production signature. No rc.2 may be approved while either combined or six-hour acceptance is failed/blocked.

See [performance protocol](PERFORMANCE.md), [operator checklist](OPERATOR-CHECKLIST.md), [security disposition](SECURITY.md) and [blocker matrix](PRODUCTION-BLOCKERS.json). Software acceptance, controlled installation readiness, live integration acceptance and production authorization remain separate decisions.

## Security-driven source supersession

The first140C scan found a supported Go1.27.5 patch for all six derivative-helper advisories. Official OSV evidence and the immutable official image manifest are retained. The PostgreSQL build-toolchain andSBOM were updated; its16 engine/entrypoint/schema remain unchanged. Initial847d028 runs are retained as **superseded/cancelled**, not successful qualification. Both final original workflows and the predetermined combined/matched experiment must run against the corrected source/images. SeeSECURITY.md.

The first Go-update CI push1051/PR1052 correctly rejected the updated Dockerfile because its immutable reference was not yet in the central reviewed-image lock. The matching verified digest is now registered in `deploy/image-lock.json`; the supply-chain validator remains unchanged and passes with55 runtime/60 test/33 audit dependencies,71 pinned action uses and6 immutable primary image references. Failed backend/security job logs are retained in evidence, not erased or classified as acceptance.

Runner edge-case regression coverage additionally verifies deterministic memory-probeOOM with swap bounded at the probe's existing64MiB limit, and structuredBLOCKED output/no directory creation when evidence storage is missing. Original monitoring resource/durability settings are unchanged. Superseded qualification runs already executing when these runner-only corrections were reviewed are allowed to finish, preserving all reported measurements; they are not silently treated as final-source acceptance.

## Retained guarded-upgrade failure

PR workflow1056/job150691984825 failed after successful installation, verified authentication, service restart, API smoke checks and Redis/database/worker interruption recovery. The exact failure was `Restart managed upgraded release failed (exit1); state preserved; inspect protected service logs`. The failed job log is retained. This is an installation acceptance failure, not a measured benchmark failure. Root cause is not yet established; no timeout, healthcheck, restart-limit or security relaxation is justified.

The disposable-host wrapper previously collected sanitized service diagnostics only when its direct command was `systemctl`, omitting `upgrade.sh` failures. It now reuses the existing strictly whitelisted synthetic-host collector for install/upgrade/verify wrapper failures and captures managed-unit properties/signals before upgrade. The host workflow archives those sanitized diagnostics on failure. Only approved unit names, enum/numeric properties and boolean/error-class signals are exported; no raw application logs, environment, credential URLs or keys.194focused pilot/installer tests passed(3environment-dependent skips), including explicit secret-redaction and unrelated-unit rejection. This diagnostic correction does not itself claim the upgrade failure is resolved. Existing executing qualifications continue and are preserved.

## Confirmed candidate lifecycle defect: controllerPID1

The first process-isolated combined profiles failed after their fixed60-minute preparation and first measured round: the child incorrectly treated `getppid()==1` as proof of orphaning. Docker's actual monitoring controller is legitimatelyPID1. Local host-process tests missed this namespace case; every incomplete profile remainsFAIL with raw journal/stderr retained, not a timing acceptance.

The worker now checks equality with the recorded controllerPID at every liveness check. A legitimately livePID1 is accepted; identity change/reparenting and invalid IDs remain rejected. No automatic retry, controller resurrection, resource increase or changed workload is introduced. Controlled networkless, read-only, non-root Docker tests on the same official immutable Python3.12 fixture image show the old orphan ruleFAIL and corrected rulePASS with three actual parentPID1 observations across3.453s. This is functional lifecycle evidence on the unqualifiedCloud, not durable performance qualification.16disposablePostgreSQL/controller differential tests passed. A quick actualPID1 check against the exact built backend now precedes long CI qualification, so this regression fails promptly. The full two complete combined executions and matched comparison must still pass on the corrected source.
