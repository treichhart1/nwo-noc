# Retained strict monitoring failures — NO-GO

These are executed results, not an attribution of unexplained failures to runners. The original monitoring implementation, thresholds, resources, sample/receipt assertions and durability remain unchanged. The qualified NOC-140A six-hour blocker is also still open.

PR1018/run47926248184, source342163ee2adc4e94dd045b60d9e0c542f8de97ea, job147002268795:

- Standard18rounds: min9.656s, median10.760s, max11.203s: PASS.
- Sustained60rounds: min9.752s, median12.134s, max17.015s: FAIL. Slow rounds57/59/60:15.509/15.812/17.015s.
- All60,000monitoring samples and unique receipts preserved. Support175requests/inbound records/attempts/simulated results,0errors,135540KiB peak RSS and0checked-out connections after final read: PASS for that bounded fixture, not live capacity.
- EPYC7763 monitoring process CPU rose11.641s in round1 to19.366s in round60. History-vector calls rose2000 to61000 as the unchanged analysis window filled. Slow rounds reported no cgroup CPU throttling or OOM events. CPU/GC/history observations are retained in PERFORMANCE-HISTORY.json; they do not by themselves prove which computation accounts for all growth.

PR1020/run47926858152, sourceb57c33d9dccdb2ddd0a70def18b4ce2fa05b4397, job147004413146:

- Standard18rounds: min8.718s, median9.547s, max12.340s: PASS.
- Sustained60rounds: min8.127s, median10.800s, max17.744s: FAIL. Slow rounds5/28:15.453/17.744s.
- Support176requests/inbound records/attempts/simulated results,0errors,135680KiB peak RSS and0checked-out connections after read.
- EPYC9V74 slow rounds consumed9.985/11.197CPU seconds. Host full I/O pressure increased5.137/5.891seconds during those rounds; cumulative3000fsync call timings were16.607/19.918seconds across concurrent threads, versus3.491seconds in round1. Commit timings also increased. Inclusive concurrent timings must not be summed as wall time. These measurements support storage waiting in those specific slow rounds, not a blanket hardware excuse or threshold waiver.

The parent1009 artifact used an Intel Xeon6975P-C and passed60rounds with max9.660s; this is not a controlled same-host comparison. Candidate fresh-state sampling without support and standard rounds with support do not establish mature-history equivalence. Neither support backlog nor OOM was observed in these failures, but support causality has not been excluded by a matched retained-history control. The failures remain acceptance blockers even if a later host runs faster.

Required next evidence: controlled baseline/candidate and with/without support comparisons on matching retained-history, CPU and durable-storage conditions; isolate historical computation and I/O latency without deleting samples, changing locks/fsync, raising resources or relaxing15seconds. Do not certify performance from favorable reruns. Final source workflow outcomes and all later measurements are recorded separately in the PR ledger and retained CI artifacts.
