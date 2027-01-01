# Task log

Rules: [AGENTS.md](AGENTS.md). Live workflow results win over this file.

- **Updated:** 2027-01-01 UTC by Claude Code (NOC-144)
- **Active executor:** none; released after the push that contains this entry
- **Branch / pull request:** `feature/noc-142-production-completion`, [#156](https://github.com/treichhart1/nwo-noc/pull/156), draft and stacked
- **Commit:** the one containing this entry; previous pushed commit `b9fe3c7849142de51ffebaf9624490f0e471f51d`
- **Migration head:** `0049_pushover_notifications` (`0001`-`0048` unchanged; no new migration)
- **Decisions:** installation, live monitoring, production and LibreNMS retirement are all NO-GO. See the [final list](docs/release/NOC-144/README.md)
- **Performance:** NOT QUALIFIED. Round time is judged only on the dedicated host ([policy](docs/release/PERFORMANCE-POLICY.md)). The owner's server is to be qualified for 500 devices; 1,000 stays NOT QUALIFIED there
- **Feature freeze:** only critical defects, missing security controls and existing acceptance requirements

## Workflow results

| Commit | Run | Result |
|---|---|---|
| `6d65f60` | [push 52182675173](https://github.com/treichhart1/nwo-noc/actions/runs/52182675173) | **Failed**: independent VM job, browser step after reboot |
| `6d65f60` | [PR 52182681616](https://github.com/treichhart1/nwo-noc/actions/runs/52182681616) | **Failed**: independent VM job, service start limit |
| `fcb269e` | [push 52190545309](https://github.com/treichhart1/nwo-noc/actions/runs/52190545309) | **Failed**: independent VM job, phase `customer_health_api` |
| `fcb269e` | [PR 52190551348](https://github.com/treichhart1/nwo-noc/actions/runs/52190551348) | **Failed**: independent VM job, same phase; then the RF release job that depends on it |
| `22fc729` | [push 52198463816](https://github.com/treichhart1/nwo-noc/actions/runs/52198463816) | **Failed**: installation job (approved dashboard lock) and database job (every-workspace browser check). Independent VM job **passed** |
| `22fc729` | [PR 52198469705](https://github.com/treichhart1/nwo-noc/actions/runs/52198469705) | **Failed**: same two jobs, same causes. Independent VM job **passed** |
| `011394d` | [push 52203467068](https://github.com/treichhart1/nwo-noc/actions/runs/52203467068) | **Passed**, 13 of 13 |
| `011394d` | [PR 52203471649](https://github.com/treichhart1/nwo-noc/actions/runs/52203471649) | **Failed**: database job, three Powercode tests with a clock fault in their test data |
| `6cd66fc` | [push 52210168386](https://github.com/treichhart1/nwo-noc/actions/runs/52210168386) | **Passed**, 13 of 13 |
| `6cd66fc` | [PR 52210176512](https://github.com/treichhart1/nwo-noc/actions/runs/52210176512) | **Failed**: host package job, sustained round 25 took 15.421 s; then the RF release job that depends on it |
| `e3db08b` | [push 52231135301](https://github.com/treichhart1/nwo-noc/actions/runs/52231135301) | **Failed**: host package job, sustained round 48 took 15.234 s on a slowed processor; then the RF release job |
| `e3db08b` | [PR 52231140806](https://github.com/treichhart1/nwo-noc/actions/runs/52231140806) | **Failed**: host package job, standard rounds of 17.792 and 19.898 s on slow storage; then the RF release job. The other 11 passed |
| `0322c04` | [push 52234494243](https://github.com/treichhart1/nwo-noc/actions/runs/52234494243) | **Failed**: host package job, one standard round of 16.225 s on slow storage; then the RF release job |
| `0322c04` | [PR 52234503063](https://github.com/treichhart1/nwo-noc/actions/runs/52234503063) | **Passed**, 13 of 13 |
| `cd0b099` | [push 52260568531](https://github.com/treichhart1/nwo-noc/actions/runs/52260568531) | **Failed**: host package job, sustained rounds of 15.020 and 15.101 s on a slow processor; then the RF release job |
| `cd0b099` | [PR 52260575106](https://github.com/treichhart1/nwo-noc/actions/runs/52260575106) | **Passed**, 13 of 13 |
| `915407f` | [push 52300698731](https://github.com/treichhart1/nwo-noc/actions/runs/52300698731) | **Failed**: host package job, 7 of 60 sustained rounds over 15 s, slowest 21.031 s, on slow storage. No data lost; then the RF release job |
| `915407f` | [PR 52300710565](https://github.com/treichhart1/nwo-noc/actions/runs/52300710565) | **Passed**, 13 of 13 |
| `effd23a` | [push 52313626404](https://github.com/treichhart1/nwo-noc/actions/runs/52313626404) | **Passed**, 13 of 13. Slowest shared-runner rounds: standard 8.658 s, sustained 9.929 s |
| `effd23a` | [PR 52313633387](https://github.com/treichhart1/nwo-noc/actions/runs/52313633387) | **Passed**, 13 of 13. Shared-runner diagnostic over 15 s: standard 3 of 18 rounds, slowest 19.31 s; sustained 7 of 60, slowest 20.416 s. Not a pass for round time |
| `b9fe3c7` | [push 53198041398](https://github.com/treichhart1/nwo-noc/actions/runs/53198041398) | 11 passed and the host package job still running when this was written; look it up |
| `b9fe3c7` | [PR 53198046690](https://github.com/treichhart1/nwo-noc/actions/runs/53198046690) | **Passed**, 13 of 13 |
| This commit | Look up by commit | Not known when written |

`effd23a` is the first commit since `0c97fcb` with 26 of 26, both on the first attempt. Its package (archive SHA-256 `8c0f7a02be260952ca2137c38e1c9aa14a4696b60c9f2463400ce8c630d392d9`) was downloaded and every checksum matched. **It is superseded** by the correction below. The host package jobs of the `fcb269e`, `22fc729` and `011394d` push runs passed.

## 500-device class (owner approval 2027-01-01)

- **Trial** on the owner's server, source `b9fe3c7`, information only: 500 devices at most 9.4 s; 1,000 devices over 15 s in all 18 rounds ([figures](docs/release/NOC-144/TRIAL-500.md)). No faster machine of the owner was available. The owner first kept 1,000 only, then approved a separate 500-device class with every other rule unchanged ([wording](docs/release/PERFORMANCE-POLICY.md#500-device-class)).
- **Test tools:** `QUALIFICATION_DEVICES=500` on the host and `collect_qualification.py --devices 500`. The default stays 1,000 everywhere, GitHub still runs 1,000, and evidence for one count is refused for the other.
- **Product (D052):** at most 500 devices are polled one by one; extra ones are refused and shown, and polled ones keep running. A signed scope with more is refused. No migration.
- **Rented server:** after approving, the owner decided to rent a server for the test. Not ordered or checked yet. It can run the unchanged 1,000-device phases (leave `QUALIFICATION_DEVICES` out). That does not qualify the owner's own server, which keeps its 500 limit and needs its own 500-device phases.
- **Supersedes** the `b9fe3c7` candidate.
- **Still open:** the UISP read of about 600 radios at the same time is not measured.
- **Verified locally:** default backend suite 2,900 passed, 1,625 skipped; 452 monitoring tests on PostgreSQL; the standard, combined (six rounds, 1,000 customers) and mature-history workloads at 500 devices, up to 1,000 stored samples per device. Integrity only; this host cannot qualify. The warning was checked in a browser. Not run here: installer VM, container images, and the host phases.

## Done in NOC-144

- **Corrected (D051):** equipment that UISP does not know could not be enrolled with its real vendor, so SNMP, UPS and sensor monitoring could not be set up on an installed host. The reviewed import now takes `vendor` and `site`. The VM acceptance test used a direct database insert, which hid this; it now uses the import. No migration.
- **Documents:** [final list](docs/release/NOC-144/README.md), [check of the existing qualification VM](docs/release/NOC-144/QUALIFICATION-VM-CHECK.md) and [VM106 installation and acceptance](docs/release/NOC-144/VM106-ACCEPTANCE.md).
- **Host procedure:** its Docker block closed the SSH session on an error; corrected. It now uses `/srv/noc-144`, so older test files stay untouched, and starts the three phases with one command.
- **Not done here:** the three qualification phases. No computer of the owner is attached to the development session.
- **Verified locally:** default backend suite 2,887 passed, 1,623 skipped (nearly all need PostgreSQL); 32 inventory tests on PostgreSQL; signed-scope tests; Bandit. The VM check commands were run against stand-in Proxmox tools, not a real node.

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
| Every-workspace browser check | 32 workspaces, 35 views, 8,899 control inspections, passed |
| Monitoring browser acceptance | 11 checks, 13 screenshots, passed |
| Supply chain, `pip-audit`, `npm audit`, Bandit | Passed, 0 unreviewed |

Not run locally: installer VM, container images and performance gates. This host cannot qualify them.

## Corrected after `22fc729`

- The six dashboard files approved in NOC-137A are byte-identical again. `ui/checkedDevices.ts` passes them the ICMP result (D044). The lock was not changed.
- Maintenance reads refused replies, so no request stays open (D050). A first guess, the test server's short connection queue, was wrong as the cause; that queue did overflow and is now longer.
- `qualify_phase.sh` chains scan, inputs, host check and run for one phase. The [host procedure](docs/release/NOC-143/QUALIFICATION-HOST.md) has the Proxmox commands.
- The candidate packager prints the archive SHA-256 in the job log.
- [Privacy and Actions assessment](docs/release/NOC-143/REPOSITORY-PRIVACY.md). Visibility unchanged. Standard private runners have 2 CPUs, so required gates will probably fail there.

## Corrected after `011394d`

- Three tests in `test_powercode_integration.py` failed whenever they ran more than 10 minutes after the suite was loaded. The export time was fixed at load, but the package time followed the clock, so the package became newer than its export. The product was right to refuse it. The PR suite took 17:42 and failed; the push suite took 9:41 and passed. Reproduced by ageing the clock 40 minutes; only the test data changed. Every other test file that uses a load-time clock was run the same way.

## Corrected after `6cd66fc`

- The 15.421 s round was a storage pause. **Reproduced**; no code correction was made: [analysis](docs/release/NOC-143/PERFORMANCE.md#the-6cd66fc-failure-reproduced). In a comparison of 56 runs, 10 missed the limit: 7 on machines with slow storage and 3 on slow processors. A faster history reader was tested and withdrawn, because it only reduced measuring overhead. The same can happen on any commit. Do not rerun the job: qualification accepts only first-attempt runs (`collect_qualification.py`).
- The seven old artifacts that CI needs are now verified copies in `docs/release/retained-artifacts/`, read by `retained_evidence.py`. The 2027-02-21 deadline no longer applies.
- The qualification host procedure starts from the CI package instead of a GitHub clone, and checks the disk first.

## Changed after `915407f`: where round time is judged

The owner approved this in writing on 2026-12-28. No limit, workload, quota, durability setting or history depth changed, and earlier failures stay failures.

- **GitHub:** both timing profiles still run with the same commands. `shared_runner_timing.py` records a slow round as a diagnostic; any other failure, and any round over 30 seconds, fails the job. Checked against the real reports of `011394d`, `e3db08b`, `0322c04` and `cd0b099`: only their slow rounds were recorded.
- **Candidate:** `CANDIDATE.json` and `START-HERE.md` say `NOT QUALIFIED` and carry both diagnostics. `readiness.json` no longer claims that the monitoring soak passed.
- **Dedicated host:** the original phase now binds its standard and sustained reports to the exact source, and each phase keeps image contents and provenance.
- **Final evidence:** `collect_qualification.py` now needs all three host phases with passed host checks. It used to accept a release without the host's standard and sustained runs, and with only one of the two combined runs. Both gaps are closed.
- **Original phase:** it now fails when a mature-history round is over 15 seconds. Before, only the later evidence check would have noticed.
- **Verified locally:** default backend suite 2,880 passed, 1,622 skipped; Bandit, ruff, supply chain and dashboard lock passed. Not run here: the changed CI steps and the host phases themselves.

## Failures kept

- `6d65f60` push, `fcb269e` push and PR, VM job, browser step after reboot. **Cause found and reproduced.** The restarted routers report a lower uptime, so alerts correctly need three new samples; the test looked too early. It now waits for new confirmation. Test: `test_restart_evidence_postgres.py`.
- `6d65f60` PR, VM job: `start-limit-hit`. Corrected in the installer (D041).
- `de1931c` (run 52154103025) and `e7de1fc` (run 52153562719), VM job: core TLS fixture deadline. Led to the contention correction.
- `92cf2b7` (run 52152411988): retained-history support diagnostic failed. Cause unknown.
- Rounds above 15 seconds: [PERFORMANCE-BLOCKERS.md](docs/release/NOC-142/PERFORMANCE-BLOCKERS.md). Cause unknown.
- The combined workload round takes 18.5 to 20.1 seconds on the unqualified development host. Not acceptance; see [PERFORMANCE.md](docs/release/NOC-143/PERFORMANCE.md).

## Open

1. 26 of 26 jobs for this commit, on the first attempt. Then it is the candidate. Slow rounds on GitHub do not block this.
2. **The dedicated host** for the original, combined 360-round and six-hour runs at 500 devices. The VM exists and is prepared up to section 2: [procedure](docs/release/NOC-143/QUALIFICATION-HOST.md).
3. Everything in the [final list](docs/release/NOC-144/README.md): owner actions, external dependencies and production blockers.

## Next assignment

Performance qualification, then controlled installation. No new features.

1. Read the workflow results for this commit and record the run numbers here with the next real change, not in a commit of their own.
2. If all 26 pass, download the package of the **push** run and verify it. The pull request run packages a temporary merge commit. The accepted commit stays the one that passed; a later log-only commit does not replace it.
3. Owner: run the three phases at 500 devices on the prepared VM. It shares a server with a running production system, which has priority.
4. Check the returned evidence with `collect_qualification.py --devices 500` and update the decisions.
5. Owner: review and accept the results in writing, then decide on installation on VM106.
