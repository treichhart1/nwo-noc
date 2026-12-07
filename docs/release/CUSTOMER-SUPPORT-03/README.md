# NOC-CUSTOMER-SUPPORT-03 — two-way support

Production decision: **NO-GO**. This is an offline-tested implementation with unresolved strict monitoring acceptance (see PERFORMANCE-REGRESSIONS.md), not permission to activate an AI, SMS or email provider. The qualified NOC-140A six-hour performance blocker, hardware acceptance, security/licensing decisions and independently authorized server installation remain outstanding.

## Source and baseline reconciliation

Parent: PR149, `7c0a7875a2a34d9ad333cdecd536ddfdfa46491f`, tree `a6dee1abae80cb258ed0e684e708473d66778c2a`. Push1009/run47869241832 was reconciled **before application changes**: all13 jobs succeeded, as did PR1010/run47869255417. `BASELINE-CI.json` records all job conclusions and the independently verified performance artifact digest. `BASELINE-PERFORMANCE.json` separates the original18/60 acceptance rounds from mature/extended diagnostics. The six-hour blocker was not waived.

Branch: `feature/customer-support-03`, stacked on `feature/customer-support-02`. The exact final source revision, push/PR workflow conclusions and artifact links are recorded in the draft PR acceptance ledger after execution; no future CI results are assumed here.

## Implemented inventory

- Dedicated Twilio/Telnyx support senders, separate from notification numbers, using existing provider administration and encrypted credentials. No number purchase or activation API.
- Automatic, solicited OTP delivery to a fresh canonical registered phone/email through the **existing notification plans/deliveries/attempts**. Codes/body/destination are encrypted; generic plan text is redacted. No fake customers, incidents, templates or consent records.
- Existing signed SMS gateway reused: provider ownership, Twilio classic signatures, Telnyx Ed25519/timestamps, deduplication, STOP, delivery callbacks and monotonic status evidence remain enforced.
- SMS bindings reuse the Phase2 conversation, diagnostics, event history and canonical trouble tickets. One-use verified website-to-registered-phone handoff; no silent history merge by phone alone.
- Natural-language topic/follow-up normalization, deterministic diagnostic authority, approved response variants with optional restricted Ollama/OpenAI selection. Arbitrary generated prose/tools are rejected. This is **not unrestricted generative chat**.
- Confirmed outage explanation, no invented restoration time, customer-confirmed ticket challenge, service-level duplicate-ticket protection, persistent human-request state and reviewed staff SMS replies.
- Durable intent before provider I/O; source/config/contact/consent rechecks; provider-specific attempt history; bounded safe retries; ambiguous submissions/restarts quarantined; no support failover. Manual review can retain quarantine or abandon without resending, never fabricate non-acceptance.
- Existing enterprise UI extended with collapsible structured settings, private readiness/usage, approved knowledge revisions, channel association, delivery evidence, takeover/resume and exact-message preview. Credentials remain write-only.
- Same admission cap as web support; per-contact inbound limits, per-customer outbound limits, shared native-provider budgets/frequency gates, independent AI reservations, fixed worker/provider/AI bounds.
- Existing retention redaction extended to encrypted channel bindings, SMS source bodies and support/email envelopes, retaining audit/receipt/suppression evidence.
- Existing encrypted recovery proof extended to channel bindings, outbox quarantine, support policy and knowledge. No physical off-site recovery claim.

Migration: `0041_support_channels`, forward from0040. Historical migrations are untouched. New private tables extend canonical outbox records; normal email still requires its template and verified preference, enforced by a database CHECK. The explicit support-verification alternative requires an FK to the support envelope. The public role receives only two additional capability-scoped functions, not table access. Downgrade refuses destructive evidence removal; use the reviewed matching-release restore procedure.

## Evidence and reproducible checks

All data and provider transports are synthetic. Run from repository root with the existing hash-locked Python test environment and Node22:

```bash
# The URL must control a disposable PostgreSQL instance. Tests create/drop their own databases.
export SUPPORT_INTEGRATION_DB_URL='postgresql+psycopg://TEST_USER:TEST_PASSWORD@127.0.0.1:5432/DISPOSABLE_CONTROLLER'
cd backend
python -m pytest -q tests/test_support_conversations.py tests/test_support_channels.py tests/test_customer_support.py
cd ../frontend
npm ci
npm run build
npm run build:signup
npm audit --audit-level=low
npx playwright install --with-deps chromium
cd ..
python scripts/support/acceptance.py --isolated-synthetic --output /tmp/nwo-support-preview
python scripts/support/acceptance.py --isolated-synthetic --phase03 --output /tmp/nwo-support03-preview
```

The placeholder database credential is a disposable fixture value, never a production credential. Normal application secrets/configuration are required by the test environment as in the existing CI workflow; do not put real keys or customer data in tests. The browser harness creates a new random database, a restricted gateway role, compiled application servers and the actual support worker. It does not replace DOM or API responses. Phase03 uses explicit HTTP transport fixtures and a private0600 capture file to enter the automatically delivered synthetic code; that file and all runtime keys/logs are removed before artifact upload.

The Phase2 gallery remains available separately. Phase03 captures all11 requested scenes at1920×1080 and390×844, viewport and full-page PNGs, searchable `index.html`, `support03-gui-preview.zip`, `results.json`, `SHA256SUMS`. CI artifact: `nwo-noc-support03-preview`. No code/credential is intentionally captured. Existing42-view dark/light GUI regression remains in the unchanged release jobs.

The host package still runs the original1000-device/40-POP,2ms,8-thread,pool10 benchmark:18 standard rounds and60 real-clock sustained rounds, maximum15s, backend2CPU/768MiB, PostgreSQL2CPU/1024MiB, persistent ext4 database/outbox volumes, fsync/full_page_writes/synchronous_commit enabled, all samples and unique receipts. `--support-load` adds a separate0.25CPU/256MiB support worker to those acceptance executions without changing monitoring code, workload or thresholds. Its separate synthetic database shares the **same PostgreSQL instance and durable volume**, with one solicited interaction every10s. Raw monitoring rounds and support counts/resources/failures are retained together. This demonstrates bounded synthetic contention, not live AI/provider throughput or six-hour qualification.

## Operator references

- [Support numbers, provider contracts and registration](SMS-PROVIDERS.md)
- [Automatic identity verification and channel binding](VERIFICATION.md)
- [Restricted AI configuration and limitations](AI-PROVIDERS.md)
- [Security, abuse protection and failure semantics](SECURITY.md)
- [Production blocker matrix](PRODUCTION-BLOCKERS.json)

Required final CI remains all13 existing jobs in both push and PR workflows, including native security scans, migrations, WordPress, original monitoring acceptance, Ubuntu installation and independent reboot/second-host recovery. Local results and intermediate failures do not substitute for final-commit CI. Final job/scan/benchmark counts are published only after the retained artifacts are inspected.
