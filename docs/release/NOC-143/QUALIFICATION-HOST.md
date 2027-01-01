# Qualification host procedure

For all performance runs: original, combined and six-hour. This machine alone decides whether the 15-second limit is met: [policy](../PERFORMANCE-POLICY.md). This page is for the owner to run. It creates a separate, temporary machine and never touches VM106.

**Partly tried on a real host.** On 2027-01-01 the owner created the machine from the Ubuntu Server ISO and completed section 2. The cloud image download in section 1 failed there. The host check and phases were not run yet. The candidate check in section 3 was run with a real CI package. The phase script and the benchmark checks are covered by tests. Stop at the first error and keep its output.

**Installing from the ISO instead:** use the entire disk with LVM unticked, install OpenSSH and no snaps, then continue with section 2.

**Already have a qualification VM?** First run the two [read-only checks](../NOC-144/QUALIFICATION-VM-CHECK.md). If it is suitable, skip section 1 and any part of section 2 that is already done.

## Requirements

| Item | Required by the checker | Use this |
|---|---|---|
| System | Ubuntu 24.04 amd64, disposable, no real data | Official cloud image, checksum verified |
| vCPUs | 4 | 8, CPU type `host`, on a recent, fast processor |
| RAM | 8 GiB is the practical minimum | 16 GiB, ballooning off |
| Disk | 80 GiB **free** on ext4 | 200 GiB |
| Storage | Persistent ext4, journal and write barriers on. No `nobarrier`, tmpfs, overlay or loop file | SSD or NVMe with power-loss protection, `cache=none` |
| Docker | Engine 28 or newer, Compose 2.24 or newer, local socket | Docker's own packages |
| cgroup | Version 2, `systemd` or `cgroupfs` driver, limits really enforced | Ubuntu default: v2 and `systemd` |
| Clock | NTP synchronized | Ubuntu default |
| Time | See below | About 25 hours of runs, 30 reserved |

The benchmark keeps its own limits whatever the machine size: application 2 CPUs and 768 MiB, PostgreSQL 2 CPUs and 1,024 MiB.

**Warning:** the runs write to disk constantly for a day. If the machine shares storage or CPU with VM106 or LibreNMS, it can slow them down, and they can spoil the result. Use a node or disk with nothing important on it. If a production system slows down, stop the test machine at once with `qm stop`.

### Network

Inbound: SSH from the management network only. No route to equipment, billing or customer networks.

Outbound DNS and NTP, and HTTPS (HTTP too for Ubuntu packages) while preparing, to:

| Purpose | Hosts |
|---|---|
| Ubuntu | `cloud-images.ubuntu.com` (from Proxmox), `archive.ubuntu.com`, `security.ubuntu.com` |
| Docker | `download.docker.com`, `registry-1.docker.io`, `auth.docker.io`, and Docker's download servers |
| Scanner | `github.com`, `ghcr.io`, `pkg-containers.githubusercontent.com` |
| Image contents | `pypi.org`, `files.pythonhosted.org`, `proxy.golang.org`, `sum.golang.org`, `dl-cdn.alpinelinux.org` |

The benchmark containers use their own internal network and need no internet. A scan before each phase does.

### Time

| Phase | Reserve at least | Content |
|---|---:|---|
| `original` | 4 h | Standard, sustained and mature-history profiles |
| `combined` | 12 h, better 16 h | 360 rounds: 2 runs x 500, 1,000 and 2,500 customers x 60 rounds |
| `six-hour` | 8 h | 721 rounds in at least 21,600 measured seconds |

Run one phase at a time, in this order. Start the next only if the previous one passed.

## 1. Create the machine on Proxmox

Run as root on the Proxmox node. Set your own values first. `9143` must be an unused number; never use 106.

```bash
export VMID=9143 STORAGE=local-lvm BRIDGE=vmbr0 SSH_KEY=/root/qualification-key.pub
```

Look before creating. The storage needs 200 GiB really free, and the VM number must be reported as missing:

```bash
pvesm status; free -h; nproc; qm list; qm status "$VMID"
```

Download and verify the image. Continue only if it says `OK`:

```bash
mkdir -p /root/noc-qualification-image && cd /root/noc-qualification-image && wget -q https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img https://cloud-images.ubuntu.com/noble/current/SHA256SUMS && sha256sum --ignore-missing -c SHA256SUMS
```

Create, enlarge and start it:

```bash
qm create "$VMID" --name noc-qualification --ostype l26 --machine q35 --cpu host --sockets 1 --cores 8 \
  --memory 16384 --balloon 0 --scsihw virtio-scsi-single --net0 "virtio,bridge=$BRIDGE" --onboot 0 \
  --serial0 socket --vga serial0 \
  --scsi0 "$STORAGE:0,import-from=/root/noc-qualification-image/noble-server-cloudimg-amd64.img,cache=none,iothread=1,discard=on,ssd=1,backup=0" \
  --scsi1 "$STORAGE:cloudinit" --boot order=scsi0 \
  --ciuser nocqual --sshkeys "$SSH_KEY" --ipconfig0 ip=dhcp
```

```bash
qm disk resize "$VMID" scsi0 200G && qm start "$VMID"
```

If your network has no DHCP, use `--ipconfig0 ip=ADDRESS/PREFIX,gw=GATEWAY`. Find the address in your DHCP server, then connect with `ssh nocqual@ADDRESS`. Everything below runs **inside the new machine**.

## 2. Prepare Ubuntu and Docker

Update, stop automatic updates for the length of the test, and restart:

```bash
sudo apt-get update && sudo apt-get -y full-upgrade && sudo apt-get install -y ca-certificates curl gnupg git python3 python3-venv tmux && sudo systemctl disable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service && sudo reboot
```

Reconnect. Install Docker from its own signed repository. The key check must match:

```bash
curl -fsS --proto '=https' https://download.docker.com/linux/ubuntu/gpg -o /tmp/docker.asc \
  && test "$(gpg --show-keys --with-colons /tmp/docker.asc | awk -F: '$1=="fpr"{print $10; exit}')" = 9DC858229FC7DD38854AE2D88D81803C0EBFCD88 \
  && sudo install -m 0755 -d /etc/apt/keyrings && sudo install -m 0644 /tmp/docker.asc /etc/apt/keyrings/docker.asc \
  && echo 'deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable' | sudo tee /etc/apt/sources.list.d/docker.list \
  && sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin \
  && sudo usermod -aG docker "$USER" && echo "Docker ready"
```

Continue only if the last line says `Docker ready`. Docker access equals root access, which is acceptable only because this machine is disposable. Log out and in again, then compare with the table above:

```bash
nproc; free -h; df -h /; findmnt -no FSTYPE,OPTIONS /; docker info --format '{{.ServerVersion}} cgroup v{{.CgroupVersion}} {{.CgroupDriver}} {{.Driver}}'; docker compose version; timedatectl show -p NTPSynchronized
```

## 3. Check the candidate and build the images

Use the package from the accepted **push** run, and the commit, tree and archive SHA-256 handed over with it. The package says `NOT QUALIFIED`; that is correct until these runs are accepted. Sign in to GitHub on the management computer, open that run, download the artifact `nwo-noc-test-installation-package` and unzip it. GitHub keeps it for 30 days. Make a new private folder on the machine; an older `/srv/noc-qualification` stays as it is:

```bash
sudo install -d -m 0700 -o "$USER" -g "$(id -gn)" /srv/noc-144 /srv/noc-144/evidence
```

From the management computer, copy the `.tar.gz` to it:

```bash
scp nwo-noc-*.tar.gz nocqual@ADDRESS:/srv/noc-144/candidate.tar.gz
```

On the machine, save the approved values once. Use your own approval reference and the real end of the reservation in UTC, at least 30 hours ahead. Do not write a time you have not reserved.

```bash
cat > ~/noc-144.env <<'VALUES'
export NOC_QUALIFICATION_ROOT=/srv/noc-144
export COMMIT=PASTE_THE_COMMIT TREE=PASTE_THE_TREE ARCHIVE_SHA256=PASTE_THE_ARCHIVE_SHA256
export QUALIFICATION_DEVICES=500
export AUTH_REFERENCE='YOUR-APPROVAL-REFERENCE' LEASE_EXPIRES_AT='YYYY-MM-DDTHH:MM:SSZ'
VALUES
```

`QUALIFICATION_DEVICES=500` selects the [500-device class](../PERFORMANCE-POLICY.md#500-device-class), approved for the owner's own server. Leave the line out on any other machine: 1,000 is then used.

Check the archive, its contents and the source inside it. Continue only if the last line says `Source verified`:

```bash
. ~/noc-144.env && cd "$NOC_QUALIFICATION_ROOT" && echo "$ARCHIVE_SHA256  candidate.tar.gz" | sha256sum -c - \
  && mkdir candidate && tar -xzf candidate.tar.gz -C candidate --strip-components=1 \
  && (cd candidate && sha256sum --quiet -c CONTENTS.sha256) \
  && git clone -q --no-checkout candidate/source.bundle source && git -C source checkout -q --detach "$COMMIT" \
  && test "$(git -C source rev-parse HEAD) $(git -C source rev-parse 'HEAD^{tree}')" = "$COMMIT $TREE" \
  && test -z "$(git -C source status --porcelain)" && cd source && echo "Source verified"
```

The machine needs no GitHub account or key, so this also works after the repository becomes private.

```bash
cd /srv/noc-144/source && docker build -t noc143-backend:test backend && docker build -t noc143-postgres:test -f deploy/Dockerfile.postgres .
```

Look at the disk before spending a day on it. This writes a small file for about two minutes and removes it:

```bash
docker volume create noc-disk-check && docker run --rm -v noc-disk-check:/probe --entrypoint pg_test_fsync noc143-postgres:test -s 10 -f /probe/test; docker volume rm noc-disk-check
```

Read the `fdatasync` line under "one 8kB write". This is a warning, not a gate. In 56 CI runs, every one with an average sync of 1.88 ms or more under load missed the 15 second limit. Below that, only 3 of 49 did, because of a slow processor ([figures](PERFORMANCE.md#same-source-different-test-machines)). An idle disk is faster than a loaded one. If this check already shows more than about 1,000 `usecs/op`, choose better storage first. These figures are for 1,000 devices; at 500 the same machine has half the disk work ([trial](../NOC-144/TRIAL-500.md)).

## 4. Check the host

```bash
. ~/noc-144.env && cd /srv/noc-144/source && scripts/release/qualify_phase.sh original
```

This scans both images, records their identities, contents and source, checks the host and prints the plan. It runs no benchmark. Every check must say `PASS`. `BLOCKED` names the reason and the remedy; correct the machine, never the checker. Two small test containers are started and removed; one is stopped on purpose for using too much memory.

## 5. Run the phases

Work inside `tmux`, so a lost SSH connection does not end the run. Detach with Ctrl-B then D, and return with `tmux attach -t noc`.

```bash
tmux new -s noc
```

Start all three phases in the right order. Each one starts only if the one before it passed:

```bash
. ~/noc-144.env && cd /srv/noc-144/source && scripts/release/qualify_phase.sh original --execute && scripts/release/qualify_phase.sh combined --execute && scripts/release/qualify_phase.sh six-hour --execute && echo "ALL PHASES PASSED"
```

To run one phase alone, use only its part, for example `scripts/release/qualify_phase.sh combined --execute`.

Each phase repeats the scan and host check first, because scans may be at most 24 hours old. If a reservation ends too soon, the phase refuses to start; put a new real `LEASE_EXPIRES_AT` in `~/noc-144.env`. During a run, do not reboot, update, snapshot, back up, migrate or suspend the machine.

**Extra measurement of the new collectors.** This is information, not an acceptance gate, and it does not replace a phase. It shows whether the 18 to 20 second round seen on the development host also occurs on proper hardware. Run it after the phases:

```bash
cd /srv/noc-144/source && python3 -m venv /srv/noc-144/venv && /srv/noc-144/venv/bin/pip install -q --require-hashes --only-binary=:all: -r backend/requirements-test.lock
docker run -d --rm --name noc143-collector-db -p 127.0.0.1:55499:5432 -e POSTGRES_DB=nwo_noc -e POSTGRES_USER=nwo_noc -e POSTGRES_PASSWORD=disposable-test-only noc143-postgres:test && sleep 10
export DATABASE_URL=postgresql+psycopg://nwo_noc:disposable-test-only@127.0.0.1:55499/nwo_noc
(cd backend && for run in 1 2 3; do RF_INTEGRATION_TEST_DATABASE_URL=$DATABASE_URL SECRET_KEY=disposable-test-only-disposable-test-only ADMIN_PASSWORD=disposable-test-only /srv/noc-144/venv/bin/python -m pytest -q -s tests/test_combined_collectors_postgres.py; done) 2>&1 | tee /srv/noc-144/evidence/collectors.log
docker rm -f noc143-collector-db
```

## Accept or reject

Accept a phase only if the last line says `"status": "PASS"`. That line appears only when every round took at most 15 seconds and all samples and unique receipts are complete. One slow round fails the phase. Keep it; do not rerun unchanged software to get a better number. The [final acceptance criteria](../PERFORMANCE-POLICY.md#final-acceptance-criteria) cover all phases together. An interrupted six-hour run starts again from zero, and separate runs cannot be added together.

## 6. Collect and upload the evidence

Each run has a private `run-<time>` directory with the host check, logs, raw results, `execution.json` and `SHA256SUMS`. Include failed runs.

```bash
cd /srv/noc-144/evidence && for d in run-*/; do (cd "$d" && sha256sum --quiet -c SHA256SUMS && echo "$d OK"); done
```

```bash
cd /srv/noc-144 && tar -czf noc143-qualification-evidence.tar.gz evidence attempts && sha256sum noc143-qualification-evidence.tar.gz && ls -lh noc143-qualification-evidence.tar.gz
```

On the **management computer**, copy it and compare the hash:

```bash
scp nocqual@ADDRESS:/srv/noc-144/noc143-qualification-evidence.tar.gz . && sha256sum noc143-qualification-evidence.tar.gz
```

Attach that file and its hash to the development session. There `collect_qualification.py` (with `--devices 500` for that class) checks every file, the host checks, the source, the images and all rounds, together with both CI runs. The result is summarized under `docs/release/NOC-143/evidence/`. Do not attach it to GitHub while the repository is public. The data is synthetic, but logs can name the machine.

## 7. Clean up

Only after the hash matches on the management computer and a second copy exists.

On Proxmox, confirm that this is the right machine. The name must be `noc-qualification`:

```bash
qm config "$VMID" | grep '^name: noc-qualification$'
```

```bash
qm stop "$VMID" && qm destroy "$VMID" --purge && rm -r /root/noc-qualification-image
```

This permanently deletes the test machine and its disk.

## Why the available hosts do not qualify

`qualification_preflight.py` was run on the development host on 2026-12-28 ([result](evidence/preflight-development-host.json)): Docker storage uses `nobarrier`, the enforced host profile and clock check failed, and no reviewed image scan was supplied. GitHub runners were rejected earlier for the same `nobarrier` storage, and one GitHub job cannot last six hours plus preparation.
