# Task log

Rules: [AGENTS.md](AGENTS.md). Live workflow results win over this file.

- **Updated:** 2026-12-27 UTC by Claude Code
- **Active executor:** none; released after the push that contains this entry
- **Branch / pull request:** `feature/noc-142-production-completion`, [#156](https://github.com/treichhart1/nwo-noc/pull/156), draft and stacked
- **Commit:** the one containing this entry; previous pushed commit `6d65f60e76e4518aaa8e6e89d2743f8c33d6caf0`
- **Migration head:** `0049_pushover_notifications` (additive; `0001`-`0048` unchanged)
- **Decisions:** offline release candidate NO-GO, production NO-GO, LibreNMS retirement NO-GO

## Workflow results

| Commit | Run | Result |
|---|---|---|
| `6d65f60` | [push 52182675173](https://github.com/treichhart1/nwo-noc/actions/runs/52182675173) | **Failed**: independent VM job. Other jobs: see the run |
| `6d65f60` | [PR 52182681616](https://github.com/treichhart1/nwo-noc/actions/runs/52182681616) | **Failed**: independent VM job, then the RF release job that depends on it |
| This commit | Look up by commit | Not known when written |

So the scheduler correction does **not** have 26 of 26 yet.

## Done

- Scheduler: contention correction kept with its 16 tests; optional 1-4 RouterOS lanes, default 1.
- Monitoring: standard SNMP interfaces, CPU, memory, UPS, sensors, BGP and OSPF; ICMP reachability; RouterOS 7 routing sessions; SNMPv2c only by expiring exception.
- Alerts: thresholds, hysteresis, acknowledgement, one maintenance scope, parent correlation.
- Native Pushover from the official documentation. Nothing sent.
- GUI: network monitoring views and Pushover administration, with browser acceptance added to CI.
- Support: nine evidence categories, human review required.
- Installer: managed starts wait for the unchanged systemd start limit.
- Records: [matrix](docs/release/NOC-142/powercode/LIBRENMS-READINESS.md), [completion](docs/release/NOC-142/COMPLETION.md), [production readiness](docs/release/NOC-142/PRODUCTION-READINESS.md), [operator guide](docs/release/NOC-142/monitoring/OPERATOR-GUIDE.md).

## Local verification of this source

| Check | Result |
|---|---|
| Default backend suite | 2,825 passed, 1,434 skipped (they need PostgreSQL) |
| PostgreSQL files from the CI list, in shards | 3,058 passed, 3 skipped, 0 open failures. One schema test first failed because of a leftover benchmark schema in the scratch database; it passed after cleanup |
| Compiled browser acceptance | 11 checks, 13 screenshots, passed |
| Migrations | `0001`-`0048` identical, `0049` applies, no drift |
| Supply chain and Bandit gates | Passed, 0 unreviewed |

Not run locally: installer VM, container images and performance gates. This host cannot qualify them.

## Failures kept

- `6d65f60`, PR run, VM job: private ingress refused to start, `start-limit-hit`, after 104 passing checks. Cause found: rapid stop/start cycles in upgrades used up the limit. Corrected in the installer (D041).
- `6d65f60`, push run, VM job: the installed-browser step failed after the reboot. **Cause unknown.** The step name is only in the job's artifact. The job log now prints it.
- `de1931c` (run 52154103025) and `e7de1fc` (run 52153562719), VM job: core TLS fixture deadline. Led to the contention correction.
- `92cf2b7` (run 52152411988): retained-history support diagnostic failed. Cause unknown.
- Rounds above 15 seconds: [PERFORMANCE-BLOCKERS.md](docs/release/NOC-142/PERFORMANCE-BLOCKERS.md).
- Found by new tests and fixed: the durable spool rejected the new collector kinds (D042).

## Open

1. All 26 jobs on one commit, including the VM job.
2. Extend the signed read-only host scope to `snmp` and `reachability`; it refuses them today.
3. Vendor documents: Aviat, RACOM RAy3, AF11, RouterOS 6 BGP and PSU fields.
4. A qualified host for combined 360-round and six-hour runs.
5. Live acceptance, signing, licensing, VPN/MFA, off-site backup, owner authorization.

## Next assignment

1. Read the workflow results for this commit. If the VM browser step fails again, use the printed step name to find the cause.
2. With owner approval, extend the signed host scope and its VM acceptance.
3. Implement each vendor profile when its documentation arrives.
