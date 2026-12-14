# Isolated installation and qualification are separate

This source adds a one-command **controlled lab** entry; it does not grant production approval or qualify performance. Use only the exact final reviewed source/package and current independently verified hashes from PR155. Keep historical packages and failed evidence unchanged. No approved rc.2 is generated while combined/six-hour gates remain unresolved.

## Installation from the verified test package

Download the final push workflow's `nwo-noc-test-installation-package`, verify its independently reviewed outer SHA-256, extract without root into a new directory and verify the inner inventory. The current version is `noc-140f-unqualified`; it is not an approved release. From the extracted candidate directory, the single interactive command is:

```sh
sudo bash install.sh
```

The archive entry verifies all CONTENTS hashes, restores the exact bundled Git revision and tree plus the required non-ancestor integration-audit proof into a new commit-named checkout and delegates to the existing source installer. It refuses symlinks, dirty/wrong checkouts and existing NOC paths. On a minimal Ubuntu24.04 host, missing Git/Python prerequisites require an explicit **BOOTSTRAP ISOLATED LAB** confirmation. The existing dependency bootstrap preserves an installed working Docker engine/plugin; no operator VM rebuild, Docker reinstall, address/firewall/SSH change or production credential is requested.

The source's no-argument installer selects lab mode only after **ISOLATED LAB**, checks readiness before expensive image builds, then reuses existing separate **PREPARE ISOLATED LAB** and **INSTALL ISOLATED LAB** approvals. Production explicit-manifest invocations and production signature checks remain unchanged. Full audits, SBOMs, immutable image identities, source/migration verification, private TLS, public age recipient, independent backup custody and private management review remain mandatory. Do not make a failed gate pass by editing source, approvals, scans or storage settings.

The tool prints four main phases and per-build/audit start/completion/elapsed status. Full build/audit output remains in protected work logs; `.status.json` records identify failed/timed-out steps without exposing credentials. Compose failures/timeouts retain0600stderr in the existing0700host log directory; console errors identify the operation and protected path, not raw secret-bearing output. Existing failed directories are retained. A complete, current prepared manifest may be re-reviewed without rebuilding it; partial/invalid preparation is never silently overwritten.

On success, the existing installer applies **all43 migrations through0043_customer_health**, initializes the administrator using the private password prompt, starts the managed systemd services and verifies application/database/ingress health. There is no default administrator password. Do not put passwords or private encryption keys in arguments, environment exports, logs or worksheets.

## Private first login and setup

Use the approved private SSH tunnel printed by installation:

```sh
ssh -L 18090:127.0.0.1:18090 APPROVED_PRIVATE_SSH_HOST
```

The hostname is an operator-specific nonsecret value. Verify the lab TLS fingerprint independently; do not disable certificate verification. Open `https://localhost:18090/?workspace=settings` and log in with the privately initialized administrator account.

The administrator-only first-run guide walks through private access, sites/devices, topology/IPAM, monitoring, synthetic customers, scoped communication settings and recovery. It links the **existing** configuration forms rather than adding another settings database. Its progress is stored only in that browser and is explicitly not a server configuration change, live-integration authorization, security attestation or production approval. Operators/technicians cannot access it. No global organization-profile store or automated host/network configuration is claimed. All live integrations, customer delivery, public publication and remediation remain disabled.

## Simple existing operations

From the installed current release:

```sh
sudo /opt/nwo-noc/current/verify.sh --controlled-test
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py backup --controlled-test --quiesce
sudo systemctl status nwo-noc-backup.timer --no-pager
```

The backup command intentionally quiesces application writers, including optional workers that were already running. It resumes only those previously active; it never enables disabled integrations. Use an approved downtime window. Scheduling success is not proof of independent off-site delivery or restore.

For an approved target with its reviewed controlled-test manifest, the existing update entry remains one invocation:

```sh
sudo bash upgrade.sh --controlled-test --approval APPROVED_TARGET_MANIFEST
```

`APPROVED_TARGET_MANIFEST` is an operator-specific protected file, not a fabricated manifest or a bypass flag. Explicit `upgrade_from`, source/image/scan checks, encrypted backup and migration compatibility remain required. Follow root UPGRADE.md and BACKUP_RESTORE.md for exact restore arguments and matching-release recovery. Neither this guide nor a shell command authorizes automatic rollback of irreversible database migrations or restoration over newer data.

For nondestructive retirement, the existing managed `service-stop` operation stops application workers, Redis and PostgreSQL while retaining state/volumes. Automated destructive uninstall/wipe is **unsupported**; no cleanup command deletes existing application data, unrelated services or failed evidence. Interrupted install/upgrade guards remain visible and require matching-release recovery review.

## Qualification VM

Do not install the application into the active qualification workload or mix an unapproved GUI workload into matched timing evidence. Installation/recovery is exercised on disposable CI Ubuntu hosts independently. Tim's already-prepared qualification VM and `/srv/noc-qualification` assets remain intact. The versioned one-file operator helper reuses those images/current checksum-bound scans where valid and makes no infrastructure changes.

After all final required CI jobs and artifacts are reviewed, use the published helper's checksum-pinned `prepare --execute` command, then **one** `baseline --execute` command. It captures surviving old baseline values without modifying old attempts, runs preflight/smoke and one corrected ProfileA, and packages private phase/round/resource evidence. The exact commands and helper hash belong to the final commit's PR ledger; never reuse the old1e helper for the corrected source. The full matrix is not automatically launched.

External preparation and actual monitoring latency must be reported separately. The helper preserves the original workload, quotas, raw history, integrity, receipts,15s target and full durability. Separate1800s preparation/execution budgets are documented in PHASE-BUDGETS.md. Current Cloud execution is not a qualified substitute for the existing dedicated VM. No additional operator benchmark is requested before current-source software/installation validation completes.
