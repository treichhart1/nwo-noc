# FCC BDC operator guide

## Security and prerequisites

Use the private VPN/TLS NOC as an administrator. Open **FCC BDC**. No public WordPress route can access this API. Company filing contacts, addresses, snapshots and challenge notes use the existing envelope-encryption key configured by `SIGNUP_PII_KEY_FILE`; protect and back up that key through the existing encrypted recovery procedures. The application never asks for FCC portal passwords or MFA credentials.

1. Determine the actual June 30 or December 31 snapshot and filing revision. Read every applicable current official source in `REGULATORY-SPECIFICATIONS.json`, including subsequent notices and errata. The standard September 1 / March 1 calendar is not a guessed holiday adjustment. Enter the official adjustment notice if one applies.
2. Save company legal name, brand, ten-digit FRN, six-digit Provider ID, filing contact, corporate officer and engineer qualification basis. A professional-engineer license is not the sole permitted qualification pathway; verify the official requirements. Saving a profile is not certification.
3. Acquire the applicable Fabric directly through an authorized FCC/CostQuest license. The operator must supply the release identifier, data dictionary, allowed geographic region, access/retention date and export authorization. **Never commit real records, licenses containing secrets, or customer CSVs to GitHub or upload them as CI artifacts.**
4. In Fabric import, map actual source columns explicitly to `location_id,address,unit,latitude,longitude,county,bsl_flag`. These are internal normalization keys, not a claim that every CostQuest release has these exact source headers. Use county GEOIDs, decimal WGS84 coordinates and the supplied ten-digit Location IDs. Do not generate IDs. Use UTF-8 CSV or a flat ZIP containing only CSV files; partition large authorized regions into reviewed parts. The current profile permits 5,000 locations per part, 2 MB API request/8 MB ZIP expansion, ten files, expansion ratio at most 100. Preview and approve the exact file/policy hash; finalize only after every authorized part is imported. Completed/used releases cannot be overwritten.
5. Create a filing with one location-list or polygon format across all technologies. Associate the matching as-of Fabric release. Record explicit period-specific source review and the applicable subscription definition. FCC 26-33's July 2026 transition and September erratum require actual applicability review; do not substitute the obsolete Form 477 definition for a current filing.
6. Match canonical customer services using normalized address **and unit**, with geography as a candidate aid. Review missing and ambiguous matches manually. The UI does not confirm identity merely from proximity. Never treat one account as every service at that account.

## Availability and engineering

Register claims only after engineering and operational review. An advisory RF prediction, open-cell observation, third-party cellular coverage map or tower radius does not establish availability. Fixed LTE/5G requires reviewed facilities-based fixed-service eligibility; mobile/resold/unknown arrangements are rejected.

Use existing tower/sector identifiers for wireless and existing operational physical unified fiber Edge identifiers (or existing legacy NetworkLink identifiers) for fiber. Attach approved clean-scanned document revisions through Maintenance & Documents. Exact revision numbers and SHA-256 values are pinned at claim/support approval; changed or quarantined evidence blocks official readiness and requires a reviewed filing revision. Record actual observation date, operational cutoff, available capacity and qualifying standard installation within ten business days without network-extension requirements. Planned construction is excluded. The bounded FTTP profile checks a maximum 196,000-foot OLT–ONT route and 500-foot drop; unsupported exceptions require separate review outside this profile. Copper/HFC checks are conservative for qualifying tiers and do not implement distance exceptions.

For polygons, supply independently reviewed EPSG:4326 GeoJSON Polygon coordinates, including holes where necessary. Do not generate circles or repair invalid geometry to conceal coverage gaps. Multipart inputs must be deliberately reviewed and exploded externally; unsupported CRS must be transformed in reviewed GIS software. Same-technology overlap is rejected except separate residential/business representations. Limit 100 polygons per package, 128 vertices/eight rings per polygon, regional span at most ten degrees. Larger or complex filing geometry requires a reviewed extension before use.

Modeled wireless polygons require a completed planning-job association **plus independent engineering review**, methodology/explanation and all five official supporting CSV tables: `models`, `sites`, `carriers`, `budgets`, `clutter`. Engineering radio standards (for example 105 for 802.11ac or 401 for LTE Release 8) are a different code domain from availability technologies 70/71/72. Duplex codes are F (FDD) and D (TDD). The FCC permits null calibration date/process fields, while its calibration affirmation remains mandatory; do not invent missing measurements. Exact versioned headers are visible under official references and in the specification JSON. Preserve actual model/tool/version/developer, terrain/clutter sources, resolutions, calibration, receiver, sites, antennas and directional link budgets. The NOC does not fabricate missing parameters. A completed planning job is not an FCC-certified propagation model.

## Subscriptions

Import a reviewed Census 2020 tract registry from an authoritative source first, one `tract` column with leading zeros preserved. A syntactically valid eleven-digit code alone does not prove Census existence. Registering source metadata is an operator attestation, not an automatic Census download.

Prepare an internal connection-level CSV with these exact headers:

```text
connection_reference,service_id,tract,technology_code,advertised_download_speed,advertised_upload_speed,consumer,status,mass_market,as_of
```

Use stable distinct source connection references. `service_id` may be empty for reviewed CSV imports; if present it must match the existing canonical service's external identifier. `consumer` and `mass_market` are `0`/`1`; status is `active`, `suspended` or `disconnected`; as-of must exactly match the filing. Preserve all source statuses for reconciliation. Confirm the actual applicable treatment of nonactive connections and current mass-market definition. Do not infer counts from serviceable locations. Preview and approve a complete snapshot, including an attested empty snapshot when appropriate. No native Powercode connection or write occurs.

Export groups by tract, technology and advertised speeds using official six-column subscription headers, total connections and consumer connections. Precision is checked without silent rounding. Reportable source speed rounding/classification must be reviewed before import.

## Validation, comparison, export and manual submission

Run pre-filing validation and resolve each error. Warnings and internal schema success do not establish current regulatory compliance. Existing vendor/TowerCoverage exports may be checked only when already in official location-list CSV, subscription CSV or RFC 7946 GeoJSON format; no undocumented vendor schema is guessed. For service-provider inputs, the required provider-ID header may contain null values under the FCC rule; generated NOC packages still use the reviewed company Provider ID. Identical B/R offers and conflicting X records are rejected; distinct B/R maximum-speed offers are kept separate. This input validator checks schema, **not** licensed Fabric membership or full FCC portal acceptance.

Review changes against previous frozen periods; record a substantive explanation. Changes to technology or geometry appear as removed/added claims. Preserve previous packages and receipts. Freeze an immutable review snapshot. Invalid snapshots can be preserved for internal history but cannot produce official-upload files; synthetic snapshots never produce official-upload files.

Review privacy/license permissions and exact SHA-256 snapshot before downloading. The ZIP contains separate upload or clearly nonupload review files, engineering CSV/methodology, validation, source manifest, certification checklist and SHA-256 inventory. Raw Fabric address files and applicant/customer contact information are excluded. Supporting private attachment binaries remain in the existing document system; include required reviewed FCC engineering attachments manually through approved procedures.

Authorized company personnel must manually authenticate to `https://bdc.fcc.gov/`, upload the reviewed files, run official validation, resolve portal errors and complete required corporate-officer/qualified-engineer certification. **The application neither submits nor certifies.** Record actual receipt references and validation results against the frozen filing. Prepare a new immutable filing revision for corrections; never overwrite submitted history.

## Challenges, calendar and reminders

Record actual challenge identifiers, confirmed notification dates, verified applicable rule and approved private evidence. A verified availability notification may calculate 60 calendar days under the pinned rule; verify applicability and later changes. Fabric challenge deadlines require their own official notice and manual confirmed deadline. No response is submitted automatically. Associate existing technician work orders and documents; preserve revision history.

Choose 90, 60, 30, 14, 7 or 1 days for an internal reminder. Slack drafts reuse the existing durable plan/outbox and still require separate channel/provider authorization. They contain dates/references, no Fabric/customer data. Staff email transport is **not implemented** because the existing email recipient contract only supports verified customers/applicants; a manual draft is supplied without creating fake customer records. A scheduler does not silently authorize delivery.

## Backup, troubleshooting and rollback

Use the existing controlled installation and encrypted database/configuration/document/key backup procedures. NOC-136 extends the actual installer and second-host recovery probes to assert snapshot decryption, license metadata and digest preservation; consult final CI evidence before claiming they passed. Restoring only PostgreSQL without the encryption key cannot recover encrypted records.

* `401/403`: use a private administrator session; review license access expiry. Do not route through a public gateway.
* `409`: review exact preview/revision, source fields, geometry, evidence, identity and authorization. Retry the same operation identity only for unchanged intent.
* `503`: investigate private storage availability; preserve evidence. Do not bypass migration or signature checks.
* Frozen records: create a reviewed revision. No destructive downgrade exists for migration 0037. Follow the existing explicit backup recovery process; never restore over newer production data automatically.
* Expired Fabric access: records are quarantined, not automatically deleted. A licensed operator must review permitted renewal/retention/purge procedures. Do not extend metadata on a frozen release to bypass a license.
