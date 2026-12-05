# NWO NOC

Current controlled-test candidate: **noc-140-rc.1**, pinned by the exact commit/tree in its generated package manifest. Start with the [operator installation handbook](docs/release/NOC-140/INSTALLATION-HANDBOOK.md), [feature inventory](docs/release/NOC-140/FEATURE-INVENTORY.md) and [production blocker matrix](docs/release/NOC-140/PRODUCTION-BLOCKERS.json). This is not an authorized production release. Historical quick starts below are not substitutes for the current guided/trusted installation workflow.

A modern Network Operations Center (NOC) platform designed for Wireless Internet Service Providers (WISPs).

## Overview

NWO NOC provides a centralized platform for monitoring, managing, and operating wireless broadband networks.

The project is being developed specifically for WISP operations with support for:

- Tower management
- POP management
- Backhaul monitoring
- Fiber infrastructure
- Customer equipment
- GIS mapping
- MikroTik integration
- UISP integration
- AI-assisted troubleshooting
- Inventory management
- Incident management
- Network topology visualization

---

## Current Features

- Device management
- Site management
- Backhaul management
- Sector management
- Read-only monitoring contracts (native activation disabled pending acceptance)
- Alert dashboard
- Incident tracking
- Maintenance windows
- REST API
- Docker deployment

---

## Integrated development candidate

The stacked development candidate includes customer impact and approved communications,
IPAM, physical inventory, field work, maintenance/documents, preliminary signup,
unified operational topology, advisory RF planning, approved Fiber Designer imports,
financial analytics and Grafana contracts. These features are not yet merged into main.
Live integrations, production activation and automatic remediation are not authorized.

See [NOC-110 integration manifest and release findings](docs/NOC-110-full-integration.md)
for exact ancestry, ownership boundaries, validation and remaining blockers.

---

## Approved Ubuntu host packaging

The stacked NOC113 candidate adds root-level `install.sh`, `upgrade.sh` and `verify.sh`.
Start with [INSTALL.md](INSTALL.md), then [CONFIGURATION.md](CONFIGURATION.md),
[UPGRADE.md](UPGRADE.md), [VERIFY.md](VERIFY.md), [BACKUP_RESTORE.md](BACKUP_RESTORE.md)
and [TROUBLESHOOTING.md](TROUBLESHOOTING.md). An independently approved exact release
and immutable complete application images are required; this draft branch is not
production or pilot authorization. Existing `scripts/release/` acceptance tools are
retained and are not an alternative way to bypass host release approval.

---

## Technology Stack

Backend

- Python
- FastAPI
- SQLAlchemy
- Alembic

Frontend

- React
- TypeScript
- Vite

Infrastructure

- Docker
- PostgreSQL
- Redis

---

## Installation

Use the [isolated Ubuntu installation and recovery guide](docs/NOC-84-installation-and-recovery.md)
with generated nonproduction configuration and an internal-only Compose project.
Do not treat a green feature-branch CI run as production deployment authorization.

---

## Project Status

Current Version

v3.2.1-rc.3

Release integration: isolated synthetic candidate; see the NOC-110 report.

---

## License

Private Internal Project

Copyright © 2026 Tim Reichhart

All Rights Reserved.

For isolated Ubuntu 24.04 installation, automated release/browser acceptance,
backup recovery and rollback, see [NOC-84 installation and recovery](docs/NOC-84-installation-and-recovery.md).

Synthetic WISP operational validation, correlation rules and measured scale results:
[NOC-85 operational readiness](docs/NOC-85-operational-readiness.md).

Read-only UISP/RouterOS contracts, activation guards, secret handling and synthetic
validation: [NOC-86 integration readiness](docs/NOC-86-read-only-integrations.md).

Ubiquiti/Cambium RF collection contracts, SNMPv3 safety, historical diagnostics,
synthetic validation and real-device prerequisites:
[NOC-87 radio telemetry](docs/NOC-87-radio-telemetry.md).

Racom/Aviat carrier-level contracts, microwave history, hysteresis and backhaul
correlation: [NOC-88 microwave monitoring](docs/NOC-88-microwave-monitoring.md).

Historical comparisons, suspected interference, congestion, scores/confidence,
projection/retention and query limits:
[NOC-89 historical RF analytics](docs/NOC-89-historical-rf-analytics.md).

NOC-90 adds [evidence-based RF troubleshooting and human review](docs/NOC-90-rf-troubleshooting.md), with deterministic facts, safe checks, audited notes/lifecycle and disabled-by-default constrained local explanations. No equipment commands or remediation are executed.

NOC-91 adds [unified RF operations and shared technician investigations](docs/NOC-91-rf-operations.md), with explicit coverage/freshness, site/link context, incident assignments and cursor audit history. The dashboard reads stored telemetry and performs no equipment operations.

Consolidated release/pilot status and safe recovery: [NOC-93 release readiness](docs/NOC-93-release-readiness.md). No production or live-device pilot is authorized by this candidate.

Current security/release verification and pilot gates: [NOC-94 final verification](docs/NOC-94-final-release-verification.md).

NOC-95 private customer synchronization, reviewed network mapping and no-delivery impact previews: [Powercode customer foundation and operator guide](docs/NOC-95-powercode-customers.md). Native Powercode compatibility remains unverified and live connectivity is unavailable/disabled.

NOC-96 operational notification approvals, durable mock SMS/Slack queues, maintenance and privacy controls: [Notification architecture and operator guide](docs/NOC-96-operational-notifications.md). External delivery remains unavailable/disabled; simulated receipts do not establish provider delivery.

NOC-103 adds [private customer application management and an isolated public signup form](docs/NOC103_CUSTOMER_SIGNUP.md), with preliminary qualification, consent-aware drafts, manual quote approvals and existing technician work-order integration. Public activation remains disabled pending the documented security and provider gates.

NOC-104 adds [unified wireless/fiber/hybrid topology, strand documentation and evidence-based customer impact](docs/NOC-104-unified-network.md), reusing existing inventory, customer, IPAM, field and document records. All changes are internal documentation; live OLT control and automatic service provisioning are unavailable.

- [NOC-105 terrain, LiDAR and advisory RF planning](docs/NOC-105-lidar-rf-planning.md)

- [NOC-106 approved Fiber Designer integration, ownership and recovery](docs/NOC-106-fiber-designer-integration.md)

- [NOC-107 network profitability, financial evidence and operational ROI](docs/NOC-107-network-roi.md)

NOC-108 adds private Grafana provisioning and recorded monitoring reports without
additional device polling. See [configuration, security and operations](docs/analytics/NOC-108.md)
and [validation evidence](docs/analytics/NOC-108-results.md). Integrations remain disabled by default.

NOC-109 adds independently approved public network-status announcements and customer
communication review using the existing Powercode mappings and notification queue.
See [architecture, WordPress examples and activation limits](docs/customer-status/NOC-109.md).
Public access defaults off; all delivery remains mock-only.

Comprehensive source/database/security findings, corrected defects and remaining
production gates: [NOC-111 audit](docs/NOC-111-comprehensive-audit.md).

NOC114 controlled acceptance:

See [release acceptance](docs/NOC-114-release-acceptance.md) and the
[disabled, future pilot review plan](docs/NOC-114-controlled-pilot.md).
Neither authorizes production deployment or live-device access.

NOC115 [final release acceptance](docs/release/NOC-115/README.md) pins the exact
commit/feature manifest, executed installation evidence, acceptance matrix and
operator runbook. High operational gates remain **NO-GO for live pilot/production**;
isolated installation acceptance uses independently approved test inputs.

NOC-116 release blocker remediation: [report, compatibility, evidence and operator acceptance](docs/release/NOC-116/README.md). This candidate remains NO-GO for operational release/live pilot.

NOC-117 container security reconstruction: [report and acceptance matrix](docs/release/NOC-117/README.md). Operational release remains NO-GO pending verified security and operator acceptance.
