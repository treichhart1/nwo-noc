# Northwest Ohio Broadband — operator preparation handbook

**Preparation document only. NOC140B remains NO-GO for actual installation until qualification and separate authorization.** No actual Proxmox server, paid account, live shaper or production credentials are required for development or this handbook.

Use the existing [complete installation handbook](../NOC-140/INSTALLATION-HANDBOOK.md), [configuration reference](../NOC-140/CONFIGURATION.md), [Proxmox sizing](../NOC-140/PROXMOX-SIZING.md), [hardware acceptance](../NOC-140/HARDWARE-ACCEPTANCE.md) and [projection upgrade/backfill requirements](../NOC-140A/INSTALLATION-NOTES.md) together with the corrections below. Historical rc.1 commands and37-migration wording describe that historical package, not an approved current release.

## Prepare the worksheet

Record hostname,Ubuntu24.04amd64 image,CPU model/dedicated cores,RAM,persistent datastore/storage capacity and flush/power-loss guarantees,private static IP/subnet/gateway,approved DNS/NTP,VPN/MFA/SSH sources,firewall/egress policy,private TLS trust and renewal,backup destination/retention and **public** age recipient. Never put passwords,private encryption/signing keys or provider tokens in a worksheet,command argument or public artifact.

For an isolated lab plan at least4modern dedicated vCPUs,8GBRAM,100GBpersistentSSD; preferred initial operational planning8vCPU,16GBRAM,250GBenterpriseSSD/NVMe plus independent encrypted backup storage. These are planning recommendations, not certified1000-device production capacity. Account separately for raw monitoring retention,PostgreSQLWAL/indexes,documents,FCCsnapshots,GIS/LiDAR,malware scanning and retained backups. Preserve original strict benchmark resource limits; recommended VM sizing does not waive its gates.

Create the VM on an operator-approved private Proxmox network with persistent ext4 inside Ubuntu, storage flush honored,no public dashboard or database exposure. Keep5432/6379/8000/18090private; verify Docker firewall effects independently. No automated network discovery,host network/firewall/SSH changes or live provider activation is part of preparation.

## After qualification and explicit installation approval

1. Independently review final commit/tree,all final CI jobs,exact-image evidence,required mature/combined/six-hour results,license/native-risk decisions and approved artifact trust. No next qualified package currently exists. Never substitute a moving branch or call a checksum a signature.
2. Use the existing `scripts/host/preflight.py --json` read-only utility and `scripts/host/lab.py plan --commit "$RC_COMMIT" --tree "$RC_TREE"` on the separately authorized empty Ubuntu lab VM. Actual approved source identifiers must come from a reviewed eligible manifest; no unqualified source is recommended here.
3. Separately authorize host prerequisites and guided `prepare --execute`,then inspect all four immutable image identities,SBOM,audits/scans,private labTLS,backup recipient and controlled-test approval. Separately authorize `install --execute`; preserve production signature and existing-installation rejection requirements.
4. Current source must contain the unchanged43-revision chain through `0043_customer_health`. Do not use obsolete37-revision expectations. Reviewed upgrades must preserve0001–0043,canonical customer/support/health records,encrypted credentials,monitoring history andFCCsnapshots. Current source changes invalidate derived monitoring projections; perform reviewed bounded backfill or retain raw fallback as documented.
5. Verify all services,migration head,private dashboard and first administrator through the existing installer/verify utilities. Administrator password is privately prompted; no default password. Validate scheduled encrypted backup,reboot and second-host restoration using independently held recovery keys. Do not delete volumes to retry a failed install.

## First-run synthetic configuration

Set organization/timezone;create POP/tower inventory;add devices/topology/IPAM observations;review conservative monitoring defaults;configure alert rules and maintenance;configure backup schedule/system health;then import synthetic canonical customers and explicitly review service/tower/AP associations. Unmapped/stale health is unknown,not healthy. Review canonical tickets in the existing technician/support workspace.

LibreQoS: independently obtain exact3.0.10/API0.2.0version,approvedHTTPSorigin/CA,read-only API key and actual entitlement/circuit cap for each server. Store credentials only in the encrypted write-only settings. Review inventory-digest circuit association and ambiguous IPv4/IPv6 candidates before approval. Globalqueue totals never become customer counters. Keep native collection disabled until separately authorized.

Powercode: official native API documentation is still required; approved synthetic/local synchronized records are usable. Do not invent endpoints or provision accounts. UISP: require approved read-only contract,version,origin/CA and explicit device allowlist. Hardware: one separately approved representative router/switch/radio at a time,read-only credentials,TLS and300-second pilot polling; compare supported fields with actual device evidence. Wave unsupported contracts remain blocked.

Support: separately configure approved support number and Twilio/Telnyx sender registration,channel-purpose consent,OTP registered destinations and limits. AI/local/cloud endpoints remain disabled until authorized,with bounded resource budgets and grounded diagnostics. SendGrid/SMTP,Slack,WordPress and public gateways each require independent authorization and controlled fixture/live acceptance. Never let one channel approval authorize another.

Keep automatic remediation,customer communications,public incident publication,Powercode writes andFCCsubmission disabled. Final live integration acceptance and production authorization are independent from software/controlled-installation evidence.

## Operator acceptance and recovery

Record actual private exposure/VPN/MFA checks,current malware definitions,license decisions,production signing/registry approval and physical off-site rehearsal separately. Restore database,configuration,documents and encryption keys on an independent failure domain; verify customer health mappings/history,support tickets/conversations,FCCsnapshots,monitoring samples/receipts,authentication and reboot. CI VMs prove only their executed disposable scenario. Failed upgrades preserve state/logs and require guarded rollback or reviewed restore; no automatic volume deletion or signature bypass.

## Current qualification command

The historical NOC140A collector command is superseded by the additional mandatory combined report. Only after all required experiments actually pass, use the reviewed final head and actual run IDs:

```sh
python scripts/release/collect_qualification.py --commit EXACT_REVIEWED_HEAD --push-run VERIFIED_PUSH_RUN_ID --pr-run VERIFIED_PR_RUN_ID --long-report /PRIVATE_EVIDENCE/six-hour.json --mature-report /PRIVATE_EVIDENCE/mature.json --combined-report /PRIVATE_EVIDENCE/combined.json --output /PRIVATE_EVIDENCE/qualification.json
```

These identifiers are deliberately not installation recommendations: no qualified six-hour result or next eligible package currently exists. The command validates evidence; it does not sign, publish,authorize production or install anything. Missing combined evidence,unscanned actual diagnostic images,changed source tree or any required failed round is rejected.
