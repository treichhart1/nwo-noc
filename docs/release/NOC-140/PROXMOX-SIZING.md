# Proxmox planning — measured profiles versus estimates

No actual Proxmox hardware has been accepted. Use an empty Ubuntu Server24.04 LTS amd64 VM with a supported CPU ABI (x86-64-v2 or better) and private management. Consult the installed Proxmox version's administration/storage documentation. Operator owns networking, storage, host capacity, VPN/MFA and power-loss protection.

| Workload | Planning CPU | Planning RAM | Persistent storage | Scope |
|---|---|---|---|---|
| Small isolated lab |4 modern dedicated vCPUs |8GiB |100GiB SSD | Minimum lab recommendation; build/cache/scanner headroom needs measurement |
| Limited read-only pilot |4–8 dedicated vCPUs |8–16GiB |150–250GiB SSD/NVMe plus independent backups | Few separately approved devices, conservative300s collection, no messaging/remediation |
| Approximately40 POPs/1000 devices |8 dedicated modern vCPUs |16–32GiB |250GiB minimum planning,500GiB preferred with retained telemetry/documents | Estimate, not production certification; actual collection/retention/SQL/storage tests required |
| Expansion / large LiDAR or long history |Capacity reviewed from actual measurements |Add dedicated DB/cache/scanner/worker headroom as measured |Enterprise NVMe, separately sized licensed GIS/document and backup storage | No unmeasured device-count guarantee or automatic horizontal scaling claim |

Actual accepted CI monitoring profile is **backend2CPU/768MiB; PostgreSQL2CPU/1024MiB;8 threads/pool10**,1000 devices/40POPs/2ms synthetic transport, durable ext4, fsync/full_page_writes/synchronous_commit on. This isolates polling components and does not size the entire web/worker/Grafana/scanner/build stack. Actual independent Ubuntu VM tests used4vCPU/8GiB/120GiB, not a certified Proxmox installation. Preserve CPU compatibility/native library checks; generic kvm64 without required instructions is insufficient.

NOC13960,000-sample synthetic histories occupied95,739,904/95,813,632 bytes across measured monitoring relations, including attempts/receipts/indexes. These final relation sizes include fixture/base overhead and are **not** a validated daily growth rate. For planning, samples/day = devices ×86400 / polling_interval_seconds (1000 devices at300s gives288,000). Measure bytes/sample, retention, indexes/bloat/WAL/checkpoints, backup amplification and actual device payloads on the lab server before committing capacity. Do not delete samples/receipts or weaken durability to meet storage goals.

Include PostgreSQL, monitoring history, Grafana projections, LiDAR/terrain/coverage files, restricted Fabric, uploaded scanned documents, worker temp files, retained releases, Docker build/audit caches, malware definitions and encrypted backup retention. Keep independent backup storage outside the VM/datastore failure domain. A Proxmox snapshot is not a verified application-consistent off-site backup.

Prefer reserved CPU/RAM, no unmeasured overcommit or ballooning/swap pressure, reliable persistent SSD/NVMe with actual flush/power-loss guarantees. Use supported VirtIO/SCSI and a cache mode honoring guest fsync; never unsafe caching, RAM-backed data/outbox storage or disabled barriers. Shared storage is acceptable only with measured contention/latency evidence. Do not apply guessed PostgreSQL tuning or increase benchmark resource limits.

Use approved private bridge/VLAN/static addresses, routed tower management only after separate approval, explicit endpoint allowlists and DNS/NTP. No public NOC/DB/Redis interfaces. Firewall/Docker rule validation, private TLS lifecycle, SSH keys, actual VPN/MFA and restricted outbound updates/management paths are operator responsibilities. Test expanded hardware and real transport latency before scaling collection frequency or device count.
