# NOC-137 — staged professional UI redesign

## Mandatory owner checkpoint

The uploaded assignment supersedes the earlier minor-correction scope. It explicitly requires: **“First implement the design system, application shell and redesigned main dashboard. Generate actual browser screenshots for owner review before applying the design across every remaining page.”** This candidate implements that first stage. Owner visual approval has not been granted. The remaining 42-view redesign must not be represented as completed or approved.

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
