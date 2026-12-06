# Derived-fact backfill and supported upgrade preparation

No production operation is authorized by this guide. Use a disposable migrated database first.0038 adds nullable derived fields and a nonunique lookup index; it does not rewrite the historical37 migrations, remove raw observations or alter receipt uniqueness. Plan extra disk/WAL and a maintenance window before any separately authorized upgrade.

The existing installer still requires approved source/artifacts/signatures, private services, database backup, successful migrations and guarded health/recovery checks. Updated current-schema declarations use0038. Existing configuration, documents, keys and FCC snapshot backup/recovery remain mandatory.

The backfill is a private administrative CLI using existing protected database configuration. Never place a database password in shell arguments/history. In the approved backend runtime:

```sh
python -m app.monitoring_backfill --limit 500
# Only after separately authorizing the bounded write transaction:
python -m app.monitoring_backfill --limit 500 --execute
# Continue using the nonsecret numeric cursor returned as "after":
python -m app.monitoring_backfill --after APPROVED_RETURNED_CURSOR --limit 500 --execute
```

The first command is read-only. There is no unbounded default. Each executed batch locks at most500 rows, re-reads current state, applies the same validators, updates only derived fields and commits atomically. Failed transactions roll back the whole batch. Unsupported/malformed raw records remain on their original parsing path; they are not deleted or converted into healthy telemetry.

`SKIP LOCKED` avoids blocking another writer but a cursor can pass a locked row. Repeat passes from0 after active writers finish; do not interpret one end cursor as proof that every record is populated. Preserve all summaries and failed evidence. During a separately approved maintenance window, quiescing polling makes completion simpler. Do not remove locks or stop an actual production service during this milestone.

Fresh recognized observations receive derived facts in their own insertion transaction. Legacy data and invalidated versions still parse normally until backfilled or naturally outside the unchanged analysis window. Correctness remains intact during that period; optimized performance for an unbackfilled mature installation is **not** guaranteed. No automatic database rollback or silent restore over newer records is promised.

Use the existing upgrade and recovery guides. Confirm historical raw counts, unique receipts, alerts, source fingerprints, private health, documents/keys/FCC snapshots and reboot behavior after restoration. Physical off-site recovery requires independent operator acceptance.
