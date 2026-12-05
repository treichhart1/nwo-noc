# Consolidation strategy and source audit

The accepted candidate is already a complete ancestry stack. No merges, cherry-picks or history rewrites are needed. NOC-140 branches from9ff9b9c536d75471f6a74bd5690f5b0951c7259b. STACK-MANIFEST.json records exact heads/base branches for PR113–145 and their ancestry. All accepted heads are ancestors; alternative PR140 is not. PR141/142 enterprise design is authoritative. NOC-137B/REUSE-MANIFEST.json records the previously reviewed selective reuse from PR140; do not merge that alternative branch now.

INTEGRATION-MANIFEST.json reruns the existing NOC-110 auditor: complete NOC-109 baseline, direct milestone ancestry, equivalent PR86 logical replay (unchanged merge tree), ordered37-revision migration chain through0037_fcc_bdc and configuration name/type inventory. No duplicate logical commits or migration branches are introduced. The default branch remains untouched and draft PRs remain unmerged.

Feature verification combines actual source paths/last-touch commits, canonical model ownership from the existing integration manifest, current route/UI sources, test sources and executed NOC-139 suites. It does not infer a feature from a PR title or green CI alone. See FEATURE-INVENTORY.json. No duplicate queue, CRM, billing engine, incident system, settings database or collector is introduced.

## Concrete gaps and corrections

- Root-level install.sh/upgrade.sh/verify.sh and scripts/host/lab.py are the current approved architecture. Older scripts/release/install.sh and milestone quick starts are historical/development paths, not interchangeable production commands. Root README now points to the current handbook.
- A plain exported source tree cannot pass existing Git source/ancestry checks. The new test candidate contains full reachable source history in source.bundle; unpacking restores the exact commit/tree without network access or source edits. Existing installer trust remains authoritative.
- Existing bootstrap-ubuntu.sh omitted age, python3-yaml, OpenSSL and logrotate required by the guided workflow. Its disposable Ubuntu prerequisite set is completed; the existing Ubuntu rehearsal build executes it. Never run this fresh-VM bootstrap on an occupied host or as an upgrade procedure.
- Canonical2026-12-05 now confirms ten reviewed Noble SQLite fixes at the already-installed2.12 package. The backend enforces this compatible floor; full raw findings remain preserved. See VENDOR-REVIEW.json.
- Global company-profile/time-zone first-run wizard is absent. Existing secure administrator setup, channel/plugin branding, notification time-zone settings, site/device forms and host configuration are used in an ordered checklist. No unsupported global setting or second configuration store is invented.
- BGP collection, privacy-safe native LTE, AF11 native profile, Wave secure firmware/MIB contracts and native Powercode API remain missing/blocked as explicitly cataloged. These are not silently presented as operational features.
- Production signing/publication, legal/license decisions, vendor-native risk, real VPN/MFA/scanner updates, actual hardware/provider acceptance and physical off-site recovery are external gates. A test package cannot resolve them.

Source package version is noc-140-rc.1 plus its exact commit identity. Component application versions are preserved. CI package manifests contain actual checkout commit/tree and tested image identities; PR synthetic merge checkouts are labeled by their actual identity. Prefer the final push package for the reviewed branch head. The package has no production authorization or signing keys, and does not ship/publish mutable application images.
