# NOC-143 completion report

> Later work and the current list of blockers: [NOC-144](../NOC-144/README.md).

Final qualification and deployment preparation. Development is frozen except for critical defects.

## GO / NO-GO

| Decision | Result | Why |
|---|---|---|
| Installation on VM106 | **NO-GO** | The host qualification results must be reviewed and accepted first, then written approval is needed |
| Live monitoring | **NO-GO** | Needs an accepted installation, a signing key and approver, read-only accounts and written approval |
| Production operation | **NO-GO** | No six-hour qualification, no live acceptance, no production signing, no off-site restore |
| LibreNMS retirement | **NO-GO** | Three microwave profiles are missing, and there is no live comparison |

Since the owner's approval of 2026-12-28, round time is judged only on a dedicated host: [performance policy](../PERFORMANCE-POLICY.md). GitHub still must pass all 26 jobs for everything else.

## Workflow results

A commit cannot contain its own results. For the commit that contains this file, see the latest runs on [pull request 156](https://github.com/treichhart1/nwo-noc/pull/156) and [TASK-LOG.md](../../../TASK-LOG.md).

| Commit | Run | Result |
|---|---|---|
| `effd23a` | [push 52313626404](https://github.com/treichhart1/nwo-noc/actions/runs/52313626404) | **Passed**, 13 of 13. Slowest shared-runner rounds: standard 8.658 s, sustained 9.929 s |
| `effd23a` | [PR 52313633387](https://github.com/treichhart1/nwo-noc/actions/runs/52313633387) | **Passed**, 13 of 13. Shared-runner diagnostic over 15 s: standard 3 of 18 rounds, slowest 19.31 s; sustained 7 of 60, slowest 20.416 s. Not a pass for round time |
| `915407f` | [push 52300698731](https://github.com/treichhart1/nwo-noc/actions/runs/52300698731) | **Failed**: host package job, 7 of 60 sustained rounds over 15 s, slowest 21.031 s, on slow storage. No data lost; then the RF release job |
| `915407f` | [PR 52300710565](https://github.com/treichhart1/nwo-noc/actions/runs/52300710565) | **Passed**, 13 of 13 |
| `cd0b099` | [push 52260568531](https://github.com/treichhart1/nwo-noc/actions/runs/52260568531) | **Failed**: two sustained rounds took 15.020 and 15.101 s on a slow processor; then the release job. [Analysis](PERFORMANCE.md#same-source-different-test-machines) |
| `cd0b099` | [PR 52260575106](https://github.com/treichhart1/nwo-noc/actions/runs/52260575106) | **Passed**, 13 of 13 |
| `0322c04` | [push 52234494243](https://github.com/treichhart1/nwo-noc/actions/runs/52234494243) | **Failed**: one standard round took 16.225 s on slow storage; then the release job that depends on it |
| `0322c04` | [PR 52234503063](https://github.com/treichhart1/nwo-noc/actions/runs/52234503063) | **Passed**, 13 of 13 |
| `e3db08b` | [push 52231135301](https://github.com/treichhart1/nwo-noc/actions/runs/52231135301) | **Failed**: one sustained round took 15.234 s on a slowed processor; then the release job |
| `e3db08b` | [PR 52231140806](https://github.com/treichhart1/nwo-noc/actions/runs/52231140806) | **Failed**: two standard rounds took 17.8 and 19.9 s on a test machine with slow storage. [Comparison](PERFORMANCE.md#same-source-different-test-machines) |
| `6cd66fc` | [push 52210168386](https://github.com/treichhart1/nwo-noc/actions/runs/52210168386) | **Passed**, 13 of 13 |
| `6cd66fc` | [PR 52210176512](https://github.com/treichhart1/nwo-noc/actions/runs/52210176512) | **Failed**: one sustained round took 15.421 s; then the release job that depends on it. [Analysis](PERFORMANCE.md#the-6cd66fc-failure-reproduced) |
| `011394d` | [push 52203467068](https://github.com/treichhart1/nwo-noc/actions/runs/52203467068) | **Passed**, 13 of 13 |
| `011394d` | [PR 52203471649](https://github.com/treichhart1/nwo-noc/actions/runs/52203471649) | **Failed**: three Powercode tests whose test data went out of date on a slow runner. Test data corrected; the product was right |
| `22fc729` | [push 52198463816](https://github.com/treichhart1/nwo-noc/actions/runs/52198463816) | **Failed**: installation and database jobs, see below. VM job **passed** |
| `22fc729` | [PR 52198469705](https://github.com/treichhart1/nwo-noc/actions/runs/52198469705) | **Failed**: same two jobs. VM job **passed** |
| `fcb269e` | [push 52190545309](https://github.com/treichhart1/nwo-noc/actions/runs/52190545309) | **Failed**: independent VM job |
| `fcb269e` | [PR 52190551348](https://github.com/treichhart1/nwo-noc/actions/runs/52190551348) | **Failed**: independent VM job |
| `6d65f60` | [push 52182675173](https://github.com/treichhart1/nwo-noc/actions/runs/52182675173) | **Failed**: independent VM job |
| `6d65f60` | [PR 52182681616](https://github.com/treichhart1/nwo-noc/actions/runs/52182681616) | **Failed**: independent VM job, for another reason: a service start limit, corrected in `fcb269e` |

**Cause of the repeated VM failure, now reproduced:** after the test VM restarts, the synthetic routers report a lower uptime. The alert engine then correctly waits for three new samples before confirming a problem again. The test looked too early. It had passed before only because one router was delayed, so its alert from before the restart was still showing. The test now waits for fresh confirmation, which is stricter. Alert behaviour was not changed. `test_restart_evidence_postgres.py` keeps this under test.

**The two `22fc729` failures, both reproduced and corrected:**

- *Installation job:* a guard locks the six dashboard files approved in NOC-137A, and the ICMP correction had edited three of them. Those files are restored byte for byte. `main.tsx` now hands the dashboard the ICMP result instead, so the count stays correct and the guard is unchanged.
- *Database job:* the every-workspace browser check found that Maintenance left a request open when the per-minute limit refused it. The page never read the reply. It now reads it and shows the real reason.

## Done in NOC-143

- **Signed host authorization** extended to SNMP, SNMPv2c by exception, ICMP, UPS, sensors, radio, microwave, extra UISP servers, Powercode and LibreQoS. Off by default.
- **Every-workspace browser test:** all 32 workspaces in dark and light at three sizes, opening every tab and section. It is now part of CI.
- **Empty pages fixed:** ten workspaces, among them FCC, planning, applications and field, showed an empty page when opened at the general workspace address, such as a bookmark. The menu always worked. The browser test first missed this; it now fails on the old source.
- **Tower cards fixed:** tower names were broken in the middle of a word.
- **Misleading status fixed:** a network monitored only by ICMP showed "0 of 0 devices". The dashboard now counts both TCP and ICMP checks.
- **Missing guard fixed:** SNMP radio and microwave reads now recheck the authorization before every request.
- **Route test:** fails if any new API route is open without a session.
- **Private addresses removed** from the current documentation; see the [audit](SECURITY-AUDIT.md) for what remains.
- **Combined workload test** with all collectors, imports, Customer Health, tickets, notifications and dashboard together.

No migration was added. The head is `0049_pushover_notifications`, and `0001` to `0048` are unchanged.

## Deliverables

| # | Deliverable | Where |
|---:|---|---|
| 1 | Completion report | This page and the [NOC-142 matrix](../NOC-142/COMPLETION.md) |
| 2 | Production readiness matrix | [READINESS-MATRIX.md](READINESS-MATRIX.md) |
| 3 | Screenshot gallery | CI artifact `nwo-noc-all-modules-preview`, plus the existing module previews |
| 4 | Security and privacy audit | [SECURITY-AUDIT.md](SECURITY-AUDIT.md) |
| 5 | Vendor dependencies | [Vendor documents](READINESS-MATRIX.md#vendor-documents) |
| 6 | LibreNMS readiness | [LIBRENMS-READINESS.md](../NOC-142/powercode/LIBRENMS-READINESS.md) |
| 7 | Performance results | [PERFORMANCE.md](PERFORMANCE.md) and the [acceptance policy](../PERFORMANCE-POLICY.md) |
| 8 | Six-hour run | Not performed. [Blocker and host procedure](QUALIFICATION-HOST.md) |
| 9 | Installation candidate and checksums | CI artifact `nwo-noc-test-installation-package`; published only if the jobs before it pass |
| 10 | VM106 installation guide | [INSTALL-VM106.md](INSTALL-VM106.md) |
| 11 | Live activation guide | [ACTIVATION.md](ACTIVATION.md) |
| 12 | Backup and rollback guide | [BACKUP-ROLLBACK.md](BACKUP-ROLLBACK.md) |
| 13 | CI results | [Above](#workflow-results) |
| 14 | Owner checklist | [OWNER-CHECKLIST.md](OWNER-CHECKLIST.md) |
| 15 | GO / NO-GO | [Above](#go--no-go) |
| 16 | Repository privacy and Actions usage | [REPOSITORY-PRIVACY.md](REPOSITORY-PRIVACY.md) |

The candidate archive contains the exact source history, a commit and tree manifest, the migration list, dependency lists, SBOMs, image scan reports and checksums. It is marked as a controlled-test candidate, performance `NOT QUALIFIED`, not production-approved.
