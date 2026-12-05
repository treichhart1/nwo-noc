# NOC-139 — Hardware and integration readiness

Decision: **NO-GO for production and live integrations**. This milestone prepares offline contracts and operator acceptance; it does not certify hardware, providers, licensing or an actual server.

## Provenance and baseline

Branch `feature/noc-139-hardware-readiness` is stacked on draft PR144 (`feature/noc-138a-durable-performance`), commit `27b55a7f9115173378cc52fe6af264c66f8cb62b`, tree `b56002bf25e3ca808eb5571d8b43742cf3457403`. Existing worktrees and historical failures are preserved. No PR is merged. Final NOC-139 source identity is the PR head SHA; its workflows bind evidence to that exact SHA. No migration or dependency lockfile changes are required.

Baseline [979](https://github.com/treichhart1/nwo-noc/actions/runs/47376862325) and [980](https://github.com/treichhart1/nwo-noc/actions/runs/47376880881) each passed all13 jobs. Standard18-round maxima were8.874/8.503s; sustained60-round maxima12.997/12.210s. Each retained60,000 samples and unique receipts. Historical973/974/977/978 failures remain in NOC-138A; they are not erased by later success.

## Changes

The existing Settings/readiness interface now shows a searchable18-family contract inventory, supported metrics, missing fields, firmware/protocol requirements, official references, security requirements and operator actions. No new settings route, monitoring engine, customer store, queue, collector transport or provider activation control is created. The approved GUI components and both themes remain intact.

Authenticated non-administrators receive documentary capability information only. Administrators additionally receive bounded projections of configuration/credential **presence** and unclassified recorded timestamps. Credentials, private endpoint URLs, provider configuration, account identifiers and message bodies are never selected. No timestamp is represented as verified live connectivity or delivery. This endpoint cannot activate, decrypt, connect, mutate state or approve anything. Public gateway isolation is regression-tested.

The audit explicitly records absent BGP collection, unverified hardware sensors, privacy-blocked native LTE commands, absent AF11 native profile, AF5XHD model evidence gaps, Wave MIB/security blockers, Force4600C subscriber role/AFC limitations, and model-dependent RAy3/Aviat secure protocol requirements. No guessed protocol fields or OIDs are added.

## Evidence and acceptance — reconciled

**Final qualification PASS:** workflows983/984 each completed all13 jobs. See [final ledger](FINAL-ACCEPTANCE.md) and [machine-readable results](FINAL-ACCEPTANCE.json). The pending statements below describe the historical pre-execution checkpoint and are superseded by this ledger.

### Historical pre-execution checkpoint

Local focused tests and final workflow results must be reported separately. Final push and PR workflows must each pass all13 existing jobs, including42-view browser coverage, PostgreSQL/migrations, provider regressions, immutable artifact verification, Ubuntu installation/recovery,18 standard rounds and60 real-clock sustained rounds. Until executed, these are **NOT TESTED for the new commit**. CI produces machine-readable performance/readiness/security evidence; the final PR ledger reports exact results without rewriting a tested source commit merely to record its own SHA.

The source blocker matrix retains verified baseline monitoring PASS, with a separate NOT TESTED NOC-139 qualification entry. The successful final soak updates the generated matrix, never a claimed live-device acceptance. All historical failures and per-round results remain retained.

## Operator package

- [Hardware and metrics](HARDWARE-COMPATIBILITY.md)
- [Official source review](OFFICIAL-SOURCES.md)
- [Acceptance procedures and pilot](HARDWARE-ACCEPTANCE.md)
- [Provider and synchronization acceptance](INTEGRATION-ACCEPTANCE.md)
- [Proxmox preparation](PROXMOX-PREPARATION.md)
- [Security and licensing review](SECURITY-REVIEW.md)
- [Consolidated blockers](PRODUCTION-BLOCKERS.json)
- [Operator requirements](OPERATOR-REQUIREMENTS.json)
- [Private acceptance template](DEVICE-ACCEPTANCE.json)

All hardware/provider evidence remains NOT TESTED. Native Powercode remains BLOCKED pending official installed-version contracts. Wave remains BLOCKED pending authoritative model/firmware MIB and approved secure protocol evidence. Vendor-native advisory risk, legal/license decisions, production signing/publication, actual VPN/MFA/scanner updates, physical off-site recovery and actual server security acceptance remain explicit gates.

## Local executed checks

- Backend full suite:1793 passed,1215 skipped (database-only tests intentionally not enabled in this run); subsequent focused readiness suite11 passed, including its disposable PostgreSQL case.
- Collector/readiness PostgreSQL regression selection:163 passed (RouterOS, Wave evidence, radio and microwave); no live transports.
- TypeScript/production build:PASS; npm audit including development dependencies:0 vulnerabilities. Local Node24 toolchain; unchanged CI Node22 is the supported release check.
- Ruff undefined-name checks:PASS. Actual browser, exact-image scans, Ubuntu/recovery and durable ext4 benchmarks await final workflow evidence; local overlay storage is not substituted for ext4 acceptance.

Preliminary commit ff7f390 workflows981/982 were superseded while still running, after inspection found an incomplete microwave readiness field inventory. The correction enumerates the actual existing mapping fields (including adaptive modulation, per-alarm keys and link identity fields); a differential inventory test prevents drift. No collector/scheduler behavior changes. Preliminary results and artifacts remain historical, not final acceptance.
