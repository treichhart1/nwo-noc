# Configuration and first-run reference

No application source edits or second settings database are required. Root CONFIGURATION.md and the37-revision integration manifest are authoritative for existing fields. INTEGRATION-MANIFEST.json inventories configuration **names/types**, never secret defaults/values. Do not copy deploy/acceptance.env.example synthetic CI credentials into an operational installation.

| Configuration | Existing owner/interface | Required treatment |
|---|---|---|
| Source/image approval | scripts/host/lab.py for controlled tests; release_trust/evidence and root installer for production | Exact clean commit/tree, immutable identities, full audit evidence. Production requires independent Ed25519 trust and approved manifest |
| Administrator | Existing interactive installer bootstrap | No default password;16–72UTF-8 bytes via private prompt, one-time initialization and audit event. Recover through documented reset procedure, not public setup endpoints |
| Database/Redis/application secrets | Existing host manager generated private configuration | Dedicated service identities,0600 secrets, private storage/bindings; never return credentials to browser |
| Management network | Actual Ubuntu/Proxmox operator | Static IP/DNS/NTP/VPN/MFA/SSH/firewall; not a NOC configuration wizard and never automatically changed |
| Organization/branding | Existing WordPress plugin settings, email templates and public status configuration | Review each scoped setting. No global company-profile store/wizard exists; do not pretend one is installed |
| Time zone | Existing Notifications policy; applicable RF analytics policy | Review IANA zone and quiet hours/DST behavior. There is no new global time-zone store. Store UTC evidence and distinguish local display |
| Sites/POPs/devices | Existing private inventory/settings | Create realistic synthetic records first, stable IDs, role/tower associations and private topology |
| Monitoring | Existing scheduler/collector policies | Offline/synthetic development only initially. Live enablement requires separate device authorization, TLS/allowlists/read-only credentials. Initial pilot300s; do not infer capacity from benchmark latency alone |
| Notifications | Existing SMS/Slack/email administration and canonical outbox | Keep native delivery disabled. Independent channel/message approvals, consent/suppression, test allowlists, budgets, quiet hours and emergency disable |
| Backups | Existing host manager, age public recipient and systemd backup service/timer | Private identity held independently; approved destination and off-site transport remain operator-owned; verify restores |
| Integration readiness | Existing Settings readiness inventory | Configuration presence and recorded timestamps can be synthetic; never verified live acceptance |
| FCC/GIS datasets | Existing private import/review workflows | Licensed/provenanced data, no real Fabric in public artifacts; internal validation is not certification |

## Ordered synthetic first-run checklist

1. Privately log in as the initialized administrator; verify account/security and record operator custody. Actual VPN/MFA is a separate host requirement.
2. Review scoped branding/support contacts and notification time zone. No global company wizard is claimed.
3. Create synthetic organization/site/POP descriptions through existing inventory interfaces; avoid real private customer data.
4. Create synthetic device/inventory records and stable site associations; do not activate native collectors.
5. Document topology/backhaul/sector/fiber relationships; planned infrastructure remains distinct from operational as-built imports.
6. Add approved IPAM documentation and inspect synthetic observations/conflicts; no automatic address reconciliation/writes.
7. Review scheduler intervals/freshness/timeout policies using existing synthetic fixtures and evidence. Missing data must remain unknown/stale, never healthy.
8. Configure alert/maintenance policies and channel preferences with all native senders/public publication/remediation disabled. Preview drafts only.
9. Add synthetic maintenance/work orders/documents; verify scanner unavailable behavior and technician permissions.
10. Configure and test encrypted backups, scheduled service, integrity, independent restore and reboot; inspect system health/readiness.
11. Complete the hardware/provider worksheet and separate authorizations in HARDWARE-ACCEPTANCE.md before any real connection.

Unsupported native paths and legal/security/operator gates stay visible in FEATURE-INVENTORY.json and PRODUCTION-BLOCKERS.json. Do not fill unavailable telemetry with guessed zeros or fabricate firmware acceptance.
