# Security and licensing continuity

Review date2026-12-04. No dependency locks, image pins, migrations, security floors or durability/resource limits change. Preserve NOC-138/138A complete SBOMs, scans and historical findings. Final CI must scan the exact new images.

Baseline979/980 reported0HIGH/CRITICAL; backend variants retained40 lower-severity findings. These inherited counts are not final NOC-139 scan evidence and do not override vendor-native risks.

[util-linux CVE-2026-76642](https://ubuntu.com/security/CVE-2026-76642), updated2026-12-02, still lists Noble vulnerable. Do not cherry-pick arbitrary mount patches or infer a fix from scanner severity. Keep restricted unprivileged runtime/no privileged mounting; host exposure remains reviewable.

[Expat CVE-2025-66382](https://ubuntu.com/security/CVE-2025-66382) remains deferred on Noble. Existing floor2.6.1-2ubuntu0.8 fixes other advisories, not this resource-exhaustion issue. Retain bounded inputs and parser/scanner isolation; no blanket safe disposition. Historical SQLite/ACL/other native dispositions remain in NOC-138 evidence and consolidated blockers; no new supported fix is established here.

Redis7.4.12 and exact binary integrity checks remain unchanged. Redis/dependency licensing and deployment obligations require legal/operator review. GIS/cellular source attribution and redistribution restrictions remain. FCC Fabric stays licensed/private and absent from public CI artifacts. SBOM generation is not legal approval.

New readiness risk controls: authenticated private route, no network I/O, bounded metadata SELECTs, admin-only configuration presence, no ciphertext/configuration/private URL/message-body selection, no state mutations or activation. Non-admins receive documentation only. Tests verify secret exclusion, role boundary, no writes and public gateway404 isolation. Existing approval, consent, session, rate-limit, vault, WordPress and FCC controls remain unchanged.

Production signing/registry approval, actual VPN/MFA/scanner definitions, physical off-site recovery and hardware/provider ownership acceptance remain NO-GO gates.

Additional current checks: [SQLite CVE-2026-119371](https://ubuntu.com/security/CVE-2026-119371) still lists Noble sqlite3 vulnerable (the separate `sqlite` package being absent is not a libsqlite3 waiver). [ACL CVE-2026-54369](https://ubuntu.com/security/CVE-2026-54369) records Noble backport too intrusive, not fixed. [Redis licensing](https://redis.io/legal/licenses/) is reviewed alongside the exact retained7.4.12 license; no upgrade/replacement or legal approval is inferred. These checks preserve the existing vendor/license gates.
