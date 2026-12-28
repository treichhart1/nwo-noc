# Qualification host procedure

For the combined and six-hour performance runs. **No virtual machine has been created or changed.** Creating one needs the owner's written approval. Use a separate disposable machine, not VM106.

## Why the available hosts do not qualify

`qualification_preflight.py` was run on the development host on 2026-12-28 ([result](evidence/preflight-development-host.json)): Docker storage uses `nobarrier`, the enforced host profile and clock check failed, and no reviewed image scan was supplied. GitHub runners were rejected earlier for the same `nobarrier` storage, and one GitHub job cannot last six hours plus preparation.

## Machine

| Item | Required | Recommended |
|---|---|---|
| System | Ubuntu 24.04 amd64, disposable, no production data | Same |
| CPU | 4 available, x86-64-v2 or newer | 8 dedicated |
| Memory | 8 GiB | 16 GiB, no ballooning |
| Disk | Persistent ext4, 80 GiB free, journal and write barriers on | 200 GiB SSD or NVMe with power-loss protection |
| Containers | Docker 28 or newer, Compose 2.24 or newer, cgroup v2 with the systemd driver | Same |
| Clock | NTP synchronized | Same |
| Network | Outbound HTTPS, DNS and NTP for preparation; inbound SSH from the VPN only | No route to equipment, billing or customer networks |

The benchmark keeps its original limits whatever the machine size: application 2 CPUs and 768 MiB, PostgreSQL 2 CPUs and 1,024 MiB.

## Time

| Phase | Reserve at least | Content |
|---|---:|---|
| `original` | 4 h | Standard, sustained and mature-history profiles |
| `combined` | 12 h (16 h advised) | 360 rounds: 2 runs × 500, 1,000 and 2,500 customers × 60 rounds |
| `six-hour` | 8 h | 721 rounds in at least 21,600 measured seconds |

About 25 hours in total, plus building and scanning. Run one phase at a time. Image scans must be under 24 hours old when a phase starts, so scan again for each.

## Steps

Install Ubuntu and Docker as described in [the earlier runner guide](../NOC-140C/RUNNER-SETUP.md#ubuntu-preparation--authorized-empty-test-vm-only). Its image download section is out of date: CI no longer publishes those images, so build them as below.

**1. Get the exact accepted source.** `COMMIT` is the commit named in the [completion report](README.md).

```bash
git clone https://github.com/treichhart1/nwo-noc.git /srv/noc-qualification/source
```

```bash
cd /srv/noc-qualification/source && git checkout --detach "$COMMIT" && git status --porcelain && git rev-parse HEAD 'HEAD^{tree}'
```

**2. Build both images and record their exact identities.**

```bash
docker build -t noc143-backend:test backend && docker build -t noc143-postgres:test -f deploy/Dockerfile.postgres .
```

```bash
export BACKEND_IMAGE=$(docker image inspect --format '{{.Id}}' noc143-backend:test) POSTGRES_IMAGE=$(docker image inspect --format '{{.Id}}' noc143-postgres:test)
```

**3. Scan them.** Any high or critical finding stops here.

```bash
python3 scripts/release/image_security.py --require-no-high --output /srv/noc-qualification/security-1 "$BACKEND_IMAGE" "$POSTGRES_IMAGE"
```

**4. Write the input file.** Use your approval reference and the real end of the reservation in UTC.

```bash
umask 077; python3 scripts/release/qualification_runner.py prepare --customers 1000 --backend "$BACKEND_IMAGE" --postgres "$POSTGRES_IMAGE" --security /srv/noc-qualification/security-1 --authorization-reference "REFERENCE" --lease-expires-at "YYYY-MM-DDTHH:MM:SSZ" --inputs /srv/noc-qualification/inputs-1.json
```

**5. Check the host.** Every line must say `PASS`. The probe starts two small containers with no network and removes them.

```bash
install -d -m 0700 /srv/noc-qualification/evidence; python3 scripts/release/qualification_preflight.py --inputs /srv/noc-qualification/inputs-1.json --evidence /srv/noc-qualification/evidence --phase original --probe-runtime --output /srv/noc-qualification/preflight-original.json
```

**6. Run a phase.** Without `--execute` it only prints the plan. Repeat steps 3 to 6 with new file names for `combined`, then `six-hour`.

```bash
python3 scripts/release/qualification_runner.py run --inputs /srv/noc-qualification/inputs-1.json --evidence /srv/noc-qualification/evidence --phase original --execute
```

## Accept or reject

Accept only if the runner reports `PASS`, every round is at most 15 seconds, and samples and unique receipts are complete. One slow round fails the phase. Keep it; do not rerun unchanged software to get a better number. An interrupted six-hour run starts again from zero, and separate runs cannot be added together.

These runs keep the original workload. The new collectors are measured separately; see [performance](PERFORMANCE.md).

## Evidence and cleanup

Each run writes a private `run-<time>` directory under `/srv/noc-qualification/evidence` with the preflight, logs, raw JSON, `execution.json` and `SHA256SUMS`.

```bash
tar -C /srv/noc-qualification -czf noc143-qualification-evidence.tar.gz evidence && sha256sum noc143-qualification-evidence.tar.gz
```

Copy the archive to separate storage and check its hash there. Only then delete this disposable machine. Do not run `docker system prune` on a shared host.
