# NOC-140 — Final release candidate and installation preparation

**Production/live integration decision: NO-GO.** Versioned controlled-test candidate: **noc-140-rc.1** with exact source identity embedded in each package. No Proxmox access, production installation, real messaging, equipment connection, FCC submission or PR merge is authorized.

Baseline draftPR145, commit9ff9b9c536d75471f6a74bd5690f5b0951c7259b, tree736e7423d559a38f6338b336a978fd915dc4cff8. [NOC-139 final reconciliation](../NOC-139/FINAL-ACCEPTANCE.md) now records all26 successful job conclusions, all18+60 rounds from both983/984, exact image inventories, Ubuntu/recovery and actual GUI evidence. Superseded981/982 remain historical, excluded from final acceptance.

This milestone packages the existing installer and integrated history, completes a verified prerequisite omission, documents supported and blocked features and adds a separate retained-history diagnostic. It does not redesign the accepted42-view GUI or add production integrations. No database migration or application API contract changes are required.

## Operator package

- [Consolidation audit](CONSOLIDATION.md), [exact stacked heads](STACK-MANIFEST.json), [existing integration auditor output](INTEGRATION-MANIFEST.json)
- [Feature inventory](FEATURE-INVENTORY.md) and [machine-readable sources/statuses](FEATURE-INVENTORY.json)
- [Installation handbook](INSTALLATION-HANDBOOK.md)
- [Configuration and first-run reference](CONFIGURATION.md)
- [Proxmox sizing](PROXMOX-SIZING.md)
- [Hardware acceptance handbook](HARDWARE-ACCEPTANCE.md)
- [Security/licensing decision package](SECURITY-LICENSING.md)
- [Monitoring diagnostic](PERFORMANCE.md)
- [Operator checklist](OPERATOR-CHECKLIST.md) and [production blockers](PRODUCTION-BLOCKERS.json)

## Versioned test package and GUI

The existing13-job workflow produces `nwo-noc-test-installation-package`: commit-named TAR.GZ, CANDIDATE.json and SHA256SUMS. It contains full source history, all existing installer/Compose/templates/migrations/utilities, complete supplied source/container SPDX, audits/scans/provenance and licensing inventory. Images are built and audited by the existing guided tool after separate operator authorization; no production registry release is published. Checksums are integrity, not independent trust or production approval. Package generation rejects dirty source, mismatched provenance, missing/altered SPDX, dependency findings and current HIGH/CRITICAL scan findings; historical failed scan reports remain included and clearly separate.

The unchanged `nwo-noc-gui-preview` artifact contains a searchable HTML gallery, original672 actual PNGs for42views ×2themes ×4viewports ×viewport/full-page, nested ZIP and checksums. All views must have zero unintended document overflow. Operator visual approval remains separate. Final workflow artifact identities/checksums and exact source SHA are reported in the PR delivery ledger after execution, not predeclared PASS in source.

## Performance and recovery scope

Both final push and PR workflows must pass all13 original jobs, including unchanged18 standard and60 real-clock sustained rounds, each at most15seconds, persistent ext4, original resource limits, fsync/full_page_writes/synchronous_commit and all samples/unique receipts. An additional120-round60-minute diagnostic runs on the push workflow beyond the recent100-sample query window; every timing and resource observation is retained, including over15seconds. It is NOT TESTED as an acceptance substitute and never authorizes reduced durability or history truncation.

Actual Ubuntu VM installation, guarded upgrades, encrypted backups, source reboot, source-off independent second-host recovery and recovered reboot remain required. CI VMs do not constitute physical off-site recovery, actual VPN/MFA or operational hardware acceptance.

## Local pre-push evidence

The package builder was smoke-tested using actual983 source/image/host evidence against the clean NOC139 checkout. The resulting Git bundle restored the exact baseline and passed the existing guided source/ancestry check. No host installation was performed by that smoke test. Focused package/diagnostic gate tests:52 passed; full backend suite:1812 passed,1215 skipped (database-only fixtures intentionally disabled locally). Final PostgreSQL/browser/installation and workflow results remain separately required. Ruff passed; Bandit app76 and installer/package23 exact reviewed results,0 unreviewed/0HIGH. The existing13-job workflow remains13 jobs; only the separate push diagnostic and final package publication steps are added.
