# Historical native Powercode pre-upload checkpoint

**Superseded after receipt of the actual export.** See CONTRACT.json and OPERATOR-GUIDE.md for the current reviewed contract. The missing-file statements below preserve the earlier investigation and are no longer current blockers.

Baseline: `e0176a85dbdbf9250f633b24792953e9c1515ca8`, tree `ca1a91a2c8d5394b3a12cd9ad53614f376304cad`, migration head0047. Original0001–0047 are unchanged. This is an **unpublished working-tree checkpoint**, not a completed native integration, release candidate, live acceptance or final-source CI claim.

## Exact missing dependency

The current request references `powercode-api.json`, but it is not attached in this turn or present in the recovered workspace/attachments. The available original export is `libreqos-api.json`. A complete Powercode contract cannot be reconstructed from selected field lists. Its SHA256, API info/license, undocumented nested structures, ordering and server-local timestamp semantics therefore remain unverified. `CONTRACT-PENDING.json` distinguishes reported facts from reviewed schemas; no SHA or endpoint definition is invented.

Required action: provide the actual installed `powercode-api.json` export, or its authorized workspace/connected file location. No live billing access, API key, customer record, Proxmox change or VM rebuild is needed. Do not publish real responses to GitHub. Review the original license before redistribution; derived inventories and synthetic fixtures are sufficient for source/CI.

## Existing architecture reviewed

- `backend/app/customers/models.py`: canonical accounts/services/sync state and runs, private routes and reviewed topology mappings.
- `providers.py`, `sync.py`, `local_inventory.py`: bounded synthetic/export and approved CSV fallback. Existing complete full-export reconciliation treats omitted rows as tombstones. **Never feed an Active-only native response into that destructive full-snapshot path.** Preserve the accepted export contract/tests; the native path needs additive, source-scoped upserts and explicit changes only.
- `powercode_models.py`, `powercode_service.py`, `powercode_routes.py`: one existing connection, encrypted write-only credential in the existing vault, reviewed packages, append-only service history, approved synthetic provisioning and private administration. Native provisioning remains unavailable.
- `app/customer_support/models.py`, `engine.py`, `channels.py`: canonical encrypted ticket/conversation lifecycle and registered-contact verification. Do not create another ticket lifecycle or send destination replacements.
- `app/customer_health`, `app/integrations/imports.py`: existing canonical/UISP/LibreQoS observations, reviewed service/device/tower/AP relationships, current/stale/unknown states and safe support projection. IP/name similarity is not binding authority.
- `app/notifications/secrets.py`: owned/private-key credential encryption. `app/signup/crypto.py`: existing envelope encryption for applicant/support private content. Reuse these, not a separate vault.
- `frontend/src/PowercodeIntegration.tsx`: existing admin-only connection/provisioning foundation. It still truthfully reports native connectivity unavailable. No placeholder successful native GUI or live connection is introduced.

## Confirmed privacy prerequisite

Completion itemD028 already identifies canonical `CustomerAccount.name/phone/email` and `CustomerService.address` as ordinary SQL columns. Source review confirms that inherited gap. API masking, scoped access and encrypted backups do not prove field-level or whole-volume encryption. Native real-data ingestion must not be authorized until the chosen canonical encryption migration, consent/contact matching/search behavior, existing-data preservation, key custody and independent restoration are implemented and tested.

Approved ticket descriptions/contacts must use scoped encryption. Imported text is untrusted data, never executable instructions or unreviewed AI prompt context. Minimize before persistence, event publication or logging; do not store raw exports. The current minimization helper returns transient approved fields only and is **not** a persistence API or complete schema validator. Nested contact/address/relationship structures are excluded until their authoritative contract is available. No SMS consent is inferred.

## Executable independent work

`powercode_read.py` extends the shared GET-only transport with exactly six owner-observed operations. The installed V2 header deliberately encodes the API key alone, not `API_KEY:`. Credentials remain transient/write-only. Explicit approved private IP connection preserves original DNS Host/SNI/certificate verification through locked httpcore1.0.9's SNI extension. Strict TLS context, canonical paths, duplicate/unknown query rejection, exact status/customer/page parameters,16logical request default/50maximum,30second shared budget, bounded retry/body limits and pre/post-response revocation checks apply. Default policy is disabled; this helper adds no production activation route or worker. Authorization of native synchronization remains blocked.

Actual TLS socketpair tests replace only the network connection with an isolated socketpair; TLS itself, certificate checking, original Host/SNI and HTTP request processing execute. They do not establish real network/firewall/provider compatibility.

`powercode_projection.py` adds recursive operational field allowlists, exact duplicate-ID variant preservation, account/directory ID-set differences, advisory equipment/site graph review and raw-versus-normalized speed separation. Null/missing/empty values remain distinct. Conflicting variants are not resolved by choosing the first row. IP/MAC matches do not merge or bind equipment; cycles/missing parents/duplicate addresses/unreferenced sites are review evidence, not outages. Customer equipment relationship arrays with unverified layouts are omitted. TechnologyType0/70 are not decoded.

Speed comparison is disabled by default. Only explicit reviewed `kbps` and `MaxIn=download` configuration enables numerical normalization; raw values, advertised/configured/burst values and null advertised rates remain separate. These helpers do not establish an actual authorization record or subscribed-speed diagnosis.

Synthetic fixtures reproduce429accounts/442directory rows/429unique IDs/13excess rows,633equipment IDs/IPs/MACs,432parent links,44referenced/65total sites,459assignments/13package IDs/nine internet definitions and686tickets. They are generator/test characteristics from dated operator observations, **not runtime expected production totals**.

## Acceptance boundaries and remaining work

| Requirement | Current result / exact dependency |
|---|---|
| V2 auth / closed reads / pinned TLS / cancellation | Executable isolated transport tests; no live key or server used |
| Recursive exclusion / duplicate and graph review / speed normalization | Pure synthetic tests; no raw response persisted |
| Complete native parsing, stable ticket ordering/incremental cursor | Needs actual OpenAPI; `updatedSince` is rejected until verified |
| Native persistence and existing canonical contact encryption | Not implemented/accepted in this checkpoint; preserve records and original migrations |
| Native scheduler, endpoint watermarks, overlap/failure/recovery | Existing framework audited; new profile not wired before schema/privacy acceptance |
| Native Powercode GUI and unified health findings | Existing GUI/health preserved; dependent on accepted private persistence and reviewed source associations |
| New migration / installation / upgrade / rollback / recovery | No migration introduced yet; must test exact consolidated increment once required |
| Original CI | Accepted baseline push1172/PR1173:26/26; no new-source final CI is claimed |
| Original monitoring / LibreQoS / communications | Quotas/durability/analysis windows/consent/outbox unchanged; no new benchmark campaign |
| LibreNMS replacement |22-row source/test capability audit complete; live acceptance NOT TESTED; retirement NO-GO |

The original LibreQoS supplied export SHA256 remains `ed247eb28db3bcabd55803225b02c2196d0a578dd5bdf646057f8464db8255f7`. It defines **/urgent/status**. The owner's **/urgent_status**404 is preserved as a different, undocumented path; no replacement probe or live urgent-monitoring verification is claimed. Installed/legacy profiles remain separate; post-trial entitlement and live connectivity remain unverified.

Historical failures remain intact. Initial local test collection lacked the three required synthetic settings and failed closed; the corrected configured run passed. A new Cisco dotted-MAC projection regex failed its regression and was corrected without weakening the duplicate assertion. Logs are preserved privately under `/workspace/noc142-powercode-evidence`. Final test counts belong to their actual working-tree checkpoint, not the unchanged accepted GitHub HEAD.

**NO-GO for native production ingestion, LibreNMS retirement or production release.** All prior combined/six-hour, historical timing failures, vendor evidence, signing/licensing, backup custody, live integration and owner authorization gates remain. No real account/device/API was accessed, no messages or writes sent, and no deployment/merge performed.


## Executed working-tree checks

Full local backend: **2485 passed,1520 skipped,3warnings,125.50s**. Focused new Powercode/shared transport/native LibreQoS group: **135 passed,36.51s** (overlaps full suite; not summed). Reviewed static scan: **79reviewed,0unreviewed,0high-severity**; undefined-name audit PASS. All47migration files were independently compared byte-for-byte with accepted e0176a8 and remain unchanged. Actual TLS positive/untrusted/hostname-mismatch cases use real TLS over isolated socketpairs. No new PostgreSQL native-persistence, native browser, image, installation/recovery or final GitHub workflow acceptance is claimed. Baseline26/26results belong to e0176a8, not these unpublished files.
