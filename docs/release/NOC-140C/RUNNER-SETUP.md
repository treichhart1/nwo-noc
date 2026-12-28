# Isolated qualification runner — operator procedure

> The image and kit downloads below are no longer published by CI. Use the current [qualification host procedure](../NOC-143/QUALIFICATION-HOST.md); this page remains the reference for Ubuntu and Docker preparation.

This procedure creates a **disposable offline test executor**, not an AI NOC installation or production approval. Do not run it on an existing NWO/Proxmox production host. No production credentials, real customers, provider tokens, FCC Fabric or hardware access are needed. Synthetic fixtures only. Do not format an existing disk or change an existing network automatically.

## VM specification

UseUbuntu24.04LTS/amd64, at least4 dedicated available modern CPUs (8 recommended to leave host headroom),8GiBRAM minimum/16GiBpreferred,200GiBpersistentSSD/NVMe ext4 (at least80GiBfree at preflight), reliable flush/power protection. The benchmark still enforces backend2CPU/768MiB andPostgreSQL2CPU/1024MiB,8 polling threads,pool10. The companion shares the backend ceiling. Extra VM capacity is for Docker, the OS and the evidence controller, not increased benchmark quotas. No memory ballooning or shared overloaded storage during qualification. These are executor recommendations, not certified production sizing.

Provide a private static management IP, approved DNS/NTP, VPN/MFA-protected administration and SSH keys. Inbound default deny; allowSSH22 only from the approved VPN management source; no dashboard, PostgreSQL, Redis or provider callback inbound ports. Approved outboundDNS53/NTP123/HTTPS443 to official Ubuntu/Docker/GitHub/Actions artifact and security-registry hosts only as required. GitHub-hosted Actions uses outbound connections and needs no inbound runner port. Do not alter operator firewall, SSH or addressing from these scripts. Operator must establish/review those controls before execution. Keep live integrations and unrestricted equipment egress disabled.

Reserve an uninterrupted lease **at least8h for six-hour**,5h for matched comparison,12h minimum (16h recommended) for two serial combined capacity executions. Allow additional time to build/scan/collect evidence. Continuous execution lifetime cannot be proven in advance; a signed-in operator attestation is not a measured result.

## Ubuntu preparation — authorized empty test VM only

These commands change this disposable VM and require separate operator authorization. Review the official DockerUbuntu installation instructions at https://docs.docker.com/engine/install/ubuntu/ first. Distribution packages must meet the preflight floorDockerEngine28+,Compose2.24+; do not disable preflight for an older/insecure runtime.

```bash
set -euo pipefail
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04
test "$(uname -m)" = x86_64
nproc; free -h; lsblk -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS
findmnt -T /var/lib; timedatectl status
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg git python3 util-linux
sudo install -m 0755 -d /etc/apt/keyrings
curl --fail --proto '=https' --tlsv1.2 https://download.docker.com/linux/ubuntu/gpg -o /tmp/noc-docker.asc
fingerprint=$(gpg --show-keys --with-colons /tmp/noc-docker.asc | awk -F: '$1=="fpr" {print $10; exit}')
test "$fingerprint" = 9DC858229FC7DD38854AE2D88D81803C0EBFCD88
sudo install -m 0644 /tmp/noc-docker.asc /etc/apt/keyrings/docker.asc
printf '%s\n' 'deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable' | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo install -d -m 0700 -o "$USER" -g "$(id -gn)" /srv/noc-qualification /srv/noc-qualification/evidence
sudo docker info --format '{{json .}}'
sudo docker compose version
stat -fc %T /sys/fs/cgroup
findmnt -T /var/lib/docker -o TARGET,SOURCE,FSTYPE,OPTIONS
findmnt -T /srv/noc-qualification/evidence -o TARGET,SOURCE,FSTYPE,OPTIONS
```

If either storage path is not persistentext4, stop. Operator must attach/format an explicitly approved empty disk and configure persistent mounts before Docker data or evidence is created. Do not use loopback tmpfs, overlay, VFS or a symlink to disguise storage. DefaultUbuntu24.04 usescgroupv2/systemd; `cgroup driver none` is a hard failure. The runner account needs local Docker access, which is root-equivalent: grant it only on this disposable VM with no unrelated data. Do not grant Docker membership on a production host. Re-login after an explicitly authorized test-user Docker-group change, or use a dedicated isolated executor account. Never pass secrets through command arguments.

## Source, images and input review

Obtain `noc140c-qualification-runner-kit` from the **final reviewed workflow** and independently verify its artifact digest/checksum via the GitHub run record. The archive is deterministic and contains `SOURCE.json` (exact commit/tree), innerSHA256SUMS, runner scripts and this guide. It is **not an installer, complete source checkout, production signature or approvedrc.2**. Check hashes before extraction; extract only into an empty test directory. Use the exact identifiers from this archive, not a moving branch:

```bash
set -euo pipefail
cd /srv/noc-qualification
sha256sum -c SHA256SUMS
tar -xzf noc140c-qualification-runner-review-only.tar.gz
cd noc140c-qualification-runner
sha256sum -c SHA256SUMS
REVIEWED_COMMIT=$(python3 -c 'import json; print(json.load(open("SOURCE.json"))["source_commit"])')
REVIEWED_TREE=$(python3 -c 'import json; print(json.load(open("SOURCE.json"))["source_tree"])')
git clone https://github.com/treichhart1/nwo-noc.git /srv/noc-qualification/source
cd /srv/noc-qualification/source
git checkout --detach "$REVIEWED_COMMIT"
test "$(git rev-parse HEAD)" = "$REVIEWED_COMMIT"
test "$(git rev-parse HEAD^{tree})" = "$REVIEWED_TREE"
test -z "$(git status --porcelain)"
```

Download the corresponding `noc140c-combined-test-images` and `noc140c-combined-image-security` artifacts from the **same run** into separate private directories. Verify their outer GitHub digests and innerSHA256SUMS; load `images.tar.gz` only after checking. Compare exact loaded image IDs to `identities.txt`. Preserve full Trivy JSON,SPDX,provenance/license files. Scans must be<=24h old and contain0HIGH/CRITICAL; rescan the exact unchanged immutable images if they expire. Native lower-severity/vendor/licensing risks remain separately reviewable. Do not invent a clean scan or use an unreviewed tag. No registry publication or production key is necessary.

```bash
cd /srv/noc-qualification/images
sha256sum -c SHA256SUMS
gzip -dc images.tar.gz | docker load
docker image inspect --format '{{.Id}}' noc140c-combined-backend:test noc140c-combined-postgres:test > actual-identities.txt
cmp identities.txt actual-identities.txt
BACKEND_IMAGE=$(sed -n '1p' identities.txt)
POSTGRES_IMAGE=$(sed -n '2p' identities.txt)
cd /srv/noc-qualification/source
```

The following values require the operator's actual isolated-test authorization reference and lease expiry, not production approval. Set them interactively without secrets:

```bash
read -r -p 'Isolated-test authorization reference: ' AUTH_REFERENCE
read -r -p 'Reserved UTC lease expiry (ISO8601, e.g. YYYY-MM-DDTHH:MM:SSZ): ' LEASE_EXPIRY
umask 077
python3 scripts/release/qualification_runner.py prepare \
  --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" \
  --security /srv/noc-qualification/security --customers 500 \
  --authorization-reference "$AUTH_REFERENCE" --lease-expires-at "$LEASE_EXPIRY" \
  --inputs /srv/noc-qualification/inputs.json
python3 -m json.tool /srv/noc-qualification/inputs.json
python3 scripts/release/qualified_environment.py \
  --inputs /srv/noc-qualification/inputs.json --evidence /srv/noc-qualification/evidence \
  --phase six-hour --output /srv/noc-qualification/inspection.json
```

Read-only inspection intentionally exits2 until the explicit kernel probes have run. Missing prerequisites produceBLOCKED rows with remediation; do not bypass them. Inputs must be a private regular0600 file, contain exact source/image/scan identities and no credentials. Authorize kernel probes separately: they create two networkless,read-only,capability-free containers, verify actual CPU throttling and deliberate memory-limitOOM, then remove only those owned probe containers. This is not an applicationOOM or test failure. Failure to remove an owned probe fails closed.

## Plan and execute

```bash
cd /srv/noc-qualification/source
python3 scripts/release/qualification_runner.py run --inputs /srv/noc-qualification/inputs.json --evidence /srv/noc-qualification/evidence --phase six-hour
# After reviewing the plan and explicitly authorizing this isolated workload:
python3 scripts/release/qualified_environment.py --inputs /srv/noc-qualification/inputs.json --evidence /srv/noc-qualification/evidence --phase six-hour --probe-runtime --output /srv/noc-qualification/enforcement.json
python3 scripts/release/qualification_runner.py run --inputs /srv/noc-qualification/inputs.json --evidence /srv/noc-qualification/evidence --phase six-hour --execute
```

`--phase original`, `--phase matched` and `--phase combined` use the same plan/execute contract. Refresh the reviewed lease/scans before each phase; do not extend timestamps falsely. `combined` runs two predetermined500/1000/2500 executions and reconciles both; it retains failures and never retries unchanged software for a favorable result. `matched` runs inline/process sequentially on the same boot; summarize using `scripts/release/summarize_matched.py RUN/matched-inline.json RUN/matched-process.json --output RUN/comparison.json`. The real six-hour phase runs721 real-clock rounds with the approved500-customer combined profile and mature1000-sample/device history, retaining all data. Never substitute a shorter diagnostic. All original caps and15s assertions remain mandatory. Monitoring-only six-hour evidence cannot qualify this combined milestone.

Outputs are private timestamped run directories with preflight, command logs, raw JSON, execution status andSHA256SUMS. Nonzero exit isFAIL/BLOCKED, never an approved release. Archive them before VM destruction:

```bash
cd /srv/noc-qualification/evidence
find . -name SHA256SUMS -print
# For each completed run, enter its directory and run sha256sum -c SHA256SUMS.
# Review logs for synthetic-only content; preserve failures alongside successes.
tar -czf /srv/noc-qualification/qualification-evidence.tar.gz .
sha256sum /srv/noc-qualification/qualification-evidence.tar.gz
```

Copy the reviewed evidence to approved independent storage. A VM archive is not physical off-site recovery. No release package is signed/published by this tool.

## Optional ephemeral Actions runner

Prefer one-shot manual CLI on the isolated VM unless the repository plan can **enforce a runner-group selected-workflow restriction**. Labels are not a security boundary. Never attach a root-equivalent Docker runner to arbitrary public pull requests, a persistent production machine or a repository where untrusted workflows can target it. Do not register at all if selected-workflow isolation is unavailable. Manual execution needs no runner token.

An authorized repository administrator may use the disabled example `deploy/qualification/self-hosted-workflow.yml.example` on a separately approved control ref/environment. It has workflow_dispatch only, noPR trigger, no persisted checkout credentials, restricted runner group and approvalenvironment; this change does not enable it or merge aPR. Download the GitHub Actions runner only from the official actions/runner release; independently verify the release asset SHA256 before extracting. Run `./config.sh --ephemeral --disableupdate --url https://github.com/treichhart1/nwo-noc --runnergroup restricted-offline-qualification --labels noc140c-ephemeral` interactively, providing a short-lived registration token at its prompt (neverargv/history/logs). Do not run as root, persist production secrets or grant native integration credentials. Use `./run.sh` for one job only. Package/version/security updates are operator-controlled and reviewed before reuse.

## Cleanup and failure handling

Preserve every raw result and checksum before cleanup. Do not run global `docker system prune`, remove unrelated containers/volumes, delete databases or rewrite evidence. The harness removes only its uniquely named disposable resources; if interrupted inspect retained names/logs and approve targeted cleanup. Remove ephemeral runner registration after its one job, invalidate its registration token, and destroy **only this separately identified disposable VM** after archive verification. Reboot/recovery/installation acceptance remains in the original13-job workflow and is not inferred from a benchmark. Six-hour/combined failures remainNO-GO and require investigation, not unchanged reruns.

### Preflight edge-case protections

The networkless memory probe explicitly sets64MiB RAM **and64MiB total memory+swap**, so the deliberate96MiB allocation verifies enforcement even when the test VM has swap. This probe-only setting does not alter the original backend/PostgreSQL profile. If the private evidence directory is missing or unsafe, the execution utility returns the structuredBLOCKED preflight/remediation without creating directories or attempting commands. Reconciliation is bounded120s. These checks have dedicated regression coverage.
