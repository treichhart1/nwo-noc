# Bounded preparation and execution

The latest external report starts round1 at approximately1688s after~14min seeding and~14min projection backfill. The old single1800s attach deadline therefore leaves only112s for six rounds, all integrity checks and serialization. Three verified rounds and an interrupted fourth are not a six-round baseline or evidence of a15s monitoring failure.

The monitor-only storage diagnostic now has two non-sliding budgets:1800s preparation, then the original1800s execution/integrity/serialization budget. The total possible attach bound is3600s, a documented phase-accounting correction supported by the reported preparation timing—not an unchanged total timeout. A same-host monotonic first-round marker changes phase once; later rounds/heartbeats cannot reset it. Late or invalid markers cannot revive expired preparation. The15s target, six rounds, one million retained samples/receipts,3000fsyncs/round and original CPU/RAM/thread/pool/durability limits remain unchanged.

Tests model the1688s boundary, expiry, repeated events, partial/oversized/nonobject JSON and interrupted-process retention. The actual external round values are not supplied and remain unknown. No monitoring speedup is claimed from this controller correction. Production PG settings and rejected B/C/D profiles are unchanged.

The single baseline still requires reviewed existing inputs, preflight, smoke and separate operator execution. Do not start an eight-trial matrix. Its dormant full-protocol reservation guard is corrected to9hours for eight bounded monitor-only trials and65minutes remaining before any individual trial; combined controls retain their20-hour protocol/125-minute guard. This prevents an old35-minute guard from starting a potentially60-minute trial. It does not authorize running that matrix or replace the360-round/six-hour qualification program.

Interrupted progress, protected stderr, container/resource observations and deadline-phase metadata remain retained; no timeout grants a passing result.
