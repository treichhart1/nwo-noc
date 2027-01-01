# Retained performance blockers

Production remains NO-GO. No history, durability, quotas, samples, receipts or timing requirements were changed by the functional corrections. No new general benchmark campaign or unchanged failed qualification retry was started.

Accepted NOC141B source: `ef49e82661110977f2ea27b99d1d8d98895c5a1f`. Raw push1134 artifact17514585026, run50945587210, ZIP SHA256 `b002d421f22891a001b629661f81f55f969dce0a15733020cdb540fbb2716d77`. These are inherited observations, not qualification of NOC142.

| Profile | Round | Wall seconds | Monitoring CPU seconds | Full I/O pressure seconds | Maximum fsync ms | Maximum commit ms |
|---|---:|---:|---:|---:|---:|---:|
| Mature100 samples/device | 1 | 17.115 | 14.525 | 3.215304 | 260.119 | 188.779 |
| Extended120, initial seed0 | 14 | 17.092 | 9.773 | 6.556536 | 433.537 | 427.975 |
| Extended120, initial seed0 | 96 | 15.447 | 12.372 | 3.258257 | 456.792 | 591.378 |
| Extended120, initial seed0 | 118 | 15.035 | 12.058 | 3.478154 | 408.451 | 387.349 |

All four are failures against15seconds and remain retained. Per-round sample counts1000, required fsync3000 and SELECT5834 were preserved. Recorded backend throttling/OOM/memory-max events were zero; connection/outbox backlogs were zero. Overlapping I/O stalls do not identify which workload caused the I/O. Cluster counters whose before/after interval includes seeding, with timing disabled, cannot establish checkpoint causation. No storage or PostgreSQL tuning was adopted.

Original standard18 rounds: min8.321/median10.8195/max14.410seconds. Sustained60: min8.871/median10.7055/max13.880seconds. Mature depths0/60/100/1000/2000 maxima10.122/12.452/17.115/12.548/12.766seconds. Matched support maxima10.155/12.131/14.311/13.835/14.421seconds. The extended diagnostic accumulated120000 samples and receipts over3581.124seconds; seed0 later crossing the100-observation analysis window is not a seeded mature1000 installation or six actual hours.

The Cloud environment has three CPUs, no enforceable Docker cgroup driver and VFS/overlay backing rather than qualified persistent ext4. It cannot qualify the required six-hour run. The existing current-source qualification runner and fail-closed preflight must run on an isolated executor with at least4 available CPUs, enforced cgroupv2, persistent ext4 with verified flush behavior, original container quotas, exact scanned images and a sufficient execution lease. The existing full matched protocol needs the documented20-hour reservation; the six-hour test alone needs preparation plus at least8-hour lease. No operator VM rebuild, Docker reinstall, production credentials or equipment access is required.

Before release: obtain controlled matched evidence identifying a correction, retain all failed experiments, then complete both independent combined500/1000/2500 profiles (360 measured rounds), all original18/60 rounds and the qualified six actual hours. Every designated round must be at most15seconds with complete unique receipts and samples. Current13-job CI results do not waive these additional gates. Do not issue an approved release or permanently enable production collectors while these gates are unresolved.

## SMS baseline62e0e19 retained diagnostic

Push1164/run51993891924 and PR1165/run51993897304 passed their original13jobs, including all18standard and60sustained rounds each. The push extended120-round diagnostic nevertheless retained round6 at15.968seconds (CPU10.417222seconds, fullI/Opressure4.562954seconds, maximumfsync397.509ms, maximumcommit375.111ms). Samples/receipts remained complete, with no backend throttle/memory events. Round12 performed the sameSQLcounts in9.099seconds. BlockingI/O was observed; PostgreSQL/storage/host causation and a supported correction remain unproven. Job success does not erase the miss.

The independently downloaded raw push performance artifact17939482241 has SHA256`a159819b0bcb4151aa4fb900f84b69905ac6fcbc4a6c906f908108b6dfb31b97`; PR artifact17932331272 has SHA256`86a681008337a79d1187be660d4a80a14f2fbd3bf280ae4f9b869686cbf6050e`. Both are linked in the preserved PR156 baseline report. The installed-node LibreQoS extension does not claim to remediate this monitoring/storage failure. No production authorization, speculative PostgreSQL setting, original-gate change or favorable unchanged rerun is introduced.
