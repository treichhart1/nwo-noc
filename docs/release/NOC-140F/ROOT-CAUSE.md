# NOC-140F root-cause investigation

Baseline PR155: `1e1316a1eefca9733d30ef091e7fc9c53b1de454`, tree `c92d978001b49601f177588de4f90381bbc0703b`. Its push1079 and PR1080 passed all26 jobs. These are baseline evidence, not automatic acceptance of this correction.

## Shared deadline consumes the measured-phase budget

The latest operator report records initialization ~3.3s, historical seeding ~14min, backfill ~14min and first monitoring start ~1688s. Three rounds completed integrity verification; round4 was interrupted at1800s. Source inspection confirms one attach timer began before all preparation. Consequently only~112s remained for six rounds plus integrity and serialization. This is a verified orchestration budget defect; it does NOT prove a15-second monitoring latency failure.

The correction retains a bounded1800s preparation allowance and starts the existing1800s execution allowance ONCE at the first monitoring-round event. The total possible attach envelope is therefore3600s, explicitly changed from the old shared1800s; this is not described as an unchanged whole-trial timeout. Phase evidence uses same-host monotonic timestamps, not mutable wall clock or receipt of a heartbeat. A late marker cannot revive expired preparation, subsequent rounds cannot reset the deadline, and heartbeat activity never extends it. Combined/six-hour acceptance profiles and resource/durability settings are unchanged. The original15s-per-round criterion, six full rounds, full integrity checks,1000 retained samples/device and3000 fsyncs/round remain required. Preparation or execution expiration still fails and retains evidence.

Regression tests model the reported1688s boundary exactly and verify independent bounded phases, no deadline revival, repeated-marker rejection and partial/oversized JSON handling. Parser/interruption failures now stop the owned container and retain protected diagnostics rather than bypassing the final attach summary. Non-object JSON in a progress log is safely ignored.

## Preparation work is real; no unsupported speedup is claimed

The seed deliberately creates one million raw samples and receipts using bounded set-based inserts. Legacy rows are unprojected to exercise real projection repair; backfill scans500 rows/transaction, reconstructs canonical facts, seals them and commits. At1000-depth this is up to2001 cursor batches including the terminating empty batch. Existing sampled_at and device/time/id indexes are present: there is no evidence supporting a claim that a missing index caused the operator's delay. Removing history, skipping backfill or integrity, reusing stale derived state, changing quotas or weakening WAL/fsync is not a correction.

The new raw external packet was not attached or present in PR155 comments. Actual per-round times, memory reclamation, WAL/commit latency and storage attribution therefore remain unavailable. Do not derive monitoring times by dividing whole-process wall time by round count. The previous VM was removed; earlier operator raw records may be unrecoverable. Preserve available CI/source records and any surviving new packet; do not fabricate missing evidence or request a VM rebuild.

## Broader evidence review

All26 baseline job logs and both failed1073 jobs were retrieved in full:28 logs /20,784,280 bytes, SHA-indexed in the private investigation archive. Failed host smoke is an earlier Docker fixture/setup failure; it remains historical. Its RF release job had an additional confirmed failure: the dependency gate failed, checkout was skipped, then always-run GUI packaging could not find scripts/gui/test_package.py. Checkout now runs even after the gate fails; the gate still fails and no release approval is granted. Baseline RF PostgreSQL logs also contain browser-fixture BrokenPipeError traces; these are retained and classified as interrupted fixture HTTP responses, not silently counted as production backend faults.

The available reports, PG16 observers, source history, baseline raw performance/security/SPDX and independent recovery evidence are retained. CI passing is scoped evidence, not proof of live integration, physical off-site recovery or qualified six-hour performance.

## Other verified corrections

- Bare install.sh had no guided entry: it went directly to manifest-required host operations. The new no-argument entry reuses existing lab planning/preparation/installation with separate approvals and private administrator input; explicit manifest production invocations remain unchanged.
- Existing bootstrap unconditionally installed Ubuntu Docker packages. It now preserves an existing working engine/plugin and does not reconfigure its service.
- Host readiness rejected operator Compose5.8.1 while qualification accepted it. Official docker/compose v5.8.1 source and release checksum were verified. An actual isolated5.8.1 lifecycle passed config/up-wait/ps/exec/restart/persistent-row/stop/down. Shared compatibility checks now admit tested5.8.1 and supported2.x, rejecting other unknown majors/untested5.x. No operator Docker replacement is required.
- Backup/upgrade stop_apps omitted optional LibreQoS/fiber workers. It now quiesces the workers actually running and resumes only those already active, preserving disabled defaults and preventing concurrent document/data mutation during a quiesced backup. Systemd stop uses the same quiescence path.
- The bare entry validates full host readiness before expensive image builds, preserving all firewall/signature/security gates.

All corrections require final current-source CI and applicable disposable installation/recovery acceptance. New external timing improvements are NOT MEASURED; no approved rc.2 or production authorization is granted.

## Expanded historical and installation evidence

The full retained log set now contains35logs/23524119bytes, including all retrievable failed1073-1078jobs.1077completed13/13success;1078backendfailed but its log endpoint returns404BlobNotFound and unfinished pytest step metadata. No software or runner cause is invented for that missing log. EVIDENCE-INDEX.json lists every retained checksum. Raw logs remain in the private delivery archive, not in Git.

The legacy scripts/restore.sh also allowed FORCE_RESTORE=YES into a nonempty source database and suggested deleting Compose volumes. It now refuses source/live targets, forced overwrite, nonempty/unverified targets and that destructive recommendation. Only an empty isolated restore_* SQL target is accepted. Encrypted host recovery remains the separately documented matching-release procedure, not this legacy shim.

The new administrator-only Settings setup guide was exercised in the actual application:7review steps, persisted browser-local progress, existing configuration links, operator denial and technician redirect. No server settings/approval database was added; no checkbox enables integrations. CLI administrator initialization remains private. The initial wrong browser assertion and its protected failure log were retained; the corrected contract passed8checks/34PNGs.

## First current-candidate static gate failure

Candidate7bc501e workflows1081/1082 failed the installer static-review gate because changed subprocess statement fingerprints had not been reconciled. This gate was missed before that push; the failure is retained, not called environmental or suppressed. Every new LOW result was reviewed against exact argv, authorization, environment and protected-log semantics; stale fingerprints were removed, and bootstrap uses fixed /bin/bash. The unchanged exact gate now reports45reviewed/0unreviewed/0HIGH locally;93focused regression tests passed. Current final CI must independently pass this correction. No performance timing is inferred from static review.

## Independent VM image gate

Corrected-static candidatebaad457 push1083 passed its dependency-security and backend gates but independent VM job151996227935 stopped before guest boot with Canonical Ubuntu image digest mismatch. The manifest paired a mutable /current/ URL with reviewed20261017bytes. Actual failed download digest/size were not retained; a new Canonical build, transfer or upstream response cannot be distinguished from that record alone. The reference now selects the dated20261017archive while retaining exactly the same04e8f246...985b6c94 checksum; there is no mutable fallback or relaxed verification. The controller now records expected/observed digest, byte count and elapsed download time before any mismatch failure. Cloud access to Canonical returned Tunnel403; the restricted-domain grant confirmation did not complete and no settings changed. Archive availability/byte identity and recovery must be verified in final CI, not claimed from local network failure or unit tests. Both failed runs and original NO-GO status remain historical evidence.

## Packaged-source installation audit failure

A further actual bundle/clone differential found a package defect independent of monitoring. package_candidate used HEAD-only Git history; the installer Host.approved runs integration_manifest.py, which also requires the original PR86 commit34e54e226f93159adf7d2dc52548d36aad277b46 to prove its reviewed replay. An actual HEAD-only clone omitted this object and failed the audit. The corrected self-contained bundle advertises the candidate and explicitly required audit original via stable named heads, using a private temporary bare repository with read-only source object access. No source ref, candidate ancestry or working tree changes; alternative PR140/other branch contents are not bundled or installed. The corrected actual clone passes the same integration audit with exactly the candidate tree. Package checksum/reproducibility and non-ancestor retention tests passed15cases; exact Bandit gate remains45reviewed/0unreviewed/0HIGH. Final source CI must independently verify this correction before operator handoff.
