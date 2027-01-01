# VM106: installation and live read-only acceptance

One sequence from download to the signed acceptance record. **Not authorized yet.** Part A needs written installation approval. Parts C to F each need their own written live-monitoring approval.

Do the steps in order and stop at the first failure. Keep the output. Names, addresses and keys stay in private records, never in GitHub or chat. LibreNMS is not changed.

**Stop all collection at any moment:**

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py disable
```

## Before part A

- [ ] The [qualification results](../PERFORMANCE-POLICY.md#final-acceptance-criteria) were accepted in writing for this exact commit.
- [ ] Written approval names the commit, the tree and the archive SHA-256.
- [ ] VM106 has 4 CPUs, 8 GiB memory, 120 GiB free on ext4, CPU type x86-64-v2 or newer and a synchronized clock.
- [ ] A Proxmox snapshot exists, and a named person can restore it.
- [ ] An age key pair exists. Only the public key goes to VM106.

This command on VM106 changes nothing. If it prints a path, VM106 already has an NOC: stop and use the [upgrade steps](../NOC-143/BACKUP-ROLLBACK.md#upgrade).

```bash
ls -d /opt/nwo-noc /etc/nwo-noc /var/lib/nwo-noc 2>/dev/null; nproc; free -h; df -h /; timedatectl show -p NTPSynchronized
```

The approval covers at most **500 devices** polled one by one ([policy](../PERFORMANCE-POLICY.md#500-device-class)).

## Part A. Install, everything off

Copy the downloaded `.tar.gz` and `SHA256SUMS` into a new private folder on VM106. Set the approved values:

```bash
export COMMIT=PASTE_THE_COMMIT ARCHIVE_SHA256=PASTE_THE_ARCHIVE_SHA256
```

Check and unpack. Continue only if the last line says `Package verified`:

```bash
A=$(ls nwo-noc-*.tar.gz) && echo "$ARCHIVE_SHA256  $A" | sha256sum -c - && mkdir package && tar -xzf "$A" -C package --strip-components=1 && cd package && sha256sum --quiet -c CONTENTS.sha256 && grep -q "$COMMIT" CANDIDATE.json && echo "Package verified"
```

Install from an interactive terminal. It asks for `ISOLATED LAB`, `PREPARE ISOLATED LAB`, `INSTALL ISOLATED LAB` and a hidden administrator password:

```bash
sudo bash install.sh
```

```bash
sudo /opt/nwo-noc/current/verify.sh --controlled-test
```

Sign in through the VPN and an SSH tunnel as described in the [installation guide](../NOC-143/INSTALL-VM106.md#3-sign-in-privately).

**Pass:** no `FAILED` line; the dashboard shows unknown, not healthy; every integration is off.

## Part B. Backup, restore and restart

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py backup --controlled-test --quiesce
```

Copy the encrypted file and its manifest off VM106, [restore them on another machine](../NOC-143/BACKUP-ROLLBACK.md#restore-on-another-machine), then reboot VM106 in a planned window and run `verify.sh` again.

**Pass:** the restored copy shows the same record counts, and all services return. Do not go on without a working restore.

## Part C. First live pilot: one MikroTik router and one UISP server

### C1. Prepare the equipment (owner, in a change window)

These are changes on your equipment. Make them yourself, under your own change control. The NOC cannot make them.

- [ ] Router: a separate account with only the `read` and `api` policies, limited to VM106's address.
- [ ] Router: API-SSL on port 8729 with a certificate from your private CA that names the management address. Plain API 8728 stays off. Details: [equipment guide](../NOC-122/EQUIPMENT-COMPATIBILITY.md#operator-procedure-after-separate-authorization).
- [ ] UISP: a read-only token, and a certificate that VM106 can verify.
- [ ] Firewall: VM106 to those two addresses only, ports 8729 and 443.

### C2. Create the signing key, once

On the **approver's** computer, not on VM106. It needs OpenSSL 3, for example any Ubuntu 24.04 machine. It asks for a passphrase:

```bash
umask 077 && openssl genpkey -algorithm ED25519 -aes256 -out monitoring-authority-private.pem && openssl pkey -in monitoring-authority-private.pem -pubout -out monitoring-authority.pub && sha256sum monitoring-authority.pub
```

Copy only `monitoring-authority.pub` to VM106, and the CA certificates of the equipment as `approved-monitoring-ca.pem`. Compare the hash by phone, then install both:

```bash
sha256sum monitoring-authority.pub && sudo install -o root -g root -m 0600 monitoring-authority.pub /etc/nwo-noc-monitoring.pub && sudo install -o root -g root -m 0600 monitoring-authority.pub /root/monitoring-authority.pub && sudo install -o root -g root -m 0600 approved-monitoring-ca.pem /root/approved-monitoring-ca.pem
```

### C3. Add the router to the inventory

First add its site on the **Sites** screen. Then write the file with real values. `site` is the exact site name; `vendor` may be left out for MikroTik:

```bash
sudo install -m 0600 /dev/null /root/pilot-devices.json && sudo nano /root/pilot-devices.json
```

```json
{"format": "noc-native-inventory-v1", "devices": [
  {"external_id": "pilot-router", "name": "Pilot router", "vendor": "MikroTik", "address": "203.0.113.10", "site": "Pilot tower"}
]}
```

Preview. Nothing is saved and no device is contacted:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-devices --snapshot-file /root/pilot-devices.json --administrator admin
```

If the preview is right, repeat it with the `source_sha256` it printed, and write down the `device_id` of the answer:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-devices --snapshot-file /root/pilot-devices.json --administrator admin --approve-sha256 PASTE_SOURCE_SHA256
```

### C4. Prepare, sign and activate

This asks for device ID, address, account, UISP address and token, and an approval reference. Secrets are hidden and stored encrypted. It contacts nothing:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py prepare --scope-directory /root/noc-scope-1 --ca-file /root/approved-monitoring-ca.pem --authority-file /root/monitoring-authority.pub
```

The approver receives `authorization.json`, reads every address in it, and signs exactly that file:

```bash
openssl pkeyutl -sign -inkey monitoring-authority-private.pem -rawin -in authorization.json -out authorization.sig
```

Back on VM106. **This starts the live read-only connections:**

```bash
sudo install -o 10001 -g 10001 -m 0400 authorization.sig /root/noc-scope-1/authorization.sig && sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py activate --scope-directory /root/noc-scope-1
```

```bash
sudo /opt/nwo-noc/current/verify.sh --controlled-test
```

The authorization ends after 24 hours and collection then stops. Data stays. To go on, [renew it](../NOC-143/SIGNED-HOST-SCOPE.md#renew-before-expiry) with a new folder name.

### C5. Compare for 24 hours

Read both screens within the same minute, at least three times: at the start, in the busy hour and at the end. Explain every difference above 10 percent before passing it.

| Check | Compare with | Pass |
|---|---|---|
| CPU, memory, uptime | WinBox | Same values |
| Interface rates, errors, drops | WinBox | Same values; missing counters show unavailable, not zero |
| UISP device list and radio values | UISP | Same devices, values and times |
| Poll history | NOC monitoring screens | One receipt for each poll, no gaps |
| Router load | WinBox, day before and during | No noticeable rise |
| Nothing changed | Router's own change history and log | Only logins by the read-only account |
| Nothing else contacted | Firewall log for VM106 | Only the two approved addresses |
| UISP read with the full device list | NOC poll times before and during | No poll delayed |
| Alerts | UISP and WinBox | No false outage, no missed one |

**Fail:** run `disable`, keep the records and do not add devices.

## Parts D to F. The other sources, one at a time

Each part repeats C4 and C5 with a new folder and a collectors file. Copy the format from [signed host authorization](../NOC-143/SIGNED-HOST-SCOPE.md#prepare-a-collectors-file), save it as `/root/collectors.json` (owner root, mode 0600) and add this to the `prepare` command:

```text
--collectors-file /root/collectors.json
```

| Part | Source | Extra preparation | Pass |
|---|---|---|---|
| D | **Powercode**: first only `synchronize`, later `tickets` | Turn on [private-field encryption](../NOC-143/ACTIVATION.md#stage-4-powercode-read-only) first, rehearsed on the restored copy. Enter origin and key on the Powercode screen | Customer and service counts match; unclear matches wait for review; nothing changed in Powercode |
| E | **LibreQoS**: `telemetry` | Read-only key on the LibreQoS screen | Rates and circuit counts match; shaping unchanged; node load does not rise |
| F | **SNMPv3, ICMP, UPS, sensors**: one device of each type | Add equipment that UISP does not know with C3, giving its real `vendor` | Values match the device's own screen; one planned UPS transfer and one unplugged test port alert and recover |

After F, expand in [batches of at most ten](../NOC-143/ACTIVATION.md#stage-7-expand-to-the-reviewed-inventory). Messages stay off: the installed host has no outbound path for them yet.

## Acceptance record

Keep the filled-in record private. One row per part.

| Part | Commit | Approval reference and expiry | Started and ended (UTC) | Result | Differences explained | Accepted by |
|---|---|---|---|---|---|---|
| A | | | | | | |
| B | | | | | | |
| C | | | | | | |
| D | | | | | | |
| E | | | | | | |
| F | | | | | | |
