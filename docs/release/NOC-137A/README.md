# NOC-137A — enterprise design system, shell and dashboard

## Review boundary and provenance

Base: draft PR #139, `46604e1d4ed4fb71009d2baeb4ec3376dd294683`, tree `d93d4237019f5f21baa67170a02b664f78cb24f7`.

The NOC-137 worktree and draft PR #140 (`1f042d988cf223df86f3911c1df4aa937c126df4`) are preserved unchanged. This branch starts at the requested baseline and carries over only the first-stage shell/dashboard foundation, with its original commit attribution. It does not carry over the full module rollout, plugin releases or backend changes. No AGENTS.md was found in the accessible repository/parent instructions; protected historical rehearsal directories were not accessed.

The current assignment requires a new visual checkpoint. **STOP after this shell/design/dashboard. Explicit owner visual approval is required before changing remaining screens**, irrespective of the earlier NOC-137 approval. Existing 42-view screenshots are regression evidence, not a claim of redesign or acceptance of the remaining modules.

## Design and implemented behavior

- Deep slate default, optional light theme, restrained blue accents, semantic green/amber/red with text, system typography, Lucide icons already in the lockfile, small radii and compact bordered surfaces. No copied proprietary assets, external fonts, new dependencies or decorative fake charts.
- Nine categorized collapsible navigation groups: Overview, Network Operations, Wireless and RF, Infrastructure and GIS, Customers, Business Intelligence, FCC Compliance, Communications, Administration. Every existing route and backend permission remains intact. Collapsed icon buttons retain accessible names; closed mobile navigation is inert.
- Breadcrumbs, authorized loaded-resource search, existing notification evidence, profile/settings, server-revoked logout, refresh and persistent local theme/navigation preferences. Search does not claim whole-database or customer/document search beyond authorized loaded data.
- Six actionable status metrics, reachability donut, compact incident queue, interactive documented topology, coordinate-based geographic overview, monitored site table, traffic/capacity panel, event timeline, source readiness and explicitly unavailable AI recommendations. Click-throughs use existing routes.
- Site and device filters derive counts from loaded records using canonical `wisp_site_id`. Global API counters remain global until a scope is selected. Filtered latency is unavailable because the response provides only a global average. Bounds/partial inventory are prominently disclosed.
- Event selector supports last hour/24 hours/7 days, applies only to timestamped loaded events/alerts, and does not pretend to retrieve a complete historical series. Active incidents remain active lifecycle records, not a time-window estimate.
- Fresh checks require enabled monitoring, a known up/down value and a timestamp within 15 minutes; missing, stale, unknown or future device readings remain unverified. Latest recorded poll is separated from latest recorded up check in loaded devices. Backend summary semantics are unchanged; no network polling is introduced.
- Reported degraded inventory is separate from observed reachability. Potential customer impact sums existing incident estimates and warns of overlap. Device freshness never establishes an availability SLA or verified service restoration.
- Topology uses existing site and link IDs. Keyboard-selectable nodes expose details and site filtering; zoom/reset are bounded. Geographic overview uses valid stored coordinates with explicit no-basemap/no-coverage/no-distance claim. At most 40 sites render per canvas, with counts and existing full GIS/topology drill-downs. Green requires a known, completely loaded site inventory with every device monitored and recently up. Partial, unknown or unmonitored inventory stays unverified; a down observation means at least one device down, not a confirmed whole-site outage. No color establishes independently verified service availability.
- Core bandwidth, packet loss and AI recommendations stay unavailable when the overview contracts do not supply them. Documented backhaul capacity is never presented as measured traffic. No invented trend lines or generated diagnoses.
- Full-screen NOC display mode hides navigation/page chrome while retaining an explicit exit control, status content and existing permissions. The browser Fullscreen API is requested by user gesture; a visible message identifies unsupported browser fullscreen while display mode remains available. Escape restores the layout. The exit control remains available after a metric drills down to another existing module; browser acceptance covers this transition.
- Loading/error/retry states do not assert healthy service. Last successful data refresh remains distinct from monitoring timestamps. All existing integrations and human approvals retain baseline behavior.

## Actual browser evidence

The disposable full-stack CI job logs into the actual running application, using synthetic WISP fixtures and the real API/PostgreSQL database. It does not replace responses, inject DOM/CSS or generate mockups.

`nwo-noc-137a-dashboard-review` includes HTML gallery, manifest, original viewport/full-page PNGs, nested ZIP, ZIP SHA-256 file and browser JSON diagnostics. Required 20-capture contract:

| Capture | Viewports |
|---|---|
| Login, dark expanded dashboard, light dashboard | 1920×1080,2560×1440,1024×768,390×844 |
| Collapsed sidebar, full-screen NOC mode | Both desktop sizes |
| Responsive navigation | Tablet/mobile |
| Before login and dashboard | 1920×1080, exact PR139 frontend |

Before screenshots compile the immutable baseline frontend with the identical lockfile, served only on loopback with `/api` proxied to the same disposable backend. This is original application source, not replacement HTML. The signed installation images are not overwritten or relabeled. A dedicated free loopback port18371, live-process check, exact source-identity response and login-screen assertion prevent confusing this service with another gateway. The before server is stopped after capture. The baseline/current backend contracts are identical.

The existing first-stage nine-capture and complete 42-view regression galleries remain separate. Console thumbnails are supplementary and bounded for retrievable logs; originals remain full resolution. Packager fixture PNG headers test contracts only and are never release screenshot evidence. Capture success is not owner visual approval or comprehensive WCAG certification.

## Verification and final delivery ledger

Executed final-commit results, exact SHA/tree, draft PR URL, all thirteen job conclusions, artifact links/checksums and benchmark rounds are recorded in the PR delivery ledger after CI completes. Pending work is not a pass.

Local TypeScript/production builds, three pure evidence-projection tests, seven packaging contract tests and API-mocked Chromium geometry checks are available. Local mocked geometry is diagnostic only; actual application screenshots and full-stack acceptance must come from CI. This workspace has a Docker client but no running daemon/PostgreSQL test service; no local Ubuntu installation success is claimed.

All thirteen existing jobs remain mandatory, including backend, PostgreSQL, migrations, dependency security, WordPress, Ubuntu installation/upgrade/recovery and independent VM reboot/second-host recovery. The strict benchmark remains 1,000 devices/40 POPs, every measured round ≤15 seconds, existing CPU/memory limits, persistent PostgreSQL/outbox storage, fsync/full_page_writes/synchronous_commit and full samples/unique receipts. No retries discard unfavorable results.

The existing verified scanner registry correction is retained: official GHCR distributes the exact same pinned Trivy 0.69.3 OCI digest `bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c`, avoiding a previously recorded Docker Hub first-pull limit without changing scanner bytes, vulnerability/license flags or fail-closed checks. No mutable fallback or finding suppression.

## Known limitations and release decision

Prior final NOC-137 runs #949/#950 disagreed on strict durable performance (9.573s versus15.548s maxima, five failed rounds on#950). Those are historical evidence for another source, not results for this candidate. A111-12 remains open until independently established; this UI assignment does not claim a backend performance correction.

Remaining screens retain baseline appearance and known visual findings, including technical JSON workflows. No model, API, migration, notification transport, native collector, billing or FCC engineering changes. No production or operator-server installation, provider messages, public publication, live equipment/Powercode/FCC access, other repository changes or merges.

**Decision: visual review checkpoint only; production and FCC NO-GO remain.** Vendor-native security review, Redis/dependency licensing, production signing, real VPN/MFA, current scanner definitions, physical off-site recovery, equipment/provider/Powercode contracts, Fabric licensing, engineering evidence and certification remain operator requirements. A passing CI run does not waive any of them.


### Preserved harness failure

Initial run #951 completed all18 after-design captures and interaction profiles but failed at baseline login: port18091 already served the existing public signup gateway, while the asynchronous preview process had exited. A successful HTTP readiness response was insufficient service identity. The failed baseline capture is not accepted login evidence. The harness now uses independently checked free port18371, checks its own process, verifies an exact-source metadata response and asserts the actual baseline login before capturing. No timeout, credential, rate-limit, healthcheck or production approval is relaxed. Subsequent final-source CI remains mandatory.
