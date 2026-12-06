# Installation preparation only — do not install during NOC140A

The existing NOC140 handbook remains the rc.1 historical guide. All installer, private access, authorization, signature, secret, backup, malware-definition and recovery requirements remain. No actual server or Proxmox access is needed for this milestone. A future controlled installation requires separate authorization after acceptance; production remains NO-GO.

## Candidate package identity

rc.1 atb01514ff4a119005a1967dc710d8dc83e3c9a96c and its checksums are retained. New automated artifacts are explicitly `noc-140a-unqualified`. They are review material, not an installation recommendation. Do not select a branch tip, infer approval from a checksum, or treat a CI artifact as a production-signed release.

Only after both exact-head first-attempt workflows pass all13 jobs and actual six-hour evidence is complete may the review controller collect qualification and assemble rc.2. `collect_qualification.py` performs authenticated read-only GitHub metadata requests and rejects failed/missing/rerun/mismatched-source jobs. It requires the completed mature and long reports; package assembly additionally checks the source tree. No production signing keys or delivery authorization are created.

```sh
# On the review/build controller, not an actual NWO installation server:
python3 scripts/release/collect_qualification.py --commit EXACT_REVIEWED_HEAD --push-run VERIFIED_PUSH_RUN_ID --pr-run VERIFIED_PR_RUN_ID --long-report /PRIVATE_EVIDENCE/six-hour.json --mature-report /PRIVATE_EVIDENCE/mature.json --output /PRIVATE_EVIDENCE/qualification.json
python3 scripts/release/package_candidate.py --source . --evidence /PRIVATE_EVIDENCE/COMPLETE_AUDITS_SBOMS_SCANS_PROVENANCE --qualification /PRIVATE_EVIDENCE/qualification.json --output /PRIVATE_EVIDENCE/rc2
```

Those source/run IDs and private paths must come from the actual final ledger; none is guessed in this pre-execution guide. Failed or incomplete checks refuse rc.2. A qualified test package still grants **no production approval**, does not publish registry images and does not replace independent Ed25519 trust/signatures.

## Preserve the existing guided workflow

For a separately authorized future lab, use the checked package's `CANDIDATE.json` and `START-HERE.md`. The extracted directory is `nwo-noc-` followed by the manifest's actual version; do not reuse the old rc.1 directory name for rc.2 or an unqualified artifact. Verify all outer/inner checksums, restore the full source bundle and confirm exact commit/tree before read-only preflight/plan. Existing fresh-install detection, source approval, separate prepare/install prompts and private TLS/SSH management remain mandatory.

0038 adds nullable derived facts and a receipt index after the unchanged37-revision chain. Before a supported upgrade, retain verified encrypted backups of database, configuration, documents, FCC snapshots and keys. Apply migrations through the existing guarded procedure; do not rewrite or remove old migrations. Review free disk/WAL and backfill preparation time using actual mature-data measurements. Older source/runtime fingerprints deliberately fall back to raw parsing until reviewed backfill; follow BACKFILL.md. Keep backend/workers on the same approved image.

Backfill does not alter raw history or authorize monitoring changes. It should be completed/reviewed before claiming optimized polling capacity on an old installation. There is no automatic rollback of irreversible migrations and no silent restore over newer data. Preserve failed state and test recovery into an isolated second host before any actual recovery action.

Existing company/site/device, topology/IPAM, monitoring, alerts, maintenance, backup and integration-readiness forms remain. No duplicate first-run database or new GUI is introduced. Use synthetic records until hardware/provider acceptance is separately authorized. Vendor-native risk, licensing, production signing/publication, actual VPN/MFA/TLS/scanner freshness, owner visual review and physical off-site recovery remain independent requirements.

Qualification image binding is mandatory: every backend/PostgreSQL identity in
mature and six-hour reports must have its own hash-verified raw scan/SPDX entry
and exact-source provenance in the supplied evidence directory. Similar source
code, a mutable tag, a clean summary alone or a different clean image does not
satisfy this check. If local image construction or scanning is blocked, retain
NO-GO and supply the missing actual-image evidence; do not substitute CI scans
for an unrelated cached image.
