# Synthetic end-to-end acceptance ledger

Only actual executed results may be marked PASS. The final exact-head CI ledger in the draft PR binds results and artifacts to the immutable commit. Existing Phase1–3 suites remain required, not replaced by this table.

| Scenario | Actual acceptance path | Evidence retained |
|---|---|---|
| A Website troubleshooting | Real public gateway, registered OTP, worker, browser questions and customer-reported resolution | Phase04 browser results and actual PNGs |
| B SMS verification/diagnostics | Native signed fixture callback, encrypted outbox/OTP, shared worker and verified service diagnostic projection | Phase03 and Phase04 browser plus PostgreSQL contracts |
| C Confirmed outage | Existing synthetic incident/customer association; approved response, no automatic ticket; explicit individual-help option | Browser known-outage and outage-ticket scenes; same-service dedup tests |
| D Canonical ticket | Verified customer explicitly confirms escalation; service-scoped locking reuses existing open ticket | Existing ticket concurrency tests and Phase04 browser |
| E Technician resolution | Actual technician login, field redirect, scoped workspace, reviewed lifecycle and immutable history | Phase04 technician browser; real-token denied/allowed API tests |
| F Customer confirmation | Verified capability queues feedback; worker appends encrypted immutable confirmation without billing/service writes | Phase04 browser and PostgreSQL feedback tests |
| G Reopen | Existing reference reopened; another open service ticket blocks duplicate reopening | Phase04 browser and PostgreSQL lifecycle tests |
| H Authorized handoff | Single-use web-to-registered-SMS link, same canonical conversation | Existing Phase03 and Phase04 browser |
| I AI unavailable | Explicit failed mock planner/provider; deterministic approved guidance remains | Existing support conversation/channel PostgreSQL tests; not live model availability |
| J SMS unavailable | Native fixture timeouts/failures, committed intent, uncertainty quarantine and safe restart/reconciliation | Existing support/SMS PostgreSQL tests; no real provider retry guarantee |
| K Unauthorized access | Real technician token denies unassigned records/settings/operator actions; public private-API404 | New real-token tests, existing public-role tests and actual browser |
| L Abuse/replay/duplicates | Invalid signatures fail; persistent SID dedup, OTP single-use/attempt limits and budgets retained | Existing callback/verification suites, new browser negative check |

Initial local evidence: first nine lifecycle/schedule tests passed; expanded18 then22 PostgreSQL tests passed (overlapping counts, do not sum). Existing support suites passed112 at an earlier source checkpoint; final-head re-execution is still required. Broad regression initially produced1972passed/1281skipped and two failures: current HEAD migration inventory was still41 before committing new0042, and the deterministic plugin manifest pointed at historical NOC-137B bytes. The new reviewed plugin has its own manifest; historical evidence was not overwritten.

Actual browser investigations retained failures: missing local Playwright binary (resolved by configured system Chromium), inaccessible exact select label (explicit ARIA labels added), missing technician field-workspace support center, and denied new paths under the existing technician allowlist. Assigned-only GET/PATCH routes were added; configuration/operator actions remain denied and now have real-token regression coverage. No assertions were disabled or replaced with mock DOM.

Final browser package contains actual desktop1920×1080 and mobile390×844 viewport/full-page PNGs, searchable HTML, results.json, ZIP and SHA256SUMS. Extra resolved/reopened states may exceed the fourteen requested scenes. No keys/passwords/raw fixture delivery-code files are uploaded. Final image scans, independent VM recovery and standard/sustained/matched mature evidence remain separate artifacts. Physical off-site/live provider acceptance and qualified six-hour performance are not established by these fixtures.

Additional executed local evidence: Phase04 PostgreSQL workspace suite passed31 tests at the last full focused checkpoint; the successful-fifth-verification alert regression then passed separately. SendGrid/SMTP follow-up source-revision, cross-channel approval and permission-withdrawal coverage passed six cases. The actual Phase04 browser checkpoint passed nine grouped assertions and captured60 PNGs. Subsequent final-head reruns and complete CI results remain authoritative in the PR ledger; counts overlap and must not be summed.

The second broad local run recorded1978 passed/1281 skipped and one stale migration-parent assertion. Its expected0042 parent was corrected to0041 while separately retaining the0041→0040 ancestry assertion; the corrected test passed. No historical migration was rewritten. The new plugin's version129.3.0 and its own deterministic manifest preserve the old NOC-137B package evidence. Local PHP8.3 syntax validation ran in the pinned WordPress6.5 image with no network, read-only filesystem, dropped capabilities and a disposable user; host PHP is absent.

Final first-push1025 and PR1026 both exposed an actual field fault-isolation defect: the existing deferred-document module failure test timed out because a malformed optional support workspace response caused an uncaught render failure before the document request. The unchanged test reproduced locally, then passed after validating workspace/analytics response shapes before storing them. Two additional real-browser cases verify malformed workspace and analytics responses preserve the editable inspection, session draft and authentication, with no uncaught page errors. All three passed locally; no timeout or assertion was weakened. Original workflow evidence remains retained and running benchmark jobs are not cancelled.
