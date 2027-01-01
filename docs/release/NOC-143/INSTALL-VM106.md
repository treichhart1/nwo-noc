# Installation guide for VM106

The whole sequence, with the live checks that follow, is in [VM106 installation and acceptance](../NOC-144/VM106-ACCEPTANCE.md). This page explains the installation part.

**Not authorized yet.** Start only after written approval that names the accepted commit and the archive SHA-256. The package is a *controlled-test candidate*, not a production release. It installs with every integration off.

Stay with the existing design: Ubuntu 24.04, Docker, private loopback HTTPS on port 18090, systemd services and encrypted backups.

## Before you start

- [ ] All 26 CI jobs passed on that commit ([results](README.md#workflow-results)).
- [ ] The owner reviewed and accepted the host qualification of that commit ([criteria](../PERFORMANCE-POLICY.md#final-acceptance-criteria)).
- [ ] VM106 has 4 or more CPUs, 8 GiB memory, 120 GiB free disk and a CPU type of x86-64-v2 or newer. The Proxmox default `qemu64` type fails.
- [ ] Persistent ext4 storage and a synchronized clock.
- [ ] A Proxmox snapshot, and a named person who can restore it.
- [ ] An age **public** key. The private key was created and stays off VM106.
- [ ] Outbound HTTPS, DNS and NTP for preparation. No inbound access except SSH from the VPN.
- [ ] An operator with an interactive SSH terminal.

If VM106 already holds an NOC installation, stop: the installer refuses to overwrite it. Use the [upgrade steps](BACKUP-ROLLBACK.md#upgrade).

## 1. Download and check

From the accepted push run, download the artifact `nwo-noc-test-installation-package`. Compare its SHA-256 with the completion report, unpack it into a new private folder, then run:

```bash
sha256sum -c SHA256SUMS
```

Stop on any mismatch. Extract the archive, enter its folder, and read `CANDIDATE.json`: its commit must be the approved one.

## 2. Install

```bash
sudo bash install.sh
```

Do not pipe answers into it. It asks for four things:

1. `ISOLATED LAB` chooses the controlled-test mode, the only mode an unsigned package can use.
2. `PREPARE ISOLATED LAB` builds and scans the images. High or critical findings stop it.
3. `INSTALL ISOLATED LAB` creates the database, applies migrations `0001` to `0049` and starts the services.
4. A hidden administrator password. There is no default password.

If it stops, keep the folder and logs, and see [failure handling](BACKUP-ROLLBACK.md#installation-failed).

## 3. Sign in privately

From the management computer, through the VPN:

```bash
ssh -N -L 18090:127.0.0.1:18090 USER@VM_ADDRESS
```

Open `https://localhost:18090/?workspace=settings`. Check the printed TLS fingerprint and trust only that certificate. Do not click through a certificate warning. The first-run guide then walks through the existing setup screens.

## 4. Verify

```bash
sudo /opt/nwo-noc/current/verify.sh --controlled-test
```

- [ ] No line says `FAILED`.
- [ ] The dashboard shows *unknown* or *not measured*, not healthy.
- [ ] Every integration shows off.
- [ ] A wrong password is refused, and sign-out ends the session.

## 5. Back up and restart

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py backup --controlled-test --quiesce
```

- [ ] Copy the encrypted backup and its manifest off VM106 and check the hash there.
- [ ] Restore it on a separate machine with the private key. See [restore](BACKUP-ROLLBACK.md#restore-on-another-machine).
- [ ] Reboot VM106 in a planned window. All services return, and `verify.sh` passes again.

## Acceptance record

| Item | Value |
|---|---|
| Commit and tree | |
| Archive SHA-256 | |
| Installed by, date | |
| `verify.sh` result | |
| Backup hash and off-site location | |
| Restore test result | |
| Reboot result | |
| Accepted by | |

Next: [activation guide](ACTIVATION.md), stage 2.
