# Concurrent support investigation — retained failures, NO-GO

The strict workload,15-second maximum,18 standard/60 sustained rounds,CPU/RAM limits,20 synthetic support peers,10-second inbound interval,200/hour ceiling,30-minute verification lifetime and all database/filesystem durability settings remain unchanged. No production support limit was raised.

## Executed evidence before the final diagnostic correction

| Workflow | Standard maximum | Sustained maximum | Slow sustained rounds | Disposition |
|---|---:|---:|---|---|
|1025 push|10.628s|14.789s|0|Strict pass; later long support fixture failed|
|1026 PR|11.773s|17.833s|32,43,44,46|FAIL,60000 samples/receipts intact|
|1028 PR|8.726s|9.868s|0|Strict pass; separate legacy auth fixture failed|
|1030 PR|8.604s|10.234s|0|All13 jobs passed at70cafeb|
|1031 push|10.897s|17.827s|48|FAIL,60000 samples/receipts intact|
|1032 PR|8.381s|10.389s|0|All13 jobs passed at1effe82|

Earlier1018/1020/1022 and baseline1023 mature19.428s/extended18.349s remain retained in the parent reports. Passing runs do not erase failures or establish qualified six-hour acceptance.

In1026 round32,elapsed17.833s versus adjacent31=13.549s,process CPU11.018s versus10.946s,SELECT count5834 unchanged,maximum file/directory fsync1283.55ms and commit922.38ms,host I/O-full pressure delta6.703s. No OOM,connection leak,duplicate receipt or backlog was observed.1031 round48=17.827s,CPU12.056s,fsync502.39ms,commit533.77ms,I/O-full delta5.411s. These are measured correlations with durable-storage stalls,not proof that every cause is identified or resolved. Inclusive overlapping thread timings must not be added as wall time. Native CPU and runner differences are recorded,not grounds to waive the gate.

## Reproduced long-fixture defect

1025's mature support-enabled diagnostic lasted2507.639seconds:246 inbound records,200 simulated attempts,46 correctly suppressed deliveries,zero worker exceptions. Its integrity gate failed. The unmodified original fixture deliberately has a200/hour ceiling and30-minute verification window; continuous background traffic during40minutes of untimed history preparation cannot be represented as a fully verified submission workload. Native security enforcement behaved correctly.

The corrected mature comparison uses five independent support databases,one per depth0/60/100/1000/2000. A bounded stdin/stdout controller handshake starts the original isolated20-peer support fixture **after** seed/backfill/ANALYZE and **before** that profile's six timed monitoring rounds. It stops the fixture and retains all outcome/attempt/CPU/RSS evidence before the next independent depth is seeded. No Docker socket or controller privileges enter the poller. No session expiry,consent,frequency,provider spending or worker resource limit is extended or bypassed.

Every profile must prove all inbound outcomes are `message_retained`,all submissions simulated,all attempts/inbound records equal requests,no errors and balanced connections. Missing frames,expired verification,suppression,incomplete measurements and changed source/images/resources fail closed. All five fresh support databases remain in the disposable PostgreSQL volume until final cleanup. Timing excludes setup for both control and enabled experiments. This does not establish operational throughput above the existing safety limits.

The original strict18/60 commands are unchanged. Additional mature and120-round diagnostics now execute even after a required gate fails,so evidence is not lost; the job and RF release dependency remain failed. GUI assembly may publish actual evidence after a performance failure,while installation release packaging remains blocked. No approval requirement is bypassed.

## Final evidence

The exact final-source push/PR ledger records complete strict,mature control/enabled and120-round outputs,all failures,integrity counts,resource profiles and artifact links. Sequential paired trials share source,image,resource,durability and retained-depth contracts but are not randomized causal proof. The qualified six-hour requirement remains BLOCKED and production remains NO-GO.

## Executed local controller validation

Seven focused protocol/comparison/fingerprint checks passed. A separate actual-container wiring diagnostic used the rebuilt backend,real disposable PostgreSQL,original resource limits and one1000-device depth0 profile:6000samples/unique receipts,9verified retained support inputs,9simulated submissions,0errors,0connections checked out after final read,maximum support RSS135696KiB. Actual six round durations were14.209,13.488,15.625,14.789,14.536,14.633seconds. The15.625-second observation is retained,not discarded. This was a wiring diagnostic,not standard18/sustained60 or full mature acceptance. The five-depth controller correctly returned incomplete-profile failure for the intentional one-profile probe. Full raw local evidence is retained separately and final CI must execute all five real depths.

The current backend static audit retained77reviewed findings,0new/unreviewed and0HIGH findings; no security allowlist changed. Original production frequency/session limits remain unchanged. Actual final push/PR may still fail strict performance; no no-op retry or favorable-run selection is authorized by this correction.
