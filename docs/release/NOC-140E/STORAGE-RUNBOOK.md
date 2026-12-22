# Isolated PostgreSQL storage investigation

This supplements the [existing qualification runner procedure](../NOC-140C/RUNNER-SETUP.md); it does not install AI NOC on an operator server. Use a disposable Ubuntu24.04amd64 executor, preferably8dedicatedCPUs/16GiBRAM/200GiB persistent ext4 SSD/NVMe with80GiBfree, Docker28+,Compose2.24+,cgroupv2 and enforced original container quotas. Reserve at least8hours for the six-hour phase including preparation/evidence. Reserve separate longer leases for controls and two serial full combined executions. PrivateVPN/MFA/SSH management, approvedDNS/NTP and restricted outboundHTTPS only; no application/public/provider inbound ports. Never expose a privileged persistent runner to untrusted PRs.

No actual Proxmox, production LibreQoS, Powercode, customer or equipment access is needed. The current Cloud host3CPU/drivernone/VFS/overlay is not eligible. A GitHub executor must pass its **actual** storage assessment; do not assume adequate capacity. Failure isBLOCKED, not permission to skip preflight. Continue independent software work.

The first GitHub assessment reported a virtual disk with `nobarrier`. Current qualification rejects `nobarrier`, `barrier=0`, disabled journal recovery and read-only mounts. Use the default protected ext4 ordering on a separately provisioned isolated test disk; obtain the VM/storage provider's flush and power-loss guarantees. Do not remount the GitHub host, create a loopback filesystem to disguise its backing storage, or infer protection from low measured latency. Merely passing mount checks still does not certify the physical device. No production host change is authorized.

## Prepare and assess storage

Use the reviewed current-source runner kit, independently verified source commit/tree, exact scanned image IDs and existing input approval procedure. Preserve the historicalNOC-140C kit and evidence; do not overwrite them. The new kit remains unqualified and contains no production signing material.

After operator authorization on an **empty isolated test VM**, follow the existing guide's Ubuntu/Docker/filesystem setup. Do not automatically format disks or change network/SSH/firewall settings. The operator must provision persistent ext4 mounts first. Nonrotational/virtual disk metadata is not proof of physical SSD, flush guarantees or power-loss protection.

```bash
set -euo pipefail
umask 077
cd /srv/noc-qualification/source
install -d -m 0700 /srv/noc-qualification/storage-assessment
python3 scripts/release/storage_assessment.py \
  --directory /srv/noc-qualification/storage-assessment \
  --output /srv/noc-qualification/storage-plan.json
```

Expected: `PLAN ONLY` after4+availableCPU/cgroupv2/ext4/free-space checks. `BLOCKED` exits2 with exact remediation and no test-file writes. Review actual `findmnt`/`lsblk` metadata and the storage backing declaration from the VM operator.

```bash
read -r -p 'Isolated-test authorization reference (no secrets): ' AUTH_REFERENCE
python3 scripts/release/storage_assessment.py \
  --directory /srv/noc-qualification/storage-assessment \
  --output /srv/noc-qualification/storage-measured.json \
  --execute --authorization-reference "$AUTH_REFERENCE"
```

This performs64bounded4KiB private-file lifecycles, retaining every write/file-fsync/publish-directory-fsync/remove-directory-fsync duration,median,p95,p99,max and partial failures. It removes only its generated private directory. It never opens a raw device or existing application file, tunes the host or certifies durability. No arbitrary IOPS threshold silently grants qualification. Inspect long tails and source/device identity before proceeding.

## Fixed matched experiments

Prepare `inputs.json` using the existing `qualification_runner.py prepare` command and reviewed immutable backend/PostgreSQL IDs, current full Trivy JSON and an actual reserved lease. These are **test** authorization inputs, not production signatures. Keep inputs0600 and never include passwords/private keys. Scans must be no older than24hours and contain0HIGH/CRITICAL. Use the existing `qualified_environment.py --probe-runtime` procedure to verify actual enforcement on the isolated VM; never treat a configured Docker limit as proof.

For the NOC-140E run, download `noc140e-storage-images`, `noc140e-storage-security` and `noc140e-runner-kit` from the same reviewed workflow. Verify their GitHub artifact digests before extraction. Keep the directories private and separate. The image archive contains no production credentials:

```bash
cd /srv/noc-qualification/images
sha256sum -c SHA256SUMS
gzip -dc images.tar.gz | docker load
docker image inspect --format '{{.Id}}' noc140e-backend:test noc140e-postgres:test > actual-identities.txt
cmp identities.txt actual-identities.txt
BACKEND_IMAGE=$(sed -n '1p' identities.txt)
POSTGRES_IMAGE=$(sed -n '2p' identities.txt)
cd /srv/noc-qualification/source
read -r -p 'Actual reserved UTC lease expiry (ISO8601): ' LEASE_EXPIRY
python3 scripts/release/qualification_runner.py prepare \
  --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" \
  --security /srv/noc-qualification/security --customers 500 \
  --authorization-reference "$AUTH_REFERENCE" --lease-expires-at "$LEASE_EXPIRY" \
  --inputs /srv/noc-qualification/inputs.json
```

Review the resulting source commit/tree and scan hashes against the kit's `SOURCE.json` and independently checked artifacts. The file must not already exist. `prepare` is not a grant of production approval or permission to execute; it leaves the reviewed plan/execute boundary intact.

```bash
python3 scripts/release/storage_experiments.py \
  --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" \
  --inputs /srv/noc-qualification/inputs.json \
  --output /srv/noc-qualification/storage-controls
```

Expected: read-only plan A–B–C–D–D–C–B–A. Review the [fixed hypotheses and decision rule](README.md). The output directory for execution must not already exist.

```bash
python3 scripts/release/storage_experiments.py \
  --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" \
  --inputs /srv/noc-qualification/inputs.json \
  --output /srv/noc-qualification/storage-controls \
  --execute
cd /srv/noc-qualification/storage-controls
sha256sum -c SHA256SUMS
```

Each trial verifies the actual PG and backend cgroup quotas and persistent ext4 volumes, uses the same scanned images and exact application source, and retains synchronized PG/kernel/container snapshots plus bounded individual commit/fsync events. No raw SQL, parameters, addresses, credentials or customer bodies are logged. All original data and transaction semantics remain intact. Event overflow, missing evidence, unexpected settings or identity/resource mismatch fail closed. Each storage trial has a30-minute subprocess bound; the controller reserves evidence time and stops before lease expiry. Raw completed-round journals and partial observations remain after interruption.

These short controls isolate monitoring only. To reproduce the concurrent500-customer profile, prepare fresh existing inputs with `--customers 500` and an actual **20-hour** lease, then add `--combined-customers 500` to both plan and execution commands. This selects eight full60-round real-clock trials, retains original60-minute preparation and full companion activity, and uses a two-hour per-trial bound plus evidence margin. Only the independent reviewed input's customer capacity is permitted. Do not attempt this on a GitHub-hosted six-hour lifetime, shorten it, or claim the48-round short mode includes combined activity. The minimum8-hour reservation remains applicable to the separately executed six-hour phase; a complete serial program requires longer/separate reserved leases.

`comparison.json` can identify a candidate **for further review**, never production approval. A faster isolated executor alone cannot prove the old I/O cause resolved. Counter deltas are asynchronous intervals and may include known concurrent/autovacuum/observer work. Compare PG-container I/O with per-device host I/O/writeback; do not infer other-host-process attribution from pressure or checkpoints alone. Do not sum nested timings or layered block devices. Distinguish write/sync times, waiting sessions, data-file operations and WAL bytes/FPIs. Unknown counters stay unavailable.

## Acceptance after a supported change

If no candidate meets the predetermined end-to-end criterion, retain `NO OPTIMIZATION ACCEPTED`, all raw results and NO-GO; do not keep retrying unchanged software. No production PostgreSQL configuration is changed by these tools.

If a candidate is supported, implement the smallest reviewed configuration consistently in the actual tested image/deployment, then run crash/failed-transaction recovery and independent second-host restoration with that configuration. Run the existing original18standard/60real-clock sustained rounds, all retained0/60/100/1000/2000-depth profiles, the120-round diagnostic, all13push+13PRjobs, and two full independent500/1000/2500customer60-round qualifications. Require every designated round<=15s, all samples/unique receipts and original resource/durability settings. Instrumented six-round diagnostics cannot satisfy those gates.

Only on an eligible executor with a genuinely sufficient lease, use the existing runner's `six-hour` phase with an explicitly reviewed combined customer profile. Require721real-clock observations spanning at least six measured hours, mature retained history, original1000devices/40POPs, complete integrity, no backlog/leaks and every measured round<=15s. Never substitute the120-round diagnostic or an overlay host. No approvedrc.2 while any requirement fails/is blocked.

## Evidence and cleanup

Archive the exact source/tree, imageIDs, raw scans/SPDX/provenance, input hashes, environment/storage assessment, every trial JSON/round journal, every observer snapshot/event, comparison, CI conclusions andSHA256SUMS before artifacts expire. Keep historical failures separate from later successful results. Encrypt/restrict any operator data; this workflow uses synthetic fixtures only. Do not archive private fixture environment files or database passwords.

The runner removes only newly generated `noc119-bench-<nonce>` containers/networks/volumes in its own trial. On interruption, inspect names and retained evidence first; never prune Docker globally or delete unrelated volumes. Cleanup never deletes application/production data or modifies host settings. Physical off-site recovery, actual VPN/MFA and live integration acceptance remain operator responsibilities.
