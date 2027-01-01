# NOC-144: remaining work, blockers and owner actions

This is the final list. The [owner checklist](../NOC-143/OWNER-CHECKLIST.md) has the same items in detail, for ticking off.

| Decision | Result |
|---|---|
| Installation on VM106 | **NO-GO** until the host qualification is accepted |
| Live read-only monitoring | **NO-GO** until installation is accepted |
| Production operation | **NO-GO** |
| LibreNMS retirement | **NO-GO** |

## Corrected in NOC-144

**Equipment that UISP does not know could not be enrolled (D051).** The only import for such equipment always recorded the vendor as MikroTik, and the application has no "add device" screen. A switch, UPS or sensor therefore could not be monitored on an installed host. The CI installation test had hidden this by writing the record straight into the database. The import now accepts a vendor and the site name. The CI test uses the import too.

This changes the application, so the candidate built from `effd23a` is **superseded**. Qualify the commit that contains this correction. It was made now because any later change would have cost another full day of runs.

## Requirements still open

Everything not listed is implemented with synthetic tests only. **No part has live acceptance.**

| Area | Implemented | Still open |
|---|---|---|
| LibreNMS replacement | 15 of 22 capabilities, 4 more in part ([matrix](../NOC-142/powercode/LIBRENMS-READINESS.md)) | Aviat, RACOM RAy3 and AF11 profiles; RouterOS 6 BGP and power supplies; IPv6 BGP; OSPFv3. Discovery is by reviewed import on purpose |
| MikroTik | RouterOS 6 and 7, read-only | Live comparison for each model. Queue statistics and SwOS are not measured |
| UISP | Several servers, read-only | Live check of each installed version |
| Powercode | Read-only accounts, services and tickets | Live comparison; private-field encryption rehearsed on an installed host. No billing writes or provisioning, by rule |
| LibreQoS | Read-only telemetry | Live comparison |
| Pushover | Sending, priorities, receipts, acknowledgement and cancel | The installed host cannot reach any message provider (D048); account; supervised test |
| Customer support | Inbox, AI answers, tickets, on-call, VIP rules, several numbers, outage replies and reviewed bulk messages ([guide](../NOC-142/communications/WORKSPACE.md)) | The same message path; carrier registration. Radio reboot is excluded: equipment access is read-only |
| Customer Health | Evidence, outage grouping, history | Reviewed customer-to-device matches. "Reachable" there uses the TCP check only, so a device checked only by ICMP shows unknown |

## Owner actions, in order

| # | Action | Unblocks |
|---:|---|---|
| 1 | Run the two read-only checks of the [existing qualification VM](QUALIFICATION-VM-CHECK.md) and return the output | Choice of the test machine |
| 2 | Prepare that machine and run the three phases, about 25 hours ([procedure](../NOC-143/QUALIFICATION-HOST.md)) | Performance qualification |
| 3 | Review and accept the results in writing | Request for installation |
| 4 | Create the age backup key and choose two protected places for it, and an off-site backup location | Installation, recovery |
| 5 | Approve installation on VM106 in writing, naming commit, tree and archive SHA-256 | [Parts A and B](VM106-ACCEPTANCE.md) |
| 6 | VPN with MFA in front of VM106; private certificate | Access for anyone else |
| 7 | Name an approver and create the monitoring signing key away from VM106 | Every live connection |
| 8 | Read-only accounts and certificates: MikroTik, UISP, Powercode, LibreQoS, SNMPv3 users | Parts C to F |
| 9 | Approve each live part separately in writing | Parts C to F |
| 10 | Decide how the installed host may reach message providers | Pushover, SMS, Slack, email |
| 11 | Decide whether an authorization may last longer than 7 days | Operation without weekly signing |
| 12 | Decide on repository privacy and a protection rule for `main` | Repository security |

Actions 4 and 7 can be done now. None of them needs a secret in chat or GitHub.

## External dependencies

| From | What |
|---|---|
| Aviat | MIB archive for the exact firmware; SNMPv3 license status |
| RACOM | RAy3 MIB for the exact firmware; written answer on SNMPv3 authPriv |
| Ubiquiti | AF11 MIB or UISP field list, and a secure way to read it |
| MikroTik | RouterOS 6 field list for BGP peers and power supplies, or upgrade those routers to 7 |
| UPS and sensor vendors | MIB, only for units without the standard MIBs |
| Twilio or Telnyx, Pushover, Slack, email | Accounts and carrier registration |
| FCC Fabric vendor | License, only if the filing module will hold Fabric data |
| Lawyer | Redis and third-party license review |

## Production blockers

1. No accepted host qualification: original, combined 360-round and six-hour runs were never performed.
2. VM106 is not installed and not accepted.
3. No live comparison of any device, source or provider.
4. No restore at a physical off-site place.
5. No production signing key. The package can only be installed in controlled-test mode.
6. Access through VPN and MFA is not confirmed.
7. No message path, so no on-call alerts from the new NOC. **Until this is solved, LibreNMS must keep alerting.**
8. Three microwave profiles are missing, so LibreNMS must stay for those links.
9. 30 days side by side with LibreNMS, without a missed or false outage, have not started.

## Combined runs

The approved combined phase is two independent runs of 180 rounds each: 500, 1,000 and 2,500 customers, 60 rounds each. Together they are the 360 rounds. Both are mandatory.
