# Communications acceptance ledger

This ledger preserves failures and separates implementation from qualified production acceptance. Full initial classification remains in REQUIREMENTS.json. No requested feature was removed.

| Gate | Actual evidence | Disposition |
|---|---|---|
| Push1150/source790 |11successful/2failed; strict standard4/18over15seconds,17.630maximum; RF acceptance downstream | FAIL; see PUSH1150.md, not fixed by a favorable separate run |
| PR1151/source790 |13/13successful, independently retrieved | PASS for that source/run only |
| Integrated workspace checkpoint8898 |2380default backend tests passed,1497explicit skips,81.07seconds | PASS for that checkpoint, not PostgreSQL/live acceptance |
| Source45b6826 default backend |2380passed,1504explicit skips,92.70seconds | PASS; PostgreSQL tests are separate, not counted as passed skips |
| Native campaign contracts |6passed32.61seconds using disposable PostgreSQL, actual canonical worker and mocked HTTP | PASS offline: Twilio/Telnyx encrypted body, selected sender and signed receipts; consent withdrawal and ambiguous acceptance quarantine |
| New on-call/number tests |14passed plus one failed early handoff fixture; corrected handoff separately1passed51.22seconds. Cross-channel manual-actor revocation2passed60.21seconds; erased-ticket privacy1passed40.53seconds | PASS for those separate offline executions; preserve failed fixture attempts; final-source CI required |
| Actual expanded browser with exact audience review |17checks/90original PNGs, dark/light desktop/mobile and tablet; actual PostgreSQL/ASGI/compiled UI, including proactive suppression and stored canonical audience review. ZIP SHA256 `c249034d58cee05919c5eb3d5f47aac6f572f25ec944300a49a3b1972167ab24` | PASS offline source-tree execution; exact clean-source CI still required. Earlier selector, stale-bundle and screenshot-heading failures retained; not an installation certificate |
| Exact-source45b6826 CI |Push1152/run51981357369 andPR1153/run51981362584 started normally after code changes; no manual retry | IN PROGRESS; final conclusions belong in PR156 and raw artifacts |
| Expanded PostgreSQL support |158selected tests passed1492.97seconds across the existing/new support suites; later security negatives executed separately as above | PASS for that selected execution; final CI collects the expanded final-source tests |
| Exact campaign audience/native classification |1PostgreSQL regression passed21.98seconds: stored selected services/eligible accounts, encrypted redaction and no false simulated label | PASS offline; native acceptance remains independent |
| Migration/recovery |Original0001–0045 byte-identical; new private0046 acknowledgement table; recovery fixture extended to state/ACL | Final installation, reboot and independent recovery CI required |
| Pushover |Official public API documentation CloudTunnel403; requested narrow access confirmation did not complete | BLOCKED: allow official public documentation access or provide authoritative versioned API/receipt/emergency cancellation documents; no paid credentials required |
| Native Powercode |Installed edition/build/API version not supplied; public documentation access blocked | BLOCKED: provide installed-version authoritative sanitized authentication/scopes/read/pagination/error/status/service/device contracts and fixtures; local canonical inventory import remains a fallback |
| Customer-radio reboot |No reviewed model/firmware write contract; read-only collector boundary preserved | BLOCKED; AI cannot issue reboot/configuration commands; separate permission/identity/rate-limit/audit contract required |
| Qualified six-hour/combined performance |Historical failures retained; current Cloud3CPUs/VFS/no cgroup enforcement/overlay is unsuitable | NO-GO; reuse the existing isolated runner package, preserve all original thresholds/quotas/durability/history/receipts |
| Regulatory/live provider acceptance |No real messages, registration submission, carrier confirmation or legal determination executed | OPERATOR ACTION REQUIRED under separate authorization |
| Production deployment |All existing security, licensing, signing, recovery, native compatibility and performance gates remain | NO-GO; no approved rc.2, merge or deployment |

The full PostgreSQL, actual GUI, image security and installation workflows must complete against the exact final source. A passed unit suite, synthetic carrier fixture or earlier successful archive does not establish final installation or production acceptance. Fresh final results and artifact identities are recorded in the draft PR without rerunning unchanged performance jobs merely for a more favorable result.
