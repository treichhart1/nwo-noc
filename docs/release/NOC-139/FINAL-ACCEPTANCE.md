# NOC-139 final acceptance reconciliation

Source9ff9b9c536d75471f6a74bd5690f5b0951c7259b, tree736e7423d559a38f6338b336a978fd915dc4cff8. Reconciled2026-12-05 from actual final artifacts. All26 job conclusions are retained in FINAL-ACCEPTANCE.json and final-evidence/RUN-*-jobs.json. No preliminary981/982 result substitutes for acceptance.

|Run|Jobs|Standard18 maximum|Sustained60 maximum|Slow rounds|
|---|---|---|---|---|
|[983](https://github.com/treichhart1/nwo-noc/actions/runs/47447550085)|13/13 PASS|8.378s|12.058s|0|
|[984](https://github.com/treichhart1/nwo-noc/actions/runs/47447557200)|13/13 PASS|8.929s|13.465s|0|

Each sustained run preserved60,000 samples and unique receipts on ext4 with fsync/full_page_writes/synchronous_commit enabled, original2CPU/768MiB backend,2CPU/1024MiB PostgreSQL,8 threads/pool10. Every round is retained in the complete JSON/JSONL records and the compact ledger; no unfavorable measurement is discarded.

Both exact installed-host scans contain14 distinct images, each0HIGH/0CRITICAL; backend variants retain40 lower-severity findings. Both independent Ubuntu VM tests completed clean install, source reboot, signed synthetic recovery transport with source powered off, second-host recovery and recovered-host reboot. Runtime security and VM summaries are retained. Physical off-site recovery and actual VPN/MFA remain BLOCKED.

Both final GUI packages contain336 actual view/theme/viewport captures and672 PNGs,0 layout findings, searchable HTML gallery and inner ZIP/checksums. Earlier one-finding rows in gallery-validator logs are intentional negative test fixtures, not the actual final gallery. See final-evidence/GUI-RESULTS.json and artifact identities/digests. Owner visual approval remains separate.

Actions artifact digests are outer ZIP hashes; gallery result zip_sha256 identifies the nested downloadable gallery ZIP. Do not interchange them. Metadata, immutable image IDs and full per-image counts are retained in final-evidence. Original full reports/SBOMs remain in the linked Actions artifacts.

The PR workflow uses a GitHub synthetic merge checkout with the same source tree; the push workflow is exact source-head qualification. Neither constitutes a merged PR or production approval.

**Decision:** offline software acceptance PASS; production and live integrations NO-GO. Hardware, provider, vendor-native security, licensing, production signing/publication and real host/physical recovery gates remain.
