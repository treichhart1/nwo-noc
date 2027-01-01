# Live activation guide

**No live step is authorized by this document.** Each stage needs its own written approval, date and approver. LibreNMS stays on until stage 12 is signed.

The same rule applies at every stage: change one thing, watch it, record it. The immediate stop is always:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py disable
```

**Stop and roll back** if a round takes more than 15 seconds, receipts are missing, a false outage appears, device CPU rises noticeably, or any unapproved destination is contacted.

> **Known gap for stage 10.** The signed host authorization covers equipment and data sources only, not message providers. The installed host therefore cannot send messages, whatever the provider switches say. Provider addresses change, so the exact-address rule does not fit them. A reviewed outbound path is needed first, and that is a new owner decision.

> **Known limit for stage 11.** An authorization lasts at most 7 days, so someone must sign at least weekly.

## Stage 1. Install with collectors disabled

**Needs:** Written installation approval.

**Do:** Follow the [VM106 guide](INSTALL-VM106.md).

**Accept when:** `verify.sh` has no failure; every integration is off; the dashboard shows unknown, not healthy.

**If it fails:** Keep logs and follow [installation failed](BACKUP-ROLLBACK.md#installation-failed).

**Roll back:** Restore the VM106 snapshot.

## Stage 2. Private access, TLS, backup and recovery

**Needs:** Stage 1 accepted.

**Do:** Create named accounts. Put VPN and MFA in front. Install the private certificate. Back up, restore on another machine, reboot.

**Accept when:** Access works only through the VPN; a restore on another machine shows the same record counts; services return after a reboot.

**If it fails:** Do not continue without a working restore.

**Roll back:** Return to the snapshot or the last verified backup.

## Stage 3. Small read-only pilot: MikroTik and UISP

**Needs:** Written live-monitoring approval naming the devices.

**Do:** Import one router and one UISP server. Prepare, sign and activate as described in [signed host authorization](SIGNED-HOST-SCOPE.md), at 300 seconds. Watch for 24 hours, then add one device per model, at most ten.

**Accept when:** CPU, memory, interface rates and uptime match WinBox and UISP; every poll has one receipt; router CPU does not rise noticeably; an unapproved address is refused.

**If it fails:** A login or timeout error is a collection failure, not an outage. Check the account, certificate and address.

**Roll back:** Run `disable`.

## Stage 4. Powercode, read-only

**Needs:** Approval for the billing source; read-only API key.

**Do:** First complete the backup and private-field encryption steps in the [Powercode guide](../NOC-142/powercode/OPERATOR-GUIDE.md). Sign a new scope with the `powercode` source and only `synchronize`. Enter origin and key in the private Powercode screen. Run one supervised synchronization, then review status mappings. Add `tickets` later.

To turn on private-field encryption on the installed host, take and verify a backup first, then:

```bash
echo 'CUSTOMER_PII_ENCRYPTION_ENABLED=true' | sudo tee -a /etc/nwo-noc/runtime.env >/dev/null && sudo systemctl restart nwo-noc
```

Then run the offline conversion on the Powercode screen until nothing remains. Do not turn this setting off afterwards. The conversion is tested on PostgreSQL but **not** yet on an installed VM, so rehearse it on the restored copy from stage 2.

**Accept when:** Customer and service counts match Powercode; unclear matches wait for review; nothing changed in Powercode.

**If it fails:** A partial or unstable page set is rejected as a whole. Keep the error and do not force it.

**Roll back:** Turn the source off on its screen, then activate a scope without it.

## Stage 5. LibreQoS, read-only

**Needs:** Approval; read-only account.

**Do:** Sign a scope with the `libreqos` source and `telemetry`. Approve the node, then review circuit matches.

**Accept when:** Rates and circuit counts match the LibreQoS screen; shaping is unchanged; node CPU does not rise noticeably.

**If it fails:** Unmatched circuits stay unmatched until reviewed.

**Roll back:** Turn the node off on its screen, then activate a scope without it.

## Stage 6. SNMP, ICMP, UPS and environment

**Needs:** SNMPv3 users; exact models and firmware.

**Do:** Add one device of each type to the collectors file. Confirm sensor units and UPS limits on site. Use SNMPv2c only with its separate exception.

**Accept when:** Values match the device's own screen; a planned UPS transfer and one unplugged port alert and recover; ICMP loss alone is not called a confirmed outage.

**If it fails:** `identity changed` means the interface index moved: correct the enrollment.

**Roll back:** Activate the earlier scope without the new devices.

## Stage 7. Expand to the reviewed inventory

**Needs:** Stages 3 to 6 accepted.

**Do:** Add devices in batches of at most ten, one site at a time. Keep 24 hours between batches at first. Try two router lanes only if routers queue.

**Accept when:** Every round is at most 15 seconds; no missing receipts; memory, disk growth and queue delay stay stable.

**If it fails:** Stop expanding at the first round over 15 seconds and keep the measurement.

**Roll back:** Activate the last accepted scope.

## Stage 8. Validate Customer Health and outage correlation

**Needs:** Reviewed customer-to-device matches.

**Do:** Compare the health view with known good and bad customers. Cause one planned outage at a site with a maintenance window, and one without.

**Accept when:** One parent outage groups its downstream devices; customers with missing data show unknown; every conclusion lists its evidence.

**If it fails:** Correct the match, not the evidence. Wrong grouping blocks stage 10.

**Roll back:** Return to device-only monitoring; keep the history.

## Stage 9. Configure notification providers, sending disabled

**Needs:** Provider accounts.

**Do:** Enter provider credentials in the private screens. Leave every sending, network-approval and worker switch off. Review templates, consent, quiet hours, escalation and recipients with the built-in simulation.

**Accept when:** Simulated alerts choose the right recipients once; STOP blocks a recipient; nothing leaves the host.

**If it fails:** Correct the policy and simulate again.

**Roll back:** Remove the provider credential.

## Stage 10. Notification acceptance

**Needs:** Separate approval for each provider; the network gap below resolved.

**Do:** Send one supervised message per provider to one consenting staff member. Test acknowledgement, and an emergency Pushover once.

**Accept when:** One message arrives, one receipt is stored, a repeat is not sent, acknowledgement stops escalation.

**If it fails:** An unclear result is held, never resent automatically. Check the provider's own log.

**Roll back:** Turn off that provider's switches.

## Stage 11. Operational stability

**Needs:** Stages 7 and 8 accepted; six-hour qualification passed.

**Do:** Run beside LibreNMS for at least 30 days. Renew the authorization on time. Do one upgrade, one restore and one reboot in that period.

**Accept when:** No missed real outage and no false one; rounds at most 15 seconds; backups restore; alerts agree with LibreNMS each week.

**If it fails:** Any missed or false outage restarts the 30 days.

**Roll back:** Run `disable`; LibreNMS remains the system of record.

## Stage 12. LibreNMS retirement review

**Needs:** Stage 11 accepted.

**Do:** Complete the [device comparison](../NOC-142/powercode/LIBRENMS-READINESS.md#device-by-device-comparison-procedure) for each group.

**Accept when:** Every required metric is covered for every device in the group; the owner signs per group; LibreNMS is backed up and can be turned back on.

**If it fails:** One missing required metric keeps that device on LibreNMS.

**Roll back:** Turn LibreNMS back on from its backup.

## Record for each stage

| Stage | Commit | Scope reference and expiry | Approved by | Date | Result | Evidence location |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |
| 6 | | | | | | |
| 7 | | | | | | |
| 8 | | | | | | |
| 9 | | | | | | |
| 10 | | | | | | |
| 11 | | | | | | |
| 12 | | | | | | |
