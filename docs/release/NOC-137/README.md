# NOC-137 — professional UI redesign

## Historical first-stage owner checkpoint

The uploaded assignment supersedes the earlier minor-correction scope. It explicitly requires: **“First implement the design system, application shell and redesigned main dashboard. Generate actual browser screenshots for owner review before applying the design across every remaining page.”** The first-stage candidate implemented that checkpoint. The owner subsequently approved the direction (“looks good to me”); the owner-approved rollout is documented below. Historical first-stage evidence is retained; full-rollout acceptance depends on the final executed CI results.

Base: NOC-136 draft PR #139, commit `46604e1d4ed4fb71009d2baeb4ec3376dd294683`, tree `d93d4237019f5f21baa67170a02b664f78cb24f7`. Its Actions #925 and #926 passed all 13 jobs. Existing recovered checkout and historical work are preserved in a separate worktree; no migration, backend API or provider implementation is changed.

## Design decisions and implemented first stage

- Restrained slate surfaces and blue accents, explicit light/dark tokens, consistent typography, spacing, buttons, cards, status labels and Lucide icons. No proprietary assets or external font requests.
- Categorized, collapsible navigation, compact desktop mode and mobile drawer; local theme/navigation preferences. Keyboard-visible focus, skip link, modal focus containment and Escape dismissal.
- Global search of **authorized loaded** navigation, device, tower and incident records. It is bounded and does not pretend to search every customer/document or overcome existing API limits.
- Existing alert/event notification tray, authenticated user/profile controls, breadcrumbs, refresh and existing administrator-only UISP sync. Logout retains server-side token revocation.
- Operational dashboard separates recent reachability, imported inventory, correlation and documented capacity. No false healthy status for absent monitoring; missing bandwidth, packet loss, utilization or AI evidence remains unavailable. Incident impact totals explicitly warn about overlaps.
- Existing operational readiness, RF collection health, microwave evidence and integration configuration remain accessible. Compact readiness preserves detailed observations; it is not a new monitoring endpoint or worker.
- Login uses the same design tokens without changing password, token or role semantics.

Only the shell/login/overview and the dashboard's compact readiness presentation are redesigned at this checkpoint. Standalone FCC, GIS, business, integration and public WordPress screens retain their existing implementation pending approval. Existing device-table, microwave, IPAM/inventory overflow, technical-form and navigation findings on those pages remain open. No overflow is hidden to manufacture visual acceptance.

## Executed evidence and delivery ledger

Local TypeScript/production build and screenshot packager tests are run before push. CI must execute all existing 13 release jobs, including PostgreSQL, security, WordPress, installation, reboot/second-host recovery and the unchanged strict durable benchmark. Exact final-commit conclusions, counts, hashes and artifact links are recorded in the draft PR ledger after actual completion; scheduled work is not a pass.

A focused actual-browser test runs against the existing disposable PostgreSQL-backed WISP fixture. It captures both login and dashboard in dark/light themes at 1920×1080 and390×844, plus a1024×768 tablet dashboard: nine captures,18 original viewport/full-page PNGs, HTML gallery, manifest and ZIP. It asserts monitoring values against the real API, no horizontal overflow, focus containment/restoration, local preference persistence and real browser error absence. No substituted DOM, AI mockups or fabricated API responses are used for this review artifact.

The existing 42-view `nwo-noc-gui-preview` remains complete regression evidence, not approval of the untouched views. The separate `nwo-noc-137-design-review` artifact is the owner checkpoint. Successful capture is not owner approval.

## Safety and remaining work

No new dependencies, database migrations, public endpoints, customer data, live provider activation or automatic actions. All NOC-136 regulatory, Fabric licensing, engineering, certification and operational release blockers remain. Production/FCC submission remains NO-GO. No installation on an operator server is authorized by this design review.

After explicit owner approval, apply the accepted system to the remaining modules, replace supported raw JSON editors with validated forms, resolve documented layout findings and repeat full actual-browser and release acceptance. That work is intentionally pending the requested checkpoint, not another milestone proposal.

Actual full-stack visual inspection caught 400/402 checked-up devices rounding to 100%. The percentage now truncates to one decimal (99.5% for that evidence), while exact counts remain visible and in the accessible description. A real-API browser assertion protects the displayed percentage. The original failed WISP readiness assertion was restored without changing its tests. A separate intermittent core WordPress login failure before plugin installation is retained in the PR ledger; a paired independent run passed, which does not establish its root cause or remediation.

## Owner-approved rollout

The owner approved the first-stage direction in this conversation: **“looks good to me.”** That approves continuing the UI rollout in this same PR, not production installation or live integrations. The original review checkpoint and its evidence remain historical; the following rollout supersedes its pending-design statements.

The shared shell now wraps standalone FCC, GIS, finance, analytics, applications, maintenance, customer-communications and technician modules. Existing main landmarks, module permissions, backend APIs, authentication and workflow approvals remain authoritative. Query navigation returns to canonical modules; technicians retain the field-specific sign-out/draft handling. Theme preferences apply across private routes.

The approved tokens extend to cards, form controls, native scrollable tables, status labels, evidence panels and drawers. Device inventory has search/status/site filters and 25/50/100-row pages; site and topology directories have 12-record pages and search. Native table regions retain all columns and existing server pagination. Microwave metric cards stack labels/values instead of the old icon-row grid. No document overflow is hidden to simulate a fix.

Twilio, Telnyx, Slack, SendGrid/SMTP and common financial workflows use structured fields generated from reviewed existing contracts. Stored credentials are never fetched. Secret fields are write-only/password controls, provider changes clear unsaved credentials, and live activation still requires independent existing authorization. Expert JSON editing remains available for complex geometry, engineering/import/allocation contracts and source investigation. No monetary decimal strings are coerced through floating point in the financial editor.

Read-only technical payloads have bounded, lazily expanded evidence summaries with original source JSON retained. They do not infer values, change units or create recommendations. Cellular maps render first, filters/layers are expandable, and recorded RF planning results appear before configuration controls. All eleven FCC views use the shared shell/tokens and a review-sequence indicator that never claims certification or completed engineering. Geometry, modeling, licensing and approval logic is unchanged.

Public status, signup and cancellation retain their isolated gateways, consent and approval workflows. Styles are scoped to each plugin/iframe; no host-theme overrides, live website changes or new public private-API routes. Plugin minor versions 128.1.0/129.1.0/131.1.0 invalidate asset caches; settings/database contracts remain unchanged. ZIPs continue through the existing reproducible builds.

The actual 42-view gallery now runs in dark and light private themes at desktop/mobile resolutions. Public WordPress captures are reused from their independent isolated website jobs and are explicitly public-theme evidence. Each full gallery requires 84 captures/168 originals. New assertions reject horizontal document overflow on every private capture and label/value overlap in microwave cards. Focused rollout tests verify bounded inventory, credential clearing, disabled native activation, shared themes and one main landmark on standalone routes. Existing financial browser tests open the retained advanced editor explicitly; credential tests now assert all new write-only fields are blank/password inputs rather than an obsolete single JSON field. No backend/security assertions are removed.

Final rollout test/CI results, plugin checksums, gallery links, unresolved findings and exact source are recorded from the executed final commit in PR #140. Planned or in-progress checks are not passes. Existing FCC, vendor-native security, licensing, production signing, server/VPN/MFA, malware definitions, off-site recovery and live-device/provider acceptance blockers remain. The intermittent historical WordPress core-login failure is not claimed resolved by styling changes.

Rollout CI #935/#936 caught two stale plugin release assertions (old signup version and old status digest); 1,608 backend tests passed and two failed. The checks now target the new versioned NOC-137 manifests, retaining complete deterministic ZIP/member hashes and secret-file exclusion. Historical NOC-128 manifests are unchanged. These failures remain in Actions history; they are not accepted results.

The actual finance browser regression on rollout #935/#936 exposed an implicit textarea label that included its JSON text, breaking exact accessible-name lookup. A local API-mocked browser reproduction confirmed zero exact matches before correction. Shared structured controls now declare stable accessible names and associate helper descriptions separately. Financial formulas, approvals and the original exact browser assertions are unchanged; full-stack reruns remain mandatory.

Full dark/light private gallery captures passed on #939/#940, but focused post-capture acceptance failed. The combined screenshot-heavy logs exceeded the connector transport capacity; standard CLI log access was denied. Source review verified that standalone maintenance lacked an h1 (its reusable embedded component had only h2), violating the new one-heading assertion. Standalone maintenance now uses h1; embedded tower maintenance retains h2. Supplemental console previews are reduced to 400px desktop/160px mobile to keep diagnostics retrievable; all 1920×1080/390×844 and full-page PNG originals, gallery metadata, checksums and layout assertions remain unchanged. Focused Playwright JSON results are now retained as a separate artifact. This correction must pass complete final-source CI; the earlier failure is not a pass.
