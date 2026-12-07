# Retained installation regressions

Commit `54e0a83c5ba71c202ad77480aec1aa1ca940e7d1`, push1015/run47922999747 and PR1016/run47923012625 exposed installation regressions. Those failures remain part of the milestone history and are not successful qualification evidence.

## Guided approval migration identity

The independent VM reached secure provisioning and the source installer, then rejected the immutable backend because the guided approval manifest still named `0040_support_conversations`, while this reviewed source and image contain `0041_support_channels`. The correction derives the expected head from the existing, validated source migration inventory. The installer continues independently comparing the approved head with the image; it does not infer approval from whatever an image contains. A guided-install regression captures the prepared approval and summary and checks both against the source chain.

## Isolated restore function privileges

The approved-host job completed installation, upgrade and encrypted backup, then failed the recovered support probe. The independent clone uses `pg_restore --no-privileges`, which recreates default PUBLIC function execution. Its standalone harness reapplied table/sequence privileges but omitted the support-function execution policy. Production recovery already reapplies that policy through the runtime-role bootstrap. The correction extracts the same static least-privilege support ACL builder and invokes it in the independent clone path. No broad function grant or weakened probe was introduced. A PostgreSQL regression demonstrates PUBLIC execution before reapplication, its removal afterwards, required runtime verification execution, and idempotent reapplication.

Local guided tests passed40cases; the focused PostgreSQL ACL case passed. Local checks do not establish final VM reboot or second-host recovery success. Exact final workflow and artifact results are recorded in the PR ledger after execution.

## Exact static-review context

Push1017/PR1018 correctly rejected a stale LOW B603 source fingerprint after the adjacent guided summary changed to the source-derived migration head. The reviewed subprocess remains fixed `verify.sh --controlled-test`, structured argv, checked status, trusted PATH and300-second deadline. Only this exact contextual fingerprint was replaced with an explicit review; no finding, severity, assertion or scan rule was suppressed. Historical fingerprints and failed workflows remain in Git/GitHub.

## Independent second-host completion contract

Push1019 reached source installation/reboot, exact-image scans, source shutdown and signed second-host recovery. The support SQL/decryption probe exited successfully, but its expanded human-readable completion text no longer matched the stable byte marker consumed by pilot_recovery.py. The harness therefore correctly failed its completion assertion before recovered-system reboot. Restore the existing marker and print the new channel/outbox/knowledge detail separately, after every original/new probe assertion. A producer/consumer AST contract regression now detects mismatched completion markers. This correction does not remove checks, infer success from an exit alone, or establish recovered reboot success; final independent VM acceptance must still complete.

## Retained RF and browser fixture failures

Push1017's multiple-service Powercode test assumed SQL row order without ORDER BY. The observed classifications were the same, in a different order. Its fixture query now orders by stable external service ID; the original exact three classifications remain asserted, including both inactive services. No customer-impact implementation was changed.

PR1018's browser callback assertion recorded only `r.ok()==false`, without HTTP status, so its historical cause cannot be established retrospectively. Do not label it a signature failure or runner fault. Source review identified an explicit existing `503 Callback storage busy` response under the shared notification transaction lock. A controlled actual-gateway PostgreSQL test now holds that lock, proves503/non-persistence, releases it, resubmits the identical signed SID/body once, verifies one retained event despite a duplicate, and still rejects an invalid signature403. The browser fixture allows at most five bounded retries **only** for this exact busy response, preserving the original message identity/body/signature; every attempt/status is retained in results.json.429,403, other errors and exhausted retries fail. This does not claim any provider's automatic retry guarantee or alter an outgoing-send policy.

At4434dafbcd66e2d54dd0ee43aa84f18b0cfc5e37, independent VM jobs147025702594(push1021/run47932673148) and147025974418(PR1022/run47932685712) both completed successfully, including source and recovered-system reboot. This verifies the marker correction with actual separate Ubuntu kernels. It does not override the independent strict monitoring failures or establish physical off-site/production acceptance. Later final-head workflow evidence belongs to the PR ledger.
