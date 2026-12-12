# Operator actions and decision boundaries

| Boundary | Current decision | Evidence required |
|---|---|---|
|Software acceptance|PENDING final140C CI and combined qualification|Both13-job workflows, two independent180-round combined executions, same-host A–F profiles, differential correctness|
|Controlled installation readiness|BLOCKED qualification|Approved isolated executor, actual six measured hours, every round<=15s, exact image/source/storage/resource proofs|
|Live integration acceptance|NOT AUTHORIZED|Individual equipment/provider authorization, firmware/protocol evidence, read-only pilot and credential ownership|
|Production authorization|NO-GO|All software/environment gates, unresolved vendor security review, licenses, independent signing, registry approval, actual VPN/MFA/TLS, current malware definitions and physical off-site recovery|

1. Review final source and raw failure-preserving performance evidence; no moving source tags.
2. Supply a disposableUbuntu24.04 executor perRUNNER-SETUP.md, approved private access, at least4CPUs/cgroupv2/persistentext4 and uninterrupted lease.
3. Review exact scanned image identities,SBOM,provenance and current native advisory evidence. Missing official evidence remains unresolved, not implicitly safe.
4. Authorize only isolated synthetic benchmark execution. No Proxmox production access, paid provider, native API credential or real customer data is necessary.
5. Execute and archive all raw measurements; any slow/missing/duplicate sample or missing runtime proof fails qualification.
6. Keep current rc.1 evidence unchanged. No approvedrc.2 while either combined or six-hour acceptance remains failed/blocked.
7. Independently approve licenses (Redis,dependencies,GIS/open cellular,FCCFabric), production signing/public-key trust, registry publication, real VPN/MFA/TLS, current malware definitions and physical off-site backup/recovery.
8. Separately authorize hardware/UISP/Powercode/LibreQoS/SMS/Slack/email/WordPress acceptance. NativePowercode remains blocked pending authoritative API documentation; Wave firmware/MIB/protocol gaps remain explicit. No assumed compatibility from synthetic fixtures.
9. Review preserved enterpriseGUI visually before actual installation. Do not merge, deploy, send messages or submit FCC filings through this milestone.

The existing43-row blocker matrix is inherited with source attribution; historical failures and all licensing/operator requirements remain intact. This milestone can resolve software defects and prepare an executor, not approve legal/security/operational decisions for the owner.
