# Task log

Rules: [AGENTS.md](AGENTS.md). Live workflow results win over this file.

- **Updated:** 2026-12-28 UTC by Claude Code (NOC-143)
- **Active executor:** none; released after the push that contains this entry
- **Branch / pull request:** `feature/noc-142-production-completion`, [#156](https://github.com/treichhart1/nwo-noc/pull/156), draft and stacked
- **Commit:** the one containing this entry; previous pushed commit `fcb269ec83d6e7ecd34575207bb2214bfa839bb4`
- **Migration head:** `0049_pushover_notifications` (`0001`-`0048` unchanged; no new migration)
- **Decisions:** installation, live monitoring, production and LibreNMS retirement are all NO-GO. See the [NOC-143 report](docs/release/NOC-143/README.md)
- **Feature freeze:** only critical defects, missing security controls and existing acceptance requirements

## Workflow results

| Commit | Run | Result |
|---|---|---|
| `6d65f60` | [push 52182675173](https://github.com/treichhart1/nwo-noc/actions/runs/52182675173) | **Failed**: independent VM job, browser step after reboot |
| `6d65f60` | [PR 52182681616](https://github.com/treichhart1/nwo-noc/actions/runs/52182681616) | **Failed**: independent VM job, service start limit |
| `fcb269e` | [push 52190545309](https://github.com/treichhart1/nwo-noc/actions/runs/52190545309) | **Failed**: independent VM job, phase `customer_health_api` |
| `fcb269e` | [PR 52190551348](https://github.com/treichhart1/nwo-noc/actions/runs/52190551348) | **Failed**: independent VM job, same phase; then the RF release job that depends on it |
| This commit | Look up by commit | Not known when written |

No commit since `0c97fcb` has 26 of 26. One `fcb269e` push job was still running when this was written.

## Done in NOC-143

- Signed host scope format 2: SNMP, SNMPv2c by exception, ICMP, UPS, sensors, radio, microwave, extra UISP, Powercode, LibreQoS (D043). Installer acceptance extended with a synthetic SNMPv3 switch and ICMP.
- Dashboard counts ICMP checks too (D044). SNMP radio transports recheck the authorization per request (D045).
- Browser check of all 32 workspaces in CI (D046). Its first version passed ten empty pages; the screenshots exposed that. The app now opens those addresses correctly, and the check fails on the old source (D049). Tower names no longer break in mid-word. Test that refuses unreviewed open routes (D047).
- Combined workload test with every collector and import together. Correctness only.
- Security audit, qualification host procedure, VM106 guide, 12-stage activation guide, backup guide and owner checklist in `docs/release/NOC-143/`.

## Local verification of this source

| Check | Result |
|---|---|
| Default backend suite | 2,705 passed, 1,622 skipped (nearly all need PostgreSQL) |
| PostgreSQL files, in four shards | 2,882 passed, 3 skipped (real ClamAV) |
| PostgreSQL and packaging files outside the shards | 310 passed; a few files overlap with the shards |
| Every-workspace browser check | 32 workspaces, 35 views, 8,867 control inspections, passed |
| Monitoring browser acceptance | 11 checks, 13 screenshots, passed |
| Supply chain, `pip-audit`, `npm audit`, Bandit | Passed, 0 unreviewed |

Not run locally: installer VM, container images and performance gates. This host cannot qualify them.

## Failures kept

- `6d65f60` push, `fcb269e` push and PR, VM job, browser step after reboot. **Cause found and reproduced.** The restarted routers report a lower uptime, so alerts correctly need three new samples; the test looked too early. It now waits for new confirmation. Test: `test_restart_evidence_postgres.py`.
- `6d65f60` PR, VM job: `start-limit-hit`. Corrected in the installer (D041).
- `de1931c` (run 52154103025) and `e7de1fc` (run 52153562719), VM job: core TLS fixture deadline. Led to the contention correction.
- `92cf2b7` (run 52152411988): retained-history support diagnostic failed. Cause unknown.
- Rounds above 15 seconds: [PERFORMANCE-BLOCKERS.md](docs/release/NOC-142/PERFORMANCE-BLOCKERS.md). Cause unknown.
- The combined workload round takes 18.5 to 20.1 seconds on the unqualified development host. Not acceptance; see [PERFORMANCE.md](docs/release/NOC-143/PERFORMANCE.md).

## Open

1. All 26 jobs on one commit, including the VM job with the new signed-scope checks.
2. A qualified host for combined 360-round and six-hour runs: [procedure](docs/release/NOC-143/QUALIFICATION-HOST.md).
3. No outbound path for messages on the installed host (D048). Owner decision.
4. Vendor documents: Aviat, RACOM RAy3, AF11, RouterOS 6.
5. Everything in the [owner checklist](docs/release/NOC-143/OWNER-CHECKLIST.md).

## Next assignment

1. Read the workflow results for this commit and record the run numbers here.
2. If all pass, record the archive SHA-256 from `nwo-noc-test-installation-package` for the owner's installation decision.
3. Do not add features.
