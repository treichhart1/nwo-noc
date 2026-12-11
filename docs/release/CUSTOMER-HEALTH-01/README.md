# Customer Health Center and native LibreQoS readiness

Baseline: draft PR151, `e6cf49709c70c351c0cdcceca478b40b0ce46ce6`. Branch `feature/customer-health-01`. This is offline software acceptance, **not production or live-shaper approval**. Keep the NOC-140A qualified six-hour and retained mature-history performance blockers. Final exact-source workflow observations are reconciled in the draft PR ledger after execution, without a new source revision merely to echo CI.

## Recovery and implementation

The December9 Cloud environment detached during test setup. On December11 the restored machine contained neither the old worktree Git metadata nor `/tmp/noc138-tests/bin/python`; only two new test files survived. The exact failed test command reported that missing interpreter. The files were copied unchanged to `/workspace/customer-health-recovered-tests`; source patches were recovered from the recorded tool transcript into a new worktree at the verified baseline. Existing repository work was not reset, merged or overwritten. No AGENTS.md was found. This execution problem was unrelated to production NO-GO.

Implemented:

- Private Customer Health navigation, server-filtered attention inbox, canonical account/service/plan/tower/AP associations, confirmed-incident correlation, independently attributed shaper metrics, service profiles and directional history.
- Private map of **documented serving-tower coordinates**, not invented customer geocodes; no external map provider requests. Unknown locations stay missing. Map colours distinguish recorded associations from advisory findings and confirmed incident associations.
- Advisory detection: >=90% configured plan utilization; >=100ms RTT while >=50% utilized; retransmissions >=5% of nonzero provider sample packets. These are transparent triage rules, not validated fault prediction, persistent-cause proof or a customer SLA. Stale/changed mappings cannot produce current findings.
- Proactive **ticket preparation only**, reusing an existing canonical ticket when present; no duplicate queue, automatic ticket creation, priority escalation or customer communication.
- Existing verified web/SMS support receives only a sanitized current-evidence/review flag. No circuit names, private IPs, shaper identity, plan limits or raw traffic escape into responses. Confirmed incidents and human requests remain authoritative over performance advice. Fixtures are not represented as native evidence to customers.
- Native LibreQoS read-only four-request bulk connector; exact supported version/schema, encrypted write-only key, exact HTTPS allowlist, certificate verification, bounded errors/retries/timeouts, minimum intervals, multi-server review and emergency interlock. Global and individual approvals plus offline-mode enforcement remain required.
- Additive **0043_customer_health**, four private tables and indexed history/retention. All42 prior migrations remain unchanged. Existing installer/package/recovery head assertions now include43. Core monitoring history and durability are untouched.
- Optional isolated `libreqos-readonly` one-shot worker profile, **0.25 CPU /256MiB /64PIDs**, no ports, dropped capabilities, read-only root/spool, one sequential request stream and transaction-scoped per-server claims. It shares the approved backend image, not a new image or monitoring engine. No automatic timer or integration activation.

## Capability boundaries

Official pinned v3.0.10 /lqos_api0.2.0 contracts support circuit throughput, configured Mbps, directional RTT p50, provider TCP retransmission/packet samples and optional QoO. Native API version matching does **not** certify a real installation. Other builds fail closed pending verified contracts. See [source manifest](LIBREQOS-SOURCES.json) and [operator guide](OPERATOR-GUIDE.md).

Global queue drops/ECN are stored as **server totals**, separately from circuit history. Customer backlog, delay, drops, ECN, parent utilization and queued demand remain unavailable. No undocumented endpoint, legacy licence assumption, raw flow inspection, active speed test, insecure fallback or shaping write is used.

Stable circuit/device fingerprints are explicitly approved against canonical services. IP suggestions are exact host-address candidates only, ephemeral and never auto-bound. Shared IP/NAT, dynamic assignments, multiple devices or shapers can be ambiguous; operator review is mandatory. No account reference is inferred from a vendor circuit name/comment. API access and dataplane licensing are separate, and the reviewed cap is not proof of a valid vendor entitlement.

## Evidence

Checkpoint evidence: initial focused38 passed; expanded support129 passed; later focused48 and49 passed; frontend TypeScript/production builds passed; npm audit including development dependencies zero; new native backend Bandit zero. Counts overlap. Later corrections require the final-source tests; checkpoints are not substituted for final acceptance.

The first full backend checkpoint had2034passed/1281skipped, four failures and one setup error. Three failures referenced unavailable historical Git objects (restored by fetching repository refs); one expected42 instead of43 migrations; one schema comparison ran during source edits. Failures remain in the execution log. The final ledger must distinguish corrected/retested results.

Actual browser review discovered and corrected an SVG selector that enlarged icons, tablet grid intrinsic-width overflow and a locator that incorrectly expected isolated text inside a combined table cell. The corrected checkpoint produced24 real PNGs and7 acceptance groups, then the26-PNG capture includes the map and server-wide attention filter. No screenshot-only CSS, response interception, replacement DOM or AI mockup is used.

Run reproducibly on disposable PostgreSQL:

```sh
cd backend
python -m pytest -q -s tests/test_customer_health.py tests/test_customer_health_postgres.py
cd ../frontend
npm ci
npm audit
npm run build
cd ..
python scripts/customer_health/acceptance.py --isolated-synthetic --output /tmp/nwo-noc-customer-health-preview
```

The PostgreSQL tests/harness require `SUPPORT_INTEGRATION_DB_URL` pointing to an explicitly disposable **loopback controller** with database-creation permission. Standard test settings also require synthetic `SECRET_KEY`, `ADMIN_PASSWORD`, `DATABASE_URL`. The harness creates/removes a random database and private disposable keys; it does not modify the supplied controller database. Browser acceptance needs the repository's installed Playwright Chromium (or `PLAYWRIGHT_CHROMIUM_EXECUTABLE`). Never use production connection strings.

CI retains all13 required jobs and adds focused health tests and actual browser/gallery acceptance inside the existing PostgreSQL job. Artifact `nwo-noc-customer-health-preview` contains searchable HTML, original PNGs, ZIP and checksums. Original18/60 monitoring rounds,1000devices/40POPs,15-second maximum, CPU/memory limits, persistent storage, fsync/full_page_writes/synchronous_commit and receipt assertions remain unchanged. GUI and database success do not establish performance qualification.

See [security](SECURITY.md), [acceptance ledger](ACCEPTANCE.md), [blocker matrix](PRODUCTION-BLOCKERS.json). No merge, deployment, live integrations, customer messages or FCC submissions are authorized.
