# Backup, rollback and emergency guide

## Emergency: stop all collection

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py disable
```

This revokes the authorization, stops the worker and brings it back offline. Data is kept. An administrator can also use the emergency stop in the web settings; it blocks every live integration and survives restarts.

To stop the whole NOC without deleting anything:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py service-stop
```

LibreNMS keeps alerting throughout. Confirm it is working, then record what happened.

## Back up

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py backup --controlled-test --quiesce
```

This briefly stops the application. It saves the database, configuration, encryption keys, application data and exact release, encrypted to the age public key. Copy the file and manifest off the host and check the hash there. A copy on the same machine is not disaster recovery.

After one restore test has passed, a schedule can be turned on:

```bash
sudo systemctl enable --now nwo-noc-backup.timer
```

**Custody:** keep the age private key off the NOC in two protected places with named owners. If it is lost, no backup can be opened.

## Restore on another machine

Use a separate, isolated host. Follow [BACKUP_RESTORE.md](../../../BACKUP_RESTORE.md#isolated-restore). In short: check the hash, decrypt with the private key, restore into a **new** database, start the matching release, then compare counts and history.

A restored host always starts offline. It needs its own signed authorization.

## Upgrade

1. Run `disable`. An upgrade invalidates the authorization anyway.
2. Take a backup and copy it off the host.
3. From the approved new checkout:

```bash
sudo bash upgrade.sh --controlled-test --approval APPROVED_TARGET_MANIFEST
```

4. Run `verify.sh`, then prepare and sign a new authorization for the new commit.

## If something fails

### Installation failed

Nothing live was touched. Keep the logs. Restore the VM106 snapshot, or correct the reported cause and start again. Do not delete database volumes to get past an error.

### Upgrade failed before migration

The old release and data are intact. Read the journal, then start and verify the old release:

```bash
sudo python3 /opt/nwo-noc/current/scripts/host/manager.py service-start --controlled-test
```

### Upgrade failed after migration started

The file `recovery-required.json` blocks automatic start on purpose. **Do not delete it**, and do not downgrade the database. Restore the pre-upgrade backup into a new database with the old release, compare the data, and get approval before switching.

### Collection misbehaves after activation

Run `disable`. Missing data shows as unknown or stale. Fix the cause, then activate again with a signed file.

## What has been tested

| Test | Where | Limit |
|---|---|---|
| Clean install, login, migrations, reboot | GitHub Actions VM | Synthetic data |
| Encrypted backup, restore on a second VM, receiver reboot, history kept | GitHub Actions VM | Not a physical off-site restore |
| Upgrade and a rejected failing upgrade | GitHub Actions VM and host job | Synthetic data |
| Physical off-site restore | **Not done** | Owner action |

Latest results are in the [completion report](README.md#workflow-results).
