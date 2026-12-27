# Native Powercode development acceptance

This is a consolidated **offline development increment**, based on accepted source e0176a85dbdbf9250f633b24792953e9c1515ca8. It does not establish live Powercode compatibility, production authorization or qualification of a new installation image. Final push/PR job conclusions and artifact identities must be recorded against the new commit in PR156; inherited 26/26 results do not qualify changed source.

## Executed local checkpoints

| Check | Actual result | Evidence name |
|---|---|---|
| Full backend checkpoint | 2,506 passed, 1,532 skipped, 3 warnings; 164.70s | backend-full-04.log |
| Dedicated native transport/privacy/PostgreSQL/host integration | 185 passed, 9 skipped, 2 warnings; 138.20s | native-regression-08.log |
| Follow-up native privacy, scheduling and conflict checks | 33 passed, 2 warnings; 58.09s | native-regression-09-corrected.log |
| TypeScript and production frontend | Passed | frontend-build-07.log |
| Static undefined-name checks | Passed | static-full-03.log |
| Backend static security inventory | 79 reviewed, zero unreviewed, zero HIGH | bandit-native-02.json |
| Actual compiled browser and disposable PostgreSQL | 9 checks passed; 52 viewport/full-page PNGs; dark/light, desktop/QHD/tablet/mobile; zero document overflow, uncaught browser exceptions or external requests | gui-native-04/acceptance.json |
| Existing schema history | All 47 baseline migration blobs byte-identical | Direct comparison with accepted baseline |

These are working-tree checkpoints, not a claim that every subsequent source change was included. Required CI now includes the native contract/PostgreSQL tests and actual compiled Powercode browser workflow in the existing PostgreSQL acceptance job. No existing required job, security gate, monitoring workload or assertion was made optional.

The local screenshot ZIP SHA256 is `75949003df07d0617325cdb51a2063f39bbbfbc616055ebc7631510fc490403e`. Its source manifest correctly records the accepted HEAD with unpublished working-tree changes. The final CI gallery must carry the final source identity separately; it must not silently replace this checkpoint.

The later gui-native-05 checkpoint passed10 actual browser checks and produced56 PNGs, including structured configuration persistence and withdrawal of reviewed units followed by an unknown/stale source-health result. ZIP SHA256: `6cbb615d89fdaaa2291b95fc29fb7e4b08337a4717a3556d42075c9750951b76`. It is also a working-tree checkpoint; final-source CI remains separate.

## Retained failures and corrections

* An initial fixture assertion expected four internet services from a two-customer fixture. The assertion was corrected to the actual fixture structure; no service was invented.
* PostgreSQL rejected a 37-character review state in a 30-character field. New migration0048 and its model use 64 characters; original migrations were not rewritten.
* Restrictive callback-role acceptance exposed a missing EXECUTE grant for the encrypted-contact opt-out capability. Migration, optional-role provisioning and restoration ACL handling now grant only the same one-way suppression capability. Public/customer SELECT and consent-restoration permissions remain denied.
* The first native browser check exposed inaccessible select labels; explicit accessible labels were added.
* Another browser checkpoint exceeded its five-second visibility wait while backend regressions ran concurrently. Application logs retained HTTP200 responses. The same visibility assertions subsequently passed in an isolated run; their timeout was not relaxed.
* A follow-up pytest command was invoked from the repository root instead of backend and failed import collection. The failed log remains; the correctly scoped invocation passed. This was an invocation failure, not an application pass.
* A disposable PostgreSQL initialization attempt overlapped the image's normal temporary-server shutdown. That failure and container logs remain; migrations were run after readiness.

Later review also corrected the optional worker's missing SMS identity-key mount, source-bound evidence validation in the recovery sentinel, cross-account assignment-ID conflict detection, unknown account-status quarantine and invalidation of changed equipment/site reviews. Dedicated regression cases cover these boundaries. Final CI/recovery must exercise the final versions.

The final malformed-response review reproduced seven failures for null record entries, including nested service rows. Such entries now fail with the sanitized invalid_response classification before synchronization, while null scalar fields and absent optional relationship objects remain supported. The corrected transport/projection/scheduling set passed94 tests (null-record-before-corrected.log and null-record-after.log retain the comparison). A nullable LibreQoS metrics object now remains unavailable instead of raising during comparison; its dedicated PostgreSQL check passed. These small corrections supersede source92cf2b7 and require their own final-source workflows; successful jobs on that earlier source are retained, not represented as final acceptance.

A multi-service regression then reproduced an invalid account-directory-to-service-address assumption. The correction leaves new service locations unknown and preserves independently reviewed addresses rather than copying one account address across premises. Association approval also verifies the current ciphertext/source binding before updating review links. The combined address-preservation/evidence-integrity PostgreSQL checks passed2 tests in27.35s; before/after logs remain retained. Final acceptance must use the commit containing these corrections, not the superseded92cf2b7/e7de1fc workflows.

The interpretation/revocation PostgreSQL set passed16 tests in81.74s, including the actual emergency-disable handler during an in-flight response. Follow-up source-identity checks passed4 tests in28.15s. Configuration interpretation changes invalidate customer/assignment proof; timezone changes reset the local ticket cursor; conflicting assignments remain unknown. Review cannot bypass an unresolved source conflict, bind non-internet items as internet services or silently move an existing customer association. Raw account Status IDs are preserved without inventing meanings. These corrections supersede the earlier de1931c source as well; all earlier workflow evidence is retained.

## What the fixtures establish

The synthetic inventory reproduces 429 account IDs, 442 directory rows/429 unique IDs, 633 equipment IDs, 432 parent references, 44 equipment-referenced sites among 65 sites, 459 assignments/13 package definitions/nine internet definitions and 686 external tickets. These are structural test inputs based on dated operator observations, not permanent runtime expectations or production records. The fixture's allocation of internet versus other billing assignments is synthetic.

Actual TLS handshake fixtures verify trusted hostname/SNI behavior and reject an untrusted/wrong hostname. Mock HTTP fixtures verify key-only Basic authentication, the six-operation allowlist, response envelopes, application errors, 401/403, retries, request limits, revocation and two-pass ticket consistency. They do not establish actual server response sizes, entitlement, API access or live collection.

## Decisions and remaining gates

| Boundary | Decision |
|---|---|
| Offline development and synthetic review | Local checks above passed within their stated scope; final-source CI still required |
| Controlled installation/upgrade of this increment | Requires exact-image installation, migration and independent encrypted restoration acceptance |
| Live read-only Powercode | NOT TESTED; supported host scope/egress, explicit authorization, TLS/size/latency acceptance and remaining installed response semantics required |
| Full platform production | NO-GO; existing performance, security, signing, licensing, custody and owner-authorization gates remain |

No combined-workload or qualified six-hour test was executed here. The current Cloud resource/storage environment does not satisfy that qualification. No new release candidate, production package, live message, equipment command or billing mutation is authorized by this report.
