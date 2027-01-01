# AI NOC development rules

Permanent rules for every executor (Claude Code, OpenAI Codex or a person). Current state is in
[TASK-LOG.md](TASK-LOG.md). Only the owner approves changes to this file. This repository is public.

## Goal

Finish Northwest Ohio Broadband's operational NOC and eventually replace LibreNMS. Finish what exists before adding scope.
Out of scope: Splynx, Preseem, UISP CRM billing, Sonar, commercial licensing, multi-tenant hosting, white labeling.

## Never, without written owner authorization

- Merge, rebase, force-push, rewrite history or push an empty commit. Pull requests stay draft and stacked.
- Deploy, or touch production equipment, UISP, Powercode records, LibreQoS shaping, firewalls, Authelia, the NOC virtual machine or live message providers.
- Modify, stop or retire LibreNMS.
- Send messages, change billing or submit FCC filings.
- Commit credentials, private addresses, customer data or internal host names. Use documentation addresses such as `203.0.113.0/24`.

## Architecture

- One of each: monitoring scheduler, device inventory, history, alert store, notification and escalation path, credential vault, Customer Health. Extend them; never add a parallel one.
- Equipment access is read-only: no SNMP SET, no walks or discovery scans, no caller-supplied OIDs or RouterOS commands, no reboots.
- SNMPv3 authPriv is the policy. SNMPv2c stays off unless both host switches and an expiring per-device exception exist. No automatic downgrade.
- Every live path is off by default and needs separate host, administrator and per-device or per-event approval.
- A failed management read is not a customer outage. Missing, stale and unknown stay visible and never become zero or healthy.
- AI output cites evidence and needs human review. It gets no device commands and no billing writes.
- Never invent vendor OIDs, MIBs, units, firmware capabilities or model identities. If documentation is missing, record the exact need and continue elsewhere.
- Migrations are additive. Published migrations stay byte-for-byte unchanged.

## Qualification gates (never weaken, skip, disable or quarantine)

- 13 jobs per workflow; the push and pull request runs make 26 per commit.
- 1,000 devices, 40 POPs, every designated round at most 15 seconds, original CPU and memory quotas, history depths and PostgreSQL durability, complete samples and unique receipts.
- The owner's own production host has a separate 500-device class with every other limit unchanged (owner approval 2027-01-01, [policy](docs/release/PERFORMANCE-POLICY.md#500-device-class)). It never proves 1,000 devices, which stays NOT QUALIFIED there. GitHub still runs 1,000.
- The 210-second read-only worker check, combined 360-round profiles and a genuine six-hour run. Shorter runs do not substitute.
- Round time is judged only on the dedicated host, where `scripts/release/qualification_preflight.py` passes (owner approval 2026-12-28, [policy](docs/release/PERFORMANCE-POLICY.md)). GitHub's shared runners still run the standard and sustained profiles on every commit: a slow round is recorded as a diagnostic, never as a pass, and any other failure fails the job.
- Everything else stays mandatory on GitHub Actions. Never push unchanged or documentation-only commits to get a faster runner.
- systemd start limits and the harness rule against resetting failure counters stay as they are.

## Evidence

- Tie every result to an exact commit and tree. A skipped test is not a pass; a diagnostic is not acceptance; a fixture is not hardware certification.
- Keep failures. Never overwrite them with a later pass, and say when a cause is unknown.
- Detailed evidence lives in `docs/release/NOC-<n>/`. Do not delete historical pull request evidence until its preserved copy and links are verified.

## Environment

- Python 3.12, `backend/requirements*.txt` locks, Node 22, disposable PostgreSQL 16. History tests need full Git history (`git fetch --unshallow`).
- Database tests need `RF_INTEGRATION_TEST_DATABASE_URL` and `SUPPORT_INTEGRATION_DB_URL` pointing at a disposable database migrated to head. Without them they skip.
- `.github/workflows/ci.yml` is the authoritative list of checks. A new PostgreSQL test file must be added to its `rf-postgres-integration` list.
- The independent VM job needs KVM and runs in GitHub Actions.

## Handoff

1. **Start:** read this file and `TASK-LOG.md`, fetch, check the commit and a clean tree, then compare the log with live workflow results. Live results win.
2. **One writer at a time.** The log names the active executor. Everyone else works read-only until it is released.
3. **Finish:** update the log with the work, commit, push and record the workflow run numbers. A commit cannot contain its own results, so the next entry records them.
