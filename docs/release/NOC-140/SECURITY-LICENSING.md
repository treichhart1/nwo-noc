# Operator security, licensing and publication decision package

No legal or production security approval is granted. Preserve NOC138/138A corrections and package floors: supported Python3.12 runtime, Expat floor2.6.1-2ubuntu0.8, Redis7.4.12 exact binary identity, BusyBox1.37.0-r21 and OpenSSL3.5.10-r0. No dependency lock, incompatible major version, vulnerability suppression or assertion weakening is introduced.

Final NOC139983/984 exact installed-image scans each covered14 distinct images with0HIGH/0CRITICAL; backend variants retain40 lower findings (35MEDIUM/5LOW in the native build). Backend and worker sharing an image are not separate vulnerability totals. Full raw reports, immutable identities, source/container SPDX, licensing inventory and hashes are retained in the original artifact records and new final-candidate evidence; final NOC140 images must be scanned again. Scanner-clean HIGH/CRITICAL does not mean every historical advisory is fixed.

Vendor-native SQLite, Expat, ACL and util-linux dispositions remain separately BLOCKED per NOC139/SECURITY-REVIEW.md and underlying NOC138 evidence. A missing fix or vendor decision not to backport is not an exploitability waiver. Restricted unprivileged containers, bounded inputs, private services and no privileged mounting mitigate exposure without claiming elimination. Current vendor recheck results belong in final evidence; do not cherry-pick ABI-changing fixes or silently remove required native libraries.

| Decision | Required operator evidence | Status |
|---|---|---|
| Redis7.4.12 | Exact retained RSALv2/SSPLv1 terms, actual internal use/distribution/service model, notices and source obligations | OPERATOR ACTION REQUIRED |
| Third-party code | Complete SPDX/license inventory, NOASSERTION resolution, exact upstream notices and redistribution obligations | OPERATOR ACTION REQUIRED |
| Project distribution terms | No root LICENSE observed; owner/legal determination rather than an invented license | OPERATOR ACTION REQUIRED |
| GIS/cellular data | Acquisition/attribution/version/coverage, permitted use and redistribution; estimated observations are not confirmed towers | OPERATOR ACTION REQUIRED |
| FCC Fabric | Authorized license/access/storage/retention and restricted exports; never real Fabric in public CI | BLOCKED until operator evidence |
| Production signing | Independently trusted public key, offline protected Ed25519 custody, approved immutable manifest/evidence | BLOCKED; disposable CI keys are not trust |
| Registry publication | Explicit publication approval and immutable registry digests for reviewed artifacts | BLOCKED; local CI config IDs are not published releases |
| VPN/MFA/SSH/firewall | Actual private server access and external exposure verification, operator-managed credentials | NOT TESTED on actual server |
| TLS | Owned private certificate trust, expiry/renewal/recovery; temporary lab cert is not production PKI | OPERATOR ACTION REQUIRED |
| Malware definitions | Installed scanner, authenticated current definitions/update procedure, fail-closed quarantine/retrieval verification | OPERATOR ACTION REQUIRED |
| Off-site recovery | Independently encrypted storage/failure domain, recovery credentials/key custody and physical restore rehearsal | BLOCKED; CI second-host VM is not physical off-site evidence |

The candidate package copies complete supplied source/image SPDX and scans, not only passing counts. Historical baseline findings are retained separately and cannot be mistaken for candidate identity. The builder validates exact source provenance, four-image SPDX coverage/hash binding, clean dependency audits and current raw scan/summary consistency. It creates no production signature or approval. Existing installer Ed25519/manifest/digest rejection tests remain mandatory.

Production authorization requires the operator to resolve/review every material blocker and independently authorize actual installation, hardware and providers. Successful automated tests authorize none of those actions.

##2026-12-05 vendor reconciliation

Canonical now marks all ten reviewed SQLite CVE-2026-119371–119379 and119591 fixed for Noble in3.45.1-1ubuntu2.12, already present in NOC139 runtime evidence. NOC140 enforces that exact minimum in the backend Dockerfile so stale signed mirrors fail closed. This is an OS package backport confirmation, not an ABI/major upgrade or proof about bundled native copies. See VENDOR-REVIEW.json for every official source. Raw Trivy rows remain preserved even if vendor classification and scanner feed lag disagree.

[util-linux](https://ubuntu.com/security/CVE-2026-76642) still lists Noble vulnerable. Current Expat/ACL page retrieval failed; retain the prior blocked dispositions rather than invent a current fix. Other advisory and licensing approvals remain open; no blanket vendor-native PASS is granted.

## Superseded985 native observation retained

PRELIMINARY-NATIVE-DELTA.json retains actual source6ae5be2 scan evidence:58 rows (53MEDIUM/5LOW),0HIGH/0CRITICAL. Six newly reported GCC/libstdc++ CVEs produce18 extra package rows across unchanged14.2.0-4ubuntu2~24.04.1 gcc-14-base/libgcc-s1/libstdc++6. No fixed Noble gcc14 revision or non-reachability proof is established. Runtime GIS libraries can use these components; absence of a compiler binary is not a waiver. All raw rows and official sources remain reviewable. These superseded measurements do not replace final-head scans.
