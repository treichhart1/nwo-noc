# Independent UISP sources

This extends the existing UISP collector, inventory, RF ingestion, integration health and encrypted credential vault. It does not introduce a second polling engine, customer database or queue. Original `uisp` identities and legacy settings remain supported.

An active administrator enrolls up to eight additional sources in **Settings → Independent UISP servers**. Each stable source ID uses `uisp:<id>`; equal vendor IDs on separate servers remain independent. Tokens are write-only and encrypted using the existing private notification-vault key. Keep that key in independently controlled encrypted backup custody. Never put tokens in origins, labels, source mappings or audit references.

Configuration alone cannot enable access. The host must separately authorize `UISP_SERVERS_ENABLED`, administrator approval, certificate verification and the exact HTTPS origins in `UISP_ALLOWED_ORIGINS`. These flags remain false in the packaged offline profile. NOC-142 full production host activation and final qualification are not complete; editing environment policy guards is not a supported workaround.

After host authorization, an administrator reviews the current configuration fingerprint and reference and authorizes each exact source. Configuration or token changes revoke that grant. **Disable and revoke** immediately disables future authorized requests, retains history and encrypted credentials, and requires renewed review. Authorization itself makes no connection. Collection rechecks authorization before every request/retry and before import commit.

The existing four allowlisted inventory GET operations are reused: `/nms/api/v2.1/devices`, `/nms/api/v2.1/sites`, `/nms/api/v2.1/links`, `/nms/api/v2.1/sectors`. No new vendor endpoints or model-specific metrics are claimed. Existing UISP contract sources and limitations remain in `docs/NOC-86-read-only-integrations.md` and `docs/release/NOC-139/OFFICIAL-SOURCES.md`. The installed NMS `/api-docs/` schema must be supplied and reviewed; CRM documentation is not a substitute. Synthetic HTTP fixtures establish local normalization and isolation, not certification of an installed UISP build.

Collection is serialized through the existing integration worker slot and database lock, with per-source intervals of 300–86400 seconds and at most 2500 received devices per source. One failed source does not discard another source's successful import. Partial responses and skipped/conflicting records remain visible; an absent record does not prove an outage. No RF collection is duplicated by dashboard refresh.

Site-name collisions require explicit administrator-reviewed vendor-site-ID → canonical-site-ID association. Existing operator names, addresses and metadata are retained. Shared MAC addresses are quarantined as ambiguous rather than silently merged. Existing canonical associations cannot be reassigned by changing the draft mapping.

Migration `0044_uisp_servers` adds only private source configuration, references existing users and revokes PUBLIC permissions. All prior 43 migration files remain unchanged. Exact-source package manifests and upgrade/recovery checks derive the head from the validated migration chain. A destructive downgrade is refused; use supported encrypted backup restoration.

Offline tests cover independent identities/relations/RF, same-ID collisions, encrypted tokens, role and host authorization, malformed inputs without secret echo, per-source pacing, partial failure, concurrent committed revocation and legacy metadata preservation. Browser tests use the actual built application and PostgreSQL. They do not establish final-archive Ubuntu, live UISP, combined-load or six-hour acceptance.
