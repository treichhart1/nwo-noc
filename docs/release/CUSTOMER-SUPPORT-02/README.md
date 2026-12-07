# Customer Support 02 — isolated acceptance candidate, NO-GO

Baseline: draft PR148, `2452b22d27ee4dc99357c3e6f73bffb663ecd710`, parent PR147. Existing ticket intake and queue are retained. No production deployment, real customer lookup, provider activation, messages, equipment commands or Powercode connection is authorized.

## Baseline corrections

PR148's backend/release checks expected migration0038, while0039 existed. Its ticket table was missing from ORM metadata, so Alembic correctly proposed removal. The model registry now includes the existing table. The release chain and controlled installer/upgrade fixtures explicitly require new head0040, including0039. No historical migration is rewritten. NOC140A remains NO-GO: its actual six-hour run had721/721 rounds over15s. Passing later feature CI cannot waive that result or authorize rc.2.

## Implemented boundaries

- Capability-scoped, thirty-minute HttpOnly/SameSite sessions; public visitors cannot query customer tables or select customer/service IDs.
- Generic account-claim intake, registered phone/email matching against existing canonical local records, and administrator-attested code delivery. Codes expire after five minutes, allow five attempts, and are one-time. This milestone does not automatically send OTPs through live providers.
- Existing Turnstile/isolated fixture contract, CSRF/origin checks, IP/global/contact budgets, honeypot, bounded sessions/messages, replay-safe request digests, encrypted history and private audit metadata.
- Private bounded diagnostic reads, explicit stale/unavailable status, safe public projections and no device/network I/O. Unsupported observations stay unavailable.
- Versioned approved guidance and optional existing local Ollama planner. A model can reorder approved checks only. Free-form visitor text, identities, management addresses and raw device payloads are never model input; free-form model output is never published.
- Existing canonical trouble tickets, service-level concurrency locks, explicit customer confirmation, duplicate prevention and normal default priority. Assigned technicians see only their assigned conversations; verification issuance and retention redaction require an administrator. High priority requires administrator review.
- An opt-in separate support worker with one DB connection, statement/lock limits, resource-constrained deployment example, private readiness heartbeat and quarantined corrupt requests. It is not part of the monitoring scheduler or notification delivery queue.
- Synthetic encrypted support records are included in the existing Ubuntu backup/restore and independent second-host recovery harness.

See [operator guide](OPERATOR-GUIDE.md), [security and diagnostic inventory](SECURITY.md), and `BLOCKERS.json`. Current local tests and browser evidence are checkpoints; exact final source/CI/artifact results belong in the draft PR's final ledger. Do not infer executed tests from a configured workflow.

## Executed local evidence

On the support02 implementation:47 focused PostgreSQL tests passed (15.11s), including actual worker-process interruption/restart and concurrent claim processing; the full no-optional-database suite passed1,876 tests with1,303 explicitly skipped (34.20s). Private and public frontend typecheck/production builds passed. The actual Chromium flow passed9 checks and captured20 desktop/mobile viewport/full-page PNGs, searchable HTML, ZIP and SHA256SUMS. No browser responses or DOM were substituted. The harness creates and drops only its own database and a restricted public LOGIN role; runtime credentials and keys are removed before artifact upload.

Local complete npm audit (including development dependencies) found0 vulnerabilities; frontend package/lock files are unchanged. Ruff undefined-name checks pass. Bandit retains77 reviewed application findings and25 reviewed installer findings, with0 unreviewed and0 high findings. Initial CI1003/1004 failed the installer static fingerprint gate because an adjacent JSON summary changed migration0038→0040. The fixed verify.sh command and security controls were unchanged; the exact LOW B603 fingerprint was individually re-reviewed, not ignored. All historical failures remain in Actions/Git history. Final CI, image scan, monitoring and independent recovery conclusions must be taken from the exact final PR ledger, not inferred from these local checkpoints.

One local broad PostgreSQL invocation was stopped because the existing RF fixture correctly rejects any database not named`nwo_noc`. That safety assertion was retained. The corrected run uses a separate disposable PostgreSQL container with its own`nwo_noc` database, leaving all pre-existing databases untouched. Its final result is recorded separately in the PR ledger.

Reproduce browser evidence after building the frontend entries:

```bash
# Explicit loopback disposable PostgreSQL controller only; never a production DSN.
SUPPORT_INTEGRATION_DB_URL="$DISPOSABLE_SUPPORT_CONTROLLER" \
  python scripts/support/acceptance.py --isolated-synthetic --output /tmp/nwo-support-preview
```

CI retains `nwo-noc-support-preview`, including `index.html`, `support-gui-preview.zip`, twenty PNGs, `results.json` and `SHA256SUMS`. The existing thirteen-job workflow retains the original standard/sustained performance, security, WordPress, installation and independent recovery gates. The new support browser processes finish and terminate before monitoring benchmarks start.
