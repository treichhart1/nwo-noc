# NOC-136 — FCC BDC preparation and compliance center

## Candidate and decision

Stacked on NOC-135 PR #138, commit `1a85ac6ba14cc1ed7c04d0be2f3358efdeb9bf08`, Git tree `493e12aa7fb41c9d25c558b284b59de13ffa7472`. Baseline Actions #909 and #910 each completed all 13 jobs successfully. This branch preserves the actual GUI acceptance work and its pending operator approval; it does not return to NOC-134.

**NO-GO for regulatory submission or production installation.** This is private filing preparation. Internal schema validation does not establish FCC acceptance, certify coverage, establish a Fabric license, or authorize portal submission. No FCC account access, real Fabric acquisition, live customer imports or filings occurred.

## Implemented inventory

* Administrator-only `/api/fcc-bdc/v1` and FCC BDC sidebar section, with eleven screens covering company/contact/qualified-personnel revisions, preparation, licensed Fabric import/matching/maps, availability maps, subscriber reconciliation, validation, comparison, challenges and exports.
* Versioned regulatory facts and source references; exact distinct location-list, polygon and subscription headers. Filing-specific operator review covers current rules, Fabric period, subscription definition, and official deadline adjustments.
* Explicitly mapped, bounded CSV and flat CSV ZIP Fabric preview/import, duplicate validation, county filtering, original-file SHA-256 and exact-preview approval, multi-part completion, version differences and expiry quarantine. Encrypted address payloads and HMAC matching indexes; private geographic indexes. No Location ID generation.
* Candidate matching preserves units and ambiguity. Approval binds the preview, canonical customer service and explicit identity review. No automatic customer matching.
* Reviewed fixed availability references canonical towers/sectors, completed planning jobs, operational unified fiber edges and legacy links and approved malware-scanned engineering documents. No coverage-circle generation. Resale/mobile/unknown business arrangements and planned fiber are excluded; standard installation, capacity and route/drop checks are explicit.
* Complete administrator-reviewed service snapshot CSV, 2020 Census tract registry, canonical service checks, inactive-service exclusions and grouped **connections**, rather than accounts or serviceable locations. Native Powercode remains blocked on authoritative API documentation.
* Immutable encrypted filing snapshots and append-only events; PostgreSQL triggers protect frozen filings, underlying claims, Fabric records/metadata, profiles and regulatory history. Revisions preserve previous records.
* Regional single-part Polygon validation including holes, topology checks, and GeoJSON, GeoPackage and Shapefile exports. No guessed CRS transformation or automatic geometry repair.
* Engineering methodology/evidence plus five official wireless supporting CSV tables with distinct engineering radio-standard codes, documented duplex/type/precision/range rules and directional EIRP checks for modeled wireless polygons. Missing approved evidence blocks official readiness. Missing measurements are not synthesized by the filing service.
* Confirmed-notification challenge tracking, private document/work-order references, revisioned encrypted notes, verified-rule deadline calculation, filing calendar and separately approved Slack reminder drafts through the existing notification architecture. Manual FCC receipt/validation history does not pretend to be an FCC API response.
* Exact-snapshot, private ZIP exports separate upload files from internal review, with source manifest, validation, engineering support, checksums and certification checklist. Synthetic exports are marked `review-only-NOT-FOR-FCC` and cannot contain `official-upload` files.

Migration: `0037_fcc_bdc`, parent `0036_mikrotik_cellular`; 13 private tables. No historical migration, customer authority, polling engine, public route, provider transport or production signature gate is replaced. The existing guided installer/upgrade expectations advance to the complete migration head. Automatic destructive downgrade is intentionally refused.

## Evidence and acceptance

The branch adds focused format/security tests and actual disposable PostgreSQL tests, synthetic encrypted-snapshot recovery probes in the existing installation and independent second-host recovery harnesses, and eleven new actual browser captures at both desktop and mobile sizes. The original 31 GUI views remain required; the complete package requires 42 views × 2 viewports × 2 PNG variants = **168 PNGs**, plus HTML gallery and ZIP, under `nwo-noc-gui-preview`.

Local execution: 92 focused BDC tests passed; frontend TypeScript and production build passed; backend Bandit retained 83 reviewed results, zero unreviewed/high; installer Bandit retained 21 reviewed LOW results with no new/unreviewed/high. The migration-summary-adjacent LOW subprocess fingerprint was re-reviewed explicitly; no scanner rule was suppressed. Full local backend suite passed 1,610 tests with 1,170 infrastructure-dependent skips; four GUI packager tests passed. Earlier migration inventory and synthetic-email fixture failures remain in workflow history and were corrected without weakening validation. Final test and Actions results must be recorded from actual final-commit jobs in the PR acceptance ledger; this document does not turn scheduled tests into passes.

All existing CI gates and the durable 1,000-device / 40-POP / maximum 15-second benchmark remain unchanged. New FCC queries are separate bounded administrator operations; no monitoring worker, fsync, transaction durability or benchmark workload is modified.

## Explicit remaining requirements

See [OPERATOR-GUIDE.md](OPERATOR-GUIDE.md), [LIMITATIONS.md](LIMITATIONS.md), [REGULATORY-SPECIFICATIONS.json](REGULATORY-SPECIFICATIONS.json) and [REMAINING-BLOCKERS.json](REMAINING-BLOCKERS.json). Operator visual approval remains pending. Required external acceptance includes actual filing-window rules/erratum, licensed Fabric release/dictionary/retention/export permissions, complete service snapshot and tract registry, engineering review and qualifications, portal validation and certification. Existing vendor-native security, licensing, signing, server/VPN/MFA, malware definitions, equipment acceptance and independent off-site recovery blockers are preserved.

Regulatory profile r2 corrects the initial engineering-code assumption against the official FCC wireless supporting-data tables: radio-standard codes differ from availability codes; duplex uses F/D; calibration date/process are explicitly nullable. The original assertions were corrected to match the authoritative contract, with additional negative cases and no security-gate suppression. Exact approved engineering document revisions/hashes are now pinned; later evidence drift blocks official export. September 2026 erratum text was reviewed directly from the official GovInfo PDF and added to the versioned sources.

Availability forms require explicit technology, speed, latency and service-category selections. Blank numeric fields are rejected rather than converted into FCC zero-speed tiers. Filing controls are bound to the selected filing ID; a real-API response-ordering browser regression covers delayed selection responses.

Geographic-only multi-candidate matches remain explicitly ambiguous. Approval fingerprints bind candidate evidence, and exact-address/geographic confidence cannot overstate the actual match flags. Manual identity review remains mandatory. Unit tests use opaque non-FCC row labels rather than fabricated assigned Location IDs.
