# Private Customer Health and LibreQoS operator guide

## Offline setup and review

Open **Customers → Customer Health** using an existing administrator or operator login. Technicians retain assignment-scoped support diagnostics and cannot enumerate the global customer-health API. All figures identify their page scope and evidence provenance; a current synthetic fixture is not a live device observation. Use server-side tower/AP filters and “Requiring attention across canonical services,” then search/paginate the loaded rows. Attention is advisory. A blue map marker means a recorded serving-tower association, not healthy customer service.

Open a service for directional throughput/RTT/retransmission/QoO history, original configured limits, stale data and existing network diagnostics. Missing measurements are unavailable, never zero. Multiple shapers/circuits remain separate; do not add overlapping traffic or equate a circuit's configured limit with internet/backhaul capacity. Choose **Prepare reviewed trouble ticket** for an unsent preview and canonical existing-ticket reference. Continue in Customer Communications for actual operator review; no messaging or creation is authorized by a preview.

## Native contract and security

Reviewed source: [LibreQoS v3.0.10](https://github.com/LibreQoE/LibreQoS/tree/265d26c2d29f287da64ef08e318254006f40c7af), `lqos_api`0.2.0, version inventory schema1. Required GET operations:

| Path | Use | Limitations |
|---|---|---|
| `/api/v3/version` | Detect package source version and API version | Unknown/partial/incompatible version fails closed |
| `/api/v3/shaped_devices` | Stable circuit/device inventory | Multiple devices per circuit; no implicit account ownership |
| `/api/v3/all_circuits_combined` | One aggregate per active circuit | Missing/idle circuit is unavailable, not offline |
| `/api/v3/queue_stats_total` | Server drops/marks totals | Not per-customer delay, backlog, drops or ECN; no unsupported rate derivation |

Every request authenticates using the documented **x-bearer** local API key, not an invented Authorization format. No writes, configuration/reload, subscriber deletion, flow inspection, ping/traceroute, speed test or unrestricted URL facility exists. HTTPS with normal CA/hostname verification is mandatory; no redirect following or insecure bypass. A named API key may have broader upstream power than this client uses: restrict the management listener and, where approved, a proxy to the exact GET paths/source IP. Never expose it publicly.

The operator must provide exact installed version/OpenAPI, approved HTTPS origin/certificate trust, a named local key, stable circuit/device identifiers and reviewed canonical service associations. An operator-supplied API contract is needed before extending to a different LibreQoS build. Do not install anything on the shaper.

## Configuration (future separately authorized acceptance)

Defaults are deliberately disabled:

```dotenv
LIBREQOS_ENABLED=false
LIBREQOS_ALLOWED_ORIGINS=
INTEGRATIONS_ADMIN_APPROVED=false
OFFLINE_MODE=true
```

An authorized server operator must independently allowlist exact HTTPS origins in private runtime configuration and approve restricted network access. Then an administrator configures the shaper in Customer Health: name, origin, write-only key, reviewed poll/stale intervals and dataplane entitlement reference/circuit cap. Do not put keys in shell arguments, logs, worksheets or source. Existing `NOTIFICATIONS_VAULT_KEY_FILE` supplies the owned private Fernet vault key; its backup/recovery is required. The API never returns saved credentials.

Keep global/native/server approval disabled until separately authorized. A connection test obeys the same interval, emergency latch, TLS/endpoint restrictions and offline controls as polling; it is not a bypass. On success it returns only private reviewed inventory hashes, nonbinding service candidates and global queue evidence. On failure previous history remains, connection status is error and evidence is not presented as current.

IP/device/circuit suggestions require review of current authorized customer/service/device records. Only exact /32 IPv4 and /128 IPv6 host addresses are proposed; prefixes are not expanded. Shared addresses can match multiple services. An ambiguous, expired or deleted canonical source invalidates current evidence and ticket preparation even if a prior circuit binding was approved. A device-set change invalidates prior evidence until reviewed; a dynamic IP alone cannot switch an approved customer binding. A shaper origin with existing bindings cannot be silently repurposed. Create a separate reviewed identity.

## Polling and retention

Default300-second polling, configurable60–3600s; stale threshold must cover the interval. At most10 independently reviewed shapers and10 circuit bindings/service. Bulk read count stays **four**, not one request/customer. Payload2MB, inventory10000device rows, operator circuit cap1–10000, bounded30-second client cycle, one safe GET retry and bounded Retry-After. These client limits are not vendor licensing/capacity certification.

`python -m app.customer_health.poll` performs a sequential one-shot cycle and is a no-op when disabled/offline/unapproved. The optional `libreqos-readonly` Compose profile and reviewed service/timer examples under `deploy/host/` are not installed or enabled automatically. The managed installer derives its image from the approved immutable backend image, mounts only the stop-latch spool read-only and the required vault key, limits0.25CPU/256MiB/64PIDs, drops capabilities and publishes no ports. Verify actual installed project/root paths before using the example unit. Do not change an installed signed release by hand or bypass production approval to enable it.

When this optional worker is stopped or globally disabled, its cleanup is also stopped; manage independent retention under the approved operator policy. Customer/server evidence retention is30days with indexed, bounded1000-row batches per table and5-second SQL timeout. Core monitoring raw history is untouched. Monitor cleanup/storage capacity; cleanup must continue to keep pace with approved collection. Planning example:2500circuits at300seconds can create720000circuit samples/day (21.6million/30days), **not** a measured disk-capacity claim. Provision storage/retention review before large live acceptance; this milestone's500/1000/2500fixtures are not licence entitlement or production-load certification.

## Licensing and acceptance

Pinned docs separate key-only local API access from dataplane circuit licensing and optional Insight. They describe an unlicensed1000-shaped-circuit floor and unshaped forwarding above that floor; verify the actual grant/installed behaviour with the vendor. Do not infer entitlement from successful API access. GPL/component obligations, existing Redis/dependency/GIS/Fabric licensing and production signing remain operator decisions. This connector does not copy/link upstream implementation or redistribute vendor data.

Before any authorized pilot, review native version/schema and entitlement; start with one shaper and one synthetic/approved service, verify independent throughput/units/age, mappings, idle behaviour, missing metrics, TLS/auth failures, timeout/recovery, multi-shaper attribution and emergency disable. Do not alter queue/shaping policies. Export safe diagnostics only after privacy review. Native Powercode remains blocked pending authoritative contracts; use existing approved local records/fixtures.

## Troubleshooting and rollback

`disabled`: check all approval/offline controls; do not bypass them. `unsupported`: obtain exact documented source/OpenAPI; do not fake a compatible version. `authentication_failed`: rotate/review the named key and permissions without logging it. `endpoint_denied`: check exact independently approved HTTPS origin, redirects and certificate/network policy. `limit_exceeded`: review response size/device count/licensing; never silently truncate. `mapping_review_required`: investigate device ownership before reapproval. `overlap_skipped`: another transaction owns the per-server claim or the interval has not elapsed. Stale/absent rollups do not establish customer outages.

Emergency stop: disable the server, native global flag and optional timer; existing persistent integration interlock also blocks every request. No customer service or shaper configuration requires rollback because the connector only reads. Preserve failed evidence and approval history. Restore the reviewed encrypted database/configuration/documents/key bundle using the existing guarded recovery procedures; never downgrade/delete historical migrations. Physical off-site restoration, actual VPN/MFA, scanner definitions and production authorization remain separate acceptance.

The reviewed circuit cap also bounds the stored binding registry and collection query. An enabled server cannot be configured below its current binding count, and new mappings stop at the cap. A pre-existing excess registry fails collection before any remote request. Review and explicitly correct stale mappings or approve a justified capacity/entitlement change; never bypass the limit or truncate evidence.
