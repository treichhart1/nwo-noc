# Can the existing qualification VM be used?

**Not known yet.** The development session has no access to the owner's Proxmox server, so the answer needs the two checks below. They only read. They change nothing, start nothing and do not touch VM106 or LibreNMS.

## What earlier records say

| Item | Recorded value | Requirement | On paper |
|---|---|---|---|
| System | Ubuntu 24.04 | Ubuntu 24.04 amd64 | Meets it |
| CPU | 8 vCPU | 4, better 8 | Meets it |
| Memory | 16 GB | 8 GiB, better 16 | Meets it |
| Disk | 210 GB, SSD-backed | 80 GiB **free** on ext4 | Depends on what is left |
| Docker | overlay2, cgroup v2, enforcement checks passed | Engine 28 or newer, limits enforced | Version not recorded |
| Shared storage or CPU with VM106 and LibreNMS | Not recorded | None | **Unknown** |
| Disk sync speed | Not recorded | Below about 1 ms when idle | **Unknown** |

The values were reported by the operator in December 2026 ([record](../NOC-140E/EXTERNAL-RUNNER-RELIABILITY.md)). An earlier machine was later removed ([record](../NOC-140F/README.md)), so they may describe a machine that no longer exists. A test on that machine also ran past a 1,800-second limit and the cause was never found. Slow storage is possible, so check it before spending a day on it.

## Check A, on the Proxmox node

Run as root on the node that holds the qualification VM. Put its number after `QUAL=`, and the numbers of VM106, LibreNMS and any other important guest after `PROD=`. The output has no names, addresses or keys.

```bash
bash -s -- QUAL=9143 PROD="106" <<'CHECK'
for a in "$@"; do case $a in QUAL=*) QUAL=${a#*=};; PROD=*) PROD=${a#*=};; esac; done
conf() { qm config "$1" 2>/dev/null || pct config "$1" 2>/dev/null; }
disks() { conf "$1" | grep -E '^(scsi|virtio|sata|ide|efidisk|rootfs|mp)[0-9]*:' | grep -v 'media=cdrom'; }
pools() { disks "$1" | sed -E 's/^[a-z0-9]+: *([^:,]+):.*/\1/' | sort -u; }
cpus() { conf "$1" | awk -F': *' '/^cores:/{c=$2} /^sockets:/{s=$2} END{print (c?c:1)*(s?s:1)}'; }
echo "== Node"; pveversion; lscpu | grep -E '^Model name'; echo "threads $(nproc), load $(cut -d' ' -f1-3 /proc/loadavg)"; free -g | sed -n 1,2p
grep -H some /proc/pressure/cpu /proc/pressure/io 2>/dev/null
total=0; for i in $(qm list | awk '$3=="running"{print $1}') $(pct list 2>/dev/null | awk '$2=="running"{print $1}'); do total=$((total+$(cpus $i))); done
echo "virtual CPUs of all running guests: $total"
echo "== Qualification VM $QUAL"; conf "$QUAL" >/dev/null || echo "NOT FOUND on this node"; qm status "$QUAL" 2>/dev/null
conf "$QUAL" | grep -E '^(cores|sockets|cpu|cpulimit|cpuunits|memory|balloon|machine|scsihw|onboot|agent|lock):'
disks "$QUAL" | sed -E 's/(serial|wwn)=[^,]*/\1=hidden/g'
echo "== Storage"; pvesm status; lsblk -d -o NAME,SIZE,ROTA,TRAN,MODEL
echo "== Shared with production"
for p in $PROD; do conf "$p" >/dev/null || { echo "$p: NOT FOUND on this node"; continue; }
  both=$(comm -12 <(pools "$QUAL") <(pools "$p") | xargs); echo "$p: $(cpus $p) CPU, storage $(pools $p | xargs), shared with $QUAL: ${both:-none}"; done
echo "== Backup schedule"; grep -E '^(vzdump|[[:space:]]+(schedule|all|vmid|exclude|mode|enabled) )' /etc/pve/jobs.cfg 2>/dev/null || echo "none found"
CHECK
```

Two storage names can still sit on the same physical disks. If the node has one disk pool, treat them as shared.

## Check B, inside the qualification VM

Run as the normal user that runs Docker. Every line starts with `OK`, `NO` or `INFO`.

```bash
bash -s <<'CHECK'
say() { printf '%-5s%s\n' "$1" "$2"; }
yes() { if eval "$2" >/dev/null 2>&1; then say OK "$1"; else say NO "$1"; fi; }
D=docker; docker info >/dev/null 2>&1 || D="sudo docker"
. /etc/os-release; yes "system: $ID $VERSION_ID $(uname -m)" '[ "$ID$VERSION_ID$(uname -m)" = ubuntu24.04x86_64 ]'
yes "CPUs: $(nproc), need 4, better 8" '[ $(nproc) -ge 4 ]'
say INFO "processor: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-)"
mem=$(awk '/MemTotal/{printf "%d",$2/1048576}' /proc/meminfo); yes "memory: about $mem GiB, need 8, better 16" '[ $mem -ge 7 ]'
root=$($D info --format '{{.DockerRootDir}}' 2>/dev/null); root=${root:-/var/lib/docker}
for p in /srv "$root"; do t=$p; sudo test -e "$t" || t=/
  fs=$(sudo findmnt -no FSTYPE --target "$t"); op=$(sudo findmnt -no OPTIONS --target "$t"); free=$(sudo df -BG --output=avail "$t" | tail -1 | tr -dc 0-9)
  yes "$p: $fs, $free GiB free, need ext4 and 80" '[ "$fs" = ext4 ] && [ $free -ge 80 ]'
  yes "$p: options $op" '! echo ",$op," | grep -qE ",(ro|nobarrier|barrier=0|barriers=0|noload|norecovery),"'; done
v=$($D version --format '{{.Server.Version}}' 2>/dev/null); yes "Docker ${v:-missing}, need 28 or newer" '[ "${v%%.*}" -ge 28 ]'
say INFO "Compose $($D compose version --short 2>/dev/null || echo missing), need 2.24 or newer, or 5.8.1"
c=$($D info --format 'v{{.CgroupVersion}} {{.CgroupDriver}} {{.Driver}}' 2>/dev/null); yes "cgroup and storage driver: $c" 'echo "$c" | grep -qE "^v2 (systemd|cgroupfs) (overlay2|overlayfs)$"'
yes "Docker usable without sudo" 'docker info'
yes "clock synchronized" '[ "$(timedatectl show -p NTPSynchronized --value)" = yes ]'
yes "no NOC installed here" '! sudo test -e /opt/nwo-noc && ! sudo test -e /var/lib/nwo-noc'
n=$($D ps -q 2>/dev/null | wc -l); yes "running containers: $n, need 0" '[ $n -eq 0 ]'
yes "automatic updates stopped" '! systemctl is-active -q apt-daily.timer apt-daily-upgrade.timer unattended-upgrades'
say INFO "uptime $(uptime -p), load $(cut -d' ' -f1-3 /proc/loadavg), CPU steal $(vmstat 1 3 | tail -1 | awk '{print $17}')%"
say INFO "earlier test files: $(sudo du -sh /srv/noc-qualification 2>/dev/null | cut -f1 || true) in /srv/noc-qualification"
CHECK
```

It uses `sudo` only to read folders that belong to root. Running containers and automatic updates matter during the runs, not before.

## How the answer is decided

The VM can be used if all of these hold:

1. Check B has no `NO` line. Docker without `sudo`, running containers and automatic updates are easy to correct, and they may say `NO` for now.
2. Check A shows storage that VM106 and LibreNMS do **not** share, also not through the same physical disks.
3. The node has enough processor threads for all running guests plus this VM, and its load is well below that number.
4. No backup of this VM falls into the 30 hours of the runs.
5. CPU type is `host`, ballooning is off and the disk cache is `none`. Changing these needs a stop and start of the qualification VM only.
6. The disk check in the [host procedure](../NOC-143/QUALIFICATION-HOST.md#3-check-the-candidate-and-build-the-images) shows a fast enough sync.

If point 2 or 3 fails, the runs could slow production for a day. Then use another node or a separate disk, and create a temporary VM with the [host procedure](../NOC-143/QUALIFICATION-HOST.md). Do not run on shared storage and hope.

**Keep the earlier test files.** The new runs use their own folder, `/srv/noc-144`. Nothing in `/srv/noc-qualification` is changed.
