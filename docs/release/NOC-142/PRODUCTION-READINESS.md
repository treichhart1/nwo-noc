# Production readiness

> Current status, owner checklist and activation steps are in [NOC-143](../NOC-143/README.md). This page is the earlier NOC-142 record.

| Decision | Result |
|---|---|
| Continue offline development and review | **GO** |
| Offline release candidate | **NO-GO** until all 26 jobs pass on one exact commit |
| Production activation | **NO-GO** |
| LibreNMS retirement | **NO-GO** |

Software being complete does not authorize production use. Current commit and workflow results are in [TASK-LOG.md](../../../TASK-LOG.md).

## Software completed

- **Monitoring:** interfaces, reachability, CPU, memory, temperature, power, UPS, environment, routing sessions, history and graphs. See the [matrix](powercode/LIBRENMS-READINESS.md).
- **Scheduler:** contention correction, optional bounded RouterOS lanes, durable receipts for every collector kind.
- **Alerting:** thresholds, hysteresis, deduplication, acknowledgement, escalation, recovery, one maintenance scope, parent correlation.
- **Notifications:** native Pushover joins Twilio, Telnyx, Slack and email. Nothing was sent.
- **GUI:** device, routing, power, topology, alert and configuration views in the existing interface.
- **Support:** nine evidence categories, never a confirmed cause, human review required.
- **Installer:** managed starts wait for the systemd start-limit window instead of failing.

## Software still open

- An outbound path for messages on the installed host. The signed scope covers equipment and data sources only.
- RouterOS 6 BGP and PSU fields, OSPFv3 and IPv6 BGP peers.
- Aviat, RACOM and AF11 profiles, blocked by documentation.

## What the owner must supply or decide

| # | Action | Unblocks |
|---:|---|---|
| 1 | Vendor documents listed in the [matrix](powercode/LIBRENMS-READINESS.md#vendor-documents-the-owner-must-obtain) | Aviat, RACOM, AF11, RouterOS 6, UPS and sensor models |
| 2 | Done in NOC-143: the signed scope covers SNMP and ICMP | A signing key and approver are still needed |
| 3 | A qualified test host: 4 or more CPUs, cgroup v2, persistent ext4 with working flush, enough space and time | Combined 360-round and six-hour runs |
| 4 | Pushover application and recipient keys, and one supervised emergency test | On-call alerts |
| 5 | One pilot device of each model with a read-only account | Live acceptance |
| 6 | Production signing key custody, and a license review | Approved release |
| 7 | VPN and MFA in front of the private NOC | Any remote access |
| 8 | An independent off-site backup location and a restore test there | Recovery acceptance |
| 9 | Written authorization for the NOC virtual machine | Installation |

## Security

- Private access only, through VPN and MFA. No administrator route may be public.
- Every live integration keeps its own switch, approval and encrypted credentials.
- SNMPv2c needs a time-limited exception per device.
- Lower-severity image findings and license questions still need review; see `COMPLETION.json` D017.
- Field encryption key custody and retention need a deployment review; see D028.

## Performance

Not qualified. Combined 360-round and six-hour runs have never passed on a qualified host. Earlier rounds above 15 seconds are kept in [PERFORMANCE-BLOCKERS.md](PERFORMANCE-BLOCKERS.md). The limits are unchanged.

## Live acceptance still required

MikroTik RouterOS 6 and 7, airMAX, Cambium, standard SNMP devices, UPS units, sensors, ICMP, microwave radios, UISP, Powercode, LibreQoS, Pushover, Slack, SMS and email. Each needs its own authorization, comparison and recorded result.

## Before installing on the NOC virtual machine

1. Ubuntu 24.04 with at least the x86-64-v2 CPU level, for example the `Nehalem` CPU model or newer. The default `qemu64` model fails.
2. At least 4 CPUs, 8 GiB memory and 120 GiB disk, as used by the VM test.
3. Persistent storage that honours flush, and correct time.
4. An encrypted backup recipient key stored away from the host.
5. A signed package whose checksum matches the accepted commit.
6. A virtual machine snapshot, and a named person who can roll back.

## Controlled activation

1. Install with every integration off. Verify login, backup and an isolated restore.
2. Enroll one device at 300 seconds. Watch for 24 hours.
3. Add one device per model, then batches of at most ten.
4. Turn on one notification provider with one test recipient.
5. Run beside LibreNMS and follow its comparison procedure.

**Stop if** a round exceeds 15 seconds, receipts are missing, a false outage appears, or device CPU rises noticeably.

## Rollback

1. Use the emergency disable control. It stops collection and keeps the data.
2. Turn off the notification switches.
3. Go back to the previous release with the installer. If a migration has started, restore the encrypted pre-upgrade backup instead; do not downgrade the database by hand.
4. Confirm LibreNMS alerting is working, then record what happened.

LibreNMS stays on during all of this, so stopping the NOC does not remove existing monitoring.
