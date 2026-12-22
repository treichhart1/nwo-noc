# Operator installation handbook — noc-140-rc.1

Controlled isolated lab only. The operator does not need Codex access to Proxmox. **No production or live-integration approval is granted.** Use the final push workflow's test package and independently reviewed SHA256 from the PR ledger; the PR workflow package may identify its own synthetic merge checkout. Never choose a moving branch or assume a checksum is a production signature.

## 1. Prepare an empty Ubuntu VM

Follow PROXMOX-SIZING.md. Use Ubuntu Server24.04 LTS amd64, supported CPU ABI, persistent SSD/NVMe, approved private static addressing, DNS/NTP and VPN/MFA/SSH-key administration. Record hostname/private address/gateway/DNS/NTP, CPU/RAM/disk, datastore flush guarantees, approved management sources, backup destination and **public** age recipient. Do not record passwords/private keys in worksheets. The operator must configure networking/firewall/SSH; the installer does not do it automatically.

Keep PostgreSQL5432, Redis6379, backend8000 and dashboard18090 private. Check Docker port rules independently of host firewall defaults. No public DNS, port-forwarding, anonymous Grafana or automatic public certificate exposure. Existing services/port conflicts/NOC paths must be reviewed before changes; a fresh installer is not an upgrade script.

Install Git/Python tooling from approved signed Ubuntu repositories if needed to inspect the package. After package review and **separate authorization to provision this empty lab VM**, the existing `sudo bash scripts/release/bootstrap-ubuntu.sh` installs Ubuntu dependencies and starts Docker. It is for an empty disposable Ubuntu24.04 VM only, never an occupied host or upgrade. It now includes Python3.12/YAML, Git, Docker/Compose, CA certificates, OpenSSL, age and logrotate required by the guided workflow. Review apt source trust first; no `curl | bash`, security bypass or unsupported Docker downgrade is required.

## 2. Verify and restore the reviewed source package

Download `nwo-noc-test-installation-package` from the final push run into a new empty private working directory. It contains CANDIDATE.json, SHA256SUMS and one commit-named TAR.GZ. Compare SHA256SUMS with the independently reviewed final PR ledger before trusting it. Do not extract over existing files.

```sh
sha256sum -c SHA256SUMS
RC_ARCHIVE=$(python3 -c 'import json; print(json.load(open("CANDIDATE.json"))["archive"])')
mkdir nwo-noc-lab-source
tar -xzf "$RC_ARCHIVE" --no-same-owner -C nwo-noc-lab-source
cd nwo-noc-lab-source/nwo-noc-noc-140-rc.1
sha256sum -c CONTENTS.sha256
RC_COMMIT=$(python3 -c 'import json; print(json.load(open("CANDIDATE.json"))["commit"])')
RC_TREE=$(python3 -c 'import json; print(json.load(open("CANDIDATE.json"))["tree"])')
git clone --no-checkout ./source.bundle ./source
git -C source checkout --detach "$RC_COMMIT"
test "$(git -C source rev-parse HEAD)" = "$RC_COMMIT"
test "$(git -C source rev-parse 'HEAD^{tree}')" = "$RC_TREE"
cd source
git status --porcelain
```

Expected: checksum verification succeeds; exact reviewed40-character commit/tree; empty Git status. The actual identifiers are supplied by the package's checked CANDIDATE.json and START-HERE.md, not manual placeholders. Full reachable history preserves existing ancestry/upgrade checks. Never edit source to make a guard pass.

## 3. Read-only preflight and plan

```sh
python3 scripts/host/preflight.py --json
python3 scripts/host/lab.py plan --commit "$RC_COMMIT" --tree "$RC_TREE"
```

Resolve FAIL and review WARNING/NOT VERIFIED results for OS/architecture/CPU/RAM/disk/filesystem, Docker/Compose, network/DNS/time, permissions, ports/firewall and existing installs. No automatic network or firewall changes occur. Missing dependencies require separately approved provisioning, not a bypass flag. Plan mode does not install AI NOC.

Use the bootstrap command described above only after empty-VM provisioning authorization, then rerun preflight. Do not overwrite an existing compatible Docker installation with another distribution package; have the operator resolve occupied/incompatible hosts.

## 4. Prepare containers — separate authorization

On a trusted independent recovery workstation generate/store the private backup identity securely; transfer only its public age1 recipient to the lab. Approve an encrypted backup destination, actual private management access and native-risk review.

```sh
sudo python3 scripts/host/lab.py prepare --execute \
  --commit "$RC_COMMIT" --tree "$RC_TREE" --work /root/nwo-noc-lab
```

The guided tool prompts for authorization reference, private SSH hostname, backup destination description/public recipient, reviewed isolation/access/risk/custody controls and **PREPARE ISOLATED LAB**. It builds all four images, captures immutable identities, performs Python/npm audits including development dependencies and complete image scans/SPDX. Protected evidence is retained; no AI NOC installation happens yet. Package CI image IDs are evidence, not approved pullable registry references. Fresh local builds must pass their own checks; do not edit evidence or ignore findings.

## 5. Install — independently authorize after review

```sh
sudo python3 scripts/host/lab.py install --execute \
  --commit "$RC_COMMIT" --tree "$RC_TREE" --work /root/nwo-noc-lab
sudo ./verify.sh --controlled-test
```

Confirm **INSTALL ISOLATED LAB** only after reviewing preparation. Existing installer initializes PostgreSQL with the full43-revision chain through0043_customer_health, private persistent storage, services/workers, restricted ingress and secure application credentials. It privately prompts twice for the administrator password (16–72UTF-8 bytes). Default lab username is `admin`; there is **no default password**. Never put a password/private key in arguments, shell history, environment variables, logs or public artifacts.

Expect healthy backend, worker/planning worker, PostgreSQL, Redis, frontend, migration head and private ingress; all live collectors, Powercode, native messages, public publication and RF remediation remain disabled. Failure must preserve state and logs. Do not delete volumes/databases to retry or silently turn install into upgrade.

## 6. Private dashboard and first login

```sh
sudo systemctl status nwo-noc.service nwo-noc-ingress.service --no-pager
sudo openssl x509 -in /root/nwo-noc-lab/lab.crt -noout -fingerprint -sha256
```

Verify the TLS fingerprint independently. On the operator workstation, use the exact private SSH hostname printed by the guided summary:

```sh
ssh -L 18090:127.0.0.1:18090 APPROVED_PRIVATE_LAB_SSH_HOST
```

`APPROVED_PRIVATE_LAB_SSH_HOST` is the operator's own approved hostname, not a source identifier or credential. Browse `https://localhost:18090/` through the private tunnel; establish trust in the reviewed lab certificate without disabling application/provider TLS verification. The lab certificate expires after7days and is not production PKI. Log in as admin with the privately chosen password. Follow CONFIGURATION.md using synthetic records only.

## 7. Backup, scheduling and reboot

After separately authorizing the lab verification operations:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py backup --controlled-test --quiesce
sudo systemctl status nwo-noc-backup.timer --no-pager
sudo systemctl list-timers nwo-noc-backup.timer --all
sudo systemctl start nwo-noc-backup.service
sudo journalctl -u nwo-noc-backup.service --since today --no-pager
sudo ./verify.sh --controlled-test
sudo reboot
# Reconnect through the approved private route after reboot:
sudo /opt/nwo-noc/current/verify.sh --controlled-test
sudo systemctl status nwo-noc.service nwo-noc-ingress.service nwo-noc-backup.timer --no-pager
```

Quiescing briefly interrupts the lab; schedule it deliberately. Keep backup private and encrypted, verify integrity and perform independent recovery. Never paste unredacted logs into public issues. Scheduled backup success does not prove off-site delivery; the operator supplies independent encrypted storage and custody. Existing BACKUP_RESTORE.md covers database/configuration/documents/FCC snapshots/encryption keys and actual restore tests.

## 8. Upgrade and failure recovery

Use UPGRADE.md and the approved target's `upgrade.sh`; it verifies source/manifest compatibility, backup success, staging, migrations and post-switch health. Do not run it with an arbitrary branch or fabricate `upgrade_from`. Existing disposable tests cover guarded upgrades and failures; no general historical version compatibility is implied beyond explicit approved entries.

If migration or service startup fails: stop, preserve protected state/logs/backups, identify whether the database changed, retain the previous release and follow the documented recovery procedure. There is no promise of automatic rollback for irreversible migrations and no silent database restore over newer data. Restore into a disposable second host first, with the source powered off; verify authentication, documents, keys, historical monitoring/FCC records and reboot.

## 9. Troubleshooting and stop criteria

Use `sudo ./verify.sh --controlled-test`, `systemctl status` and protected `journalctl -u nwo-noc.service -u nwo-noc-ingress.service`. Distinguish not-configured optional integrations from failures. For signature/source/image mismatch, unreviewed vulnerabilities, missing secrets, permissions or occupied installation: stop and correct the actual cause. Use a new authorized preparation directory while retaining failed evidence; do not overwrite or delete databases. No flag in this handbook authorizes production or live providers.


Current installation entry and first-run guide: see [NOC-140F controlled installation](../NOC-140F/INSTALLATION.md). Historical release evidence remains unchanged; this reference does not authorize production or qualify rc.2.
