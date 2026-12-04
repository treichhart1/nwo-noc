# Proxmox / Ubuntu24.04 operator preparation

Planning only. No access to a Proxmox or NWO server is needed or authorized. Operator approval, VM creation, networking, actual VPN/MFA, firewall, signing and installation remain separate gates.

## VM worksheet and sizing

Record host/Proxmox version, CPU model/type, reserved resources, vCPUs/RAM, datastore/filesystem/flush guarantees, private bridge/VLAN, approved static IP/gateway, DNS/NTP, VPN/MFA owners and independent encrypted backup destination. Never collect passwords or private keys in the worksheet.

Minimum controlled lab planning:4 modern dedicated vCPUs,8GiB RAM,100GiB persistent SSD. Preferred operational planning:8 modern dedicated vCPUs,16GiB RAM,250GiB or more enterprise SSD/NVMe, reliable power-loss protection and independent backup storage. These are recommendations, not actual hardware capacity certification. Synthetic2CPU/768MiB backend and2CPU/1024MiB PostgreSQL benchmark limits remain unchanged.

Use Ubuntu Server24.04 LTS amd64 with supported x86-64-v2 CPU exposure. Avoid overcommit, ballooning/swap pressure and contended storage; reserve resources for Proxmox. Choose appropriate VirtIO/SCSI drivers and a cache/storage mode honoring guest flush/fsync. Do not disable barriers, fsync, full_page_writes or synchronous_commit. Monitor thin-pool actual free space. VM snapshots are not independent application-consistent backups.

Keep PostgreSQL, monitoring outbox, documents, configuration and keys persistent. Plan additional capacity for telemetry/Grafana history, LiDAR/coverage, licensed Fabric, uploads, retained releases and backups. Measure growth before selecting retention; no precise production storage/day estimate is established here.

## Security prerequisites

Use an approved private bridge/VLAN and routed management access, VPN-only administration with actual MFA, SSH keys, source restrictions and default-deny firewall. Operator configures static addressing, DNS/NTP, firewall and SSH. This milestone changes none of them. Verify time synchronization and private TLS trust/expiry/renewal.

Check Docker published-port exposure independently of host firewall defaults. PostgreSQL5432, Redis6379, backend8000 and loopback dashboard18090 must not be public. Permit only approved VPN/SSH/private TLS access. Restrict outbound DNS/NTP, signed package/registry updates and individually approved device/provider endpoints. Device8729, HTTPS443 or verified SNMPv3 UDP161 permissions apply only to explicit scoped addresses; no discovery scanning. Deploy the malware scanner and authenticated definition-update procedure through operator approval. Actual definition freshness, VPN/MFA and external reachability need evidence.

## Read-only checks and controlled lab

Run in the separately downloaded reviewed checkout:

```sh
git status --porcelain
git rev-parse HEAD HEAD^{tree}
python3 scripts/host/preflight.py --json
python3 scripts/host/lab.py plan --commit "$REVIEWED_COMMIT" --tree "$REVIEWED_TREE"
```

Use the actual final reviewed PR head/tree, not an old example. Expected: clean source, no existing installation, supported OS/architecture/RAM/disk/filesystem and prerequisites. Resolve FAIL and review WARNING/NOT VERIFIED network checks. Supported prerequisites include Python3.12/YAML, Git, Docker>=24, Compose>=2.24, OpenSSL, age, CA certificates and existing installer requirements.

Only after separate authorization on an empty isolated VM:

```sh
sudo python3 scripts/host/lab.py prepare --execute --commit "$REVIEWED_COMMIT" --tree "$REVIEWED_TREE" --work /root/nwo-noc-lab
# Separate installation authorization after image/audit/approval review:
sudo python3 scripts/host/lab.py install --execute --commit "$REVIEWED_COMMIT" --tree "$REVIEWED_TREE" --work /root/nwo-noc-lab
sudo ./verify.sh --controlled-test
```

Existing guided prompts separately authorize preparation/installation, validate source/tree and all four immutable images, preserve audits and reject existing installs. No commands above were executed on an operator server. Controlled-test manifests/temporary TLS do not authorize production. Production requires independently trusted Ed25519 manifest verification, exact source/image digests, SBOMs, complete audits/scans, provenance, legal/security approval and registry/publication approval. Never bypass signatures or substitute mutable tags.

## Administrator, backups and recovery

Use existing secure interactive administrator setup, no default or command-line password. Follow generated service/migration/setup status and verify all integrations disabled. Verify private TLS fingerprint independently and use the documented loopback dashboard tunnel, e.g. `ssh -L18090:127.0.0.1:18090 APPROVED_PRIVATE_SSH_HOST`. Start with synthetic inventory.

Configure only a public age recipient on the VM; keep its recovery identity separately. Follow BACKUP_RESTORE.md, including existing manager backup `--controlled-test --quiesce`, encrypted integrity verification, scheduled backup service/timer and restoration of database/configuration/documents/FCC snapshots/keys. Verify authentication, monitoring history, reboot and second-host recovery with the source powered off. CI VM recovery does not prove physical off-site recovery.

Use upgrade.sh only with approved target and verified backup. Preserve configuration and migration preflight. Failure after migration does not authorize silent rollback over newer data; stop, preserve staged releases/logs and follow UPGRADE.md recovery. Never delete databases or volumes to retry.
