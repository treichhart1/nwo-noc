# NOC-140F comprehensive correction

Baseline: PR155 / `1e1316a1eefca9733d30ef091e7fc9c53b1de454`, tree `c92d978001b49601f177588de4f90381bbc0703b`. Baseline push1079 and PR1080 passed13jobs each. All historical failure measurements remain evidence. Final candidate conclusions must come from its exact-head workflows, not inherited success.

- [Consolidated blocker register](BLOCKERS.md) and machine-readable [register](BLOCKERS.json).
- [Root-cause investigation](ROOT-CAUSE.md).
- [Explicit preparation/execution budgets](PHASE-BUDGETS.md).
- [Single-command controlled installation and recovery boundaries](INSTALLATION.md).

The changes preserve all43 migrations, backend API contracts, one-pass projection parsing, alerts/history, original monitoring resources/durability/15s requirement, enterprise design, integration permissions and production signature requirements. No production database default or rejected B/C/D setting is promoted.

## Scope of local evidence

The locked local environment matched all60 pinned test packages. A clean disposable PostgreSQL database applied all43 migrations, reported0043_customer_health and no pending schema operations. The full PostgreSQL-enabled regression snapshot passed3506tests/124skips/59warnings; warnings are dependency deprecations and the deliberate duplicate-ZIP negative fixture, not hidden test failures. The latest local non-PostgreSQL suite passed2255tests/1410skips/3warnings in40.51s, with the final package-header change covered by a separate15-test package run. The prior2251/1410/3 run in38.93s is retained. The earlier snapshot passed2218/1410/3 and is retained. Later added controller/installation/operator-helper tests are separately recorded and overlap these suites; do not add counts as unique tests.

Frontend production builds and actual compiled-ASGI/PostgreSQL browser acceptance run locally with synthetic data. The first new role assertion incorrectly expected a technician rejection screen instead of the existing safe field-workspace redirect; its failed logs were retained, the assertion was corrected to the actual contract, and the complete browser run then passed8checks/34PNGs. The first-run guide is browser-local review navigation to existing forms, not a global configuration store or service approval. Final CI additionally exercises all existing enterprise views, WordPress, security, Ubuntu installation and independent recovery.

Static compilation and undefined-name checks cover application/host/release modules. The final expanded six-file Bandit review reports29LOW/6MEDIUM/0HIGH, with no suppressions. The six MEDIUM findings are inherited host-manager permissions for nonsecret executable/source paths and container-writable document storage, plus the backend bind inside its isolated container network; private host ingress, document group ownership and secret0700/0600paths remain enforced. LOW findings cover subprocess imports/explicit argv and controlled test-server usage. This source scan is not relabelled as a container vulnerability scan. Exact current-image findings/SBOMs and current final job conclusions belong in PR155's final ledger after execution.

## Unexecuted/blocked acceptance

The latest external packet was not supplied. The reported first three monitoring values cannot be reconstructed from initialization/seed/backfill wall time; those actual values remain unknown until the surviving packet is returned. The previous operator VM was removed and some earlier raw records may be unrecoverable. The new helper inventories surviving baseline journals without modifying them; absent evidence is never a pass.

This Cloud computer exposes3CPUs, VFS and no actual cgroup enforcement. A single connection attempt to the declared private qualification host's SSH port was refused before authentication; the route/service cause is unverified. No production network changes or new VM are requested. The smallest remaining action is to use the existing authorized VM session or return the current private packet. Full combined360-round and six-hour acceptance cannot be fabricated or replaced by the shorter CI diagnostics.

Nonproduction installation/GUI testing is evaluated separately from production qualification: a reviewed controlled-test package may be exercised on an independently authorized isolated host after its installer/security checks pass. Production, approved rc.2, live hardware/providers, real communications and FCC submissions remain NO-GO until all applicable performance, security, licensing, signing, storage and recovery approvals are satisfied. No merge or deployment is performed here.
