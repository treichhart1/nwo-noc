# Installed LibreQoS Node integration

> **Superseded for Pushover (2026-12-27):** the official documentation was obtained and native Pushover is implemented and tested with synthetic responses. See D038 in `COMPLETION.md`. Text below is kept as history.

This extends M034 and the existing Customer Health collector, private tables, vault, customer/service bindings and support/notification workflows. It does not install or upgrade LibreQoS, change shaping, or introduce another monitoring engine.

## Contract and supported boundary

The operator supplied an installed-server OpenAPI export, SHA256 `ed247eb28db3bcabd55803225b02c2196d0a578dd5bdf646057f8464db8255f7`. Its API metadata version is **0.1.0**; the operator-reported installed product is **2.2.202609081854**. Select `node_2_2_202609081854` explicitly. The contract has no version endpoint: the application must not claim automatic product-version detection. The existing `v3_0_10` adapter remains separate and unchanged in its four allowed operations. No upgrade is required to select the installed-node profile.

The export is marked Proprietary. The original remains in the authorized task attachment; it is not redistributed in GitHub or CI. Source contains a derived operation inventory and synthetic fixtures, not production responses, keys or subscriber records.

The installed profile permits exactly 18 root GET routes. No generic request, arbitrary query, dynamic per-customer poll, configuration read/write, flow inspection, ping, traceroute, reload or cache-clear operation is exposed. A named key is **not proven read-only**. The application allowlist and independently restricted HTTPS ingress are both required. See `READ-ONLY-INGRESS.conf.example`.

## Existing VM106 enrollment

Do not rebuild Ubuntu, reinstall Docker or modify Proxmox for this software review. Live enrollment remains separately authorized.

1. Identify an existing approved TLS ingress for the Node API. The application accepts an exact **HTTPS origin** with a valid certificate/hostname, including a reviewed port if needed. It does not accept plaintext HTTP or certificate bypass. If the Node listener is plaintext, an approved TLS terminator on the shaper with a loopback upstream is an option; do not send an API key over an unprotected LAN hop. This guide does not authorize installing it on the live shaper.
2. Review the ingress's closed GET-only path allowlist, source-host restriction and firewall. Permit only the NOC management VM to reach the approved ingress port. Keep the Node port restricted; do not expose it publicly. Fill example placeholders using the actual approved addresses. No network changes are executed by this integration.
3. Prepare `LIBREQOS_ALLOWED_ORIGINS` with the exact reviewed HTTPS origin for the separately reviewed host profile. The managed offline installer deliberately rejects native enablement; this change does not replace that policy or grant an activation command. Keep `LIBREQOS_ENABLED=false`, `INTEGRATIONS_ADMIN_APPROVED=false` and offline mode until controlled activation is approved. Reuse the existing encrypted vault/key custody and optional `libreqos-worker` profile, service and timer; do not hand-edit individual containers or add a second scheduler.
4. Open **Customer Health → LibreQoS administration and mapping review**. Add a disabled server, choose the installed-node profile, enter its named `x-bearer` key in the write-only field, set a reviewed circuit bound and entitlement evidence reference. The default bound is 1,000; larger bounds require independent capacity/entitlement review. Do not place a key in a URL, shell history, source, screenshot or diagnostic bundle.
5. Configure polling (60–3,600 seconds), stale interval (at least the polling interval), and local retention (30–3,650 days). The defaults retain the previous 300-second poll and 30-day history. Plan storage before increasing retention: all active circuit observations are now stored, including unassociated circuits. Aggregations are database queries over retained local samples, not Insight calls or fabricated missing buckets.
6. Only after required release gates pass and a separately reviewed signed host profile permits this collector may the existing read-only worker and saved integration be approved/enabled. Do not edit `runtime.env` to bypass the managed offline validator. **Authorized read test** performs the same bounded bulk poll; it is not a router or shaping write. Ordinary dashboard refreshes read committed database observations and never poll the shaper.
7. Review API capability results, source freshness, configured/active/device/unknown counts and protected transport. The adapter uses 18 fixed bulk operations regardless of subscriber count, with 2MB per-response limits, a 30-second client budget, bounded retries and serial source collection. Repeated failed polls back off up to one hour. Oldest-attempt sources are processed first. Worker and monitoring quotas are unchanged.
8. Review circuit associations against canonical customer/service, equipment and inventory evidence. IP/IPv6 candidates are exact-host suggestions only. Multiple candidates, NAT, names and prefixes never authorize a binding. Approve the current circuit digest explicitly. The installed profile's digest represents the reviewed stable circuit ID, not proof of a device identity. Once bindings or history exist, origin/profile replacement requires a separate server identity. Equal IDs on different shapers remain isolated.

## Measurement and history interpretation

- Circuit `bytes_per_second` becomes Mbps by multiplying by 8/1,000,000. Network/tree rates documented in bits/sec divide by 1,000,000. Plans are already Mbps.
- RTT nanoseconds divide by 1,000,000. Null and zero remain different, including directional missing RTT.
- TCP retransmission percentages derived from same-sample packet counts multiply the ratio by 100 once. Percentages already supplied by the tree/retransmission API remain percent. Neither retransmissions nor CAKE drops are measured end-to-end packet loss.
- Global queue drops/marks are global provider totals with no assumed interval. Node CAKE percentages remain logical-node observations. They are not individual customer drops, queue backlog or delay.
- The schema describes `last_seen_nanos` ambiguously as an age and a boot-relative timestamp. It is preserved as a raw value, not converted into a made-up activity age. Recent receipt time is not proof of endpoint reachability. Idle/absent circuits do not establish a customer outage.
- QoO values and fifteen directional blocks are preserved, including the reported constant 0-down/100-up pattern. Validity is unverified; QoO is excluded from automated findings, health scoring and proactive-message eligibility.
- Parent capacity is correlated only to a unique logical node name within the same source and current bulk poll. It is advisory, requires observed circuit load for a pressure finding, and does not establish a physical tower, AP or backhaul fault. The physical Customer Health map continues to use approved canonical topology.
- Live views show the latest retained observations; daily/weekly/monthly views aggregate in UTC. Nulls are excluded from averages, zeros retained, absent intervals not imputed. Counter averages are not rates. Unknown-IP and circuit-count history are observation averages, not unique-customer counts. Queries have fixed point/page and statement-time limits. Longer history requires retaining it locally; the UI does not invent deleted data.

Unknown IPs are not all customers. Unshaped traffic is not necessarily unmapped traffic. Do not add configured circuits, active rollups, host/device rows and unknown addresses into one subscriber total. Empty shaped inventory never deletes customer mappings/history. Missing optional capabilities remain unavailable. Authentication/entitlement failure invalidates current source evidence, and previously stored evidence ages out; no alternative credential or protocol is silently tried.

## Current precise contract limitations

`all_circuits`, `unknown_ips`, `current_throughput`, `raw_queue_data/{circuit_id}` and several diagnostic endpoints expose only opaque text in this export. Their runtime record layout, units or endpoint-to-component association are not defined. Aggregate unknown counts are supported through `device_counts`; per-address unknown rows, exact unmapped traffic volume and per-customer queue delay/backlog/drops/ECN remain unavailable pending an authoritative response schema or sanitized representative fixture. The unrelated presence of a component schema is not proof that an opaque endpoint uses it.

The export documents `/urgent/status`, not `/urgent_status`. A 404 for the documented route is recorded as unsupported, without trying guessed alternatives. Actual route/mount and capability acceptance remain required on the installed server.

## Entitlement and trial expiration

The supplied description documents local API eligibility up to 1,000 unique valid mapped circuits. It does not prove this server's post-trial entitlement. Configured counts, current trial access and an HTTP200 are not license certification. No Insight subscription or upgrade is required by the local-history implementation. Keep optional Insight integration separate.

After trial expiry, an authorized operator must verify the same named key and approved GET operations under the installed licensing policy. Retain only sanitized status, version identity, timestamp and aggregate counts; do not export keys or customer responses. A 401/403 is a failure requiring review, not permission to bypass entitlement. Larger deployments require the vendor's actual effective entitlement and a reviewed application bound.

## Support, SMS and safe shutdown

Customer Health, tower/AP entry points and private support diagnostics reuse canonical mappings and freshness checks. Public chat/SMS receive only a safe review recommendation, never circuit IDs, addresses, parent topology or traffic details. Proactive SMS uses the existing exact-message queue, consent, approvals, provider release, spending/quiet-hour and suppression checks. Current native findings may prepare review; fixture, stale, missing and QoO-only evidence cannot. Clearing/changing evidence invalidates the approved fingerprint. No message is sent by opening a dashboard or reviewing a mapping.

Emergency disable the integration, revoke host collection authorization and stop the existing optional worker/timer using the supported host manager. Do not delete mappings, keys or history to stop polling. Backups must preserve the vault key separately. Existing encrypted recovery tests include the profile, retention, failure state, bindings and history. Restore with live integrations disabled; inspect uncertain external notification attempts before any authorization. A disposable recovery test is not physical off-site disaster recovery.

All previous NOC-142 Pushover, Powercode, radio-write, security/licensing and qualified combined/six-hour performance blockers remain open. Offline contract acceptance is not live connectivity, post-trial entitlement, hardware compatibility or production authorization.

On an installed host, the [signed host authorization](../../NOC-143/SIGNED-HOST-SCOPE.md) names each node with the `telemetry` operation. A node can be approved in the private screen only while its exact origin and address are in the active signed file.
