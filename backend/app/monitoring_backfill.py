"""Bounded, operator-controlled repair of derived facts; never changes raw history."""

import argparse
import json
from sqlalchemy import values, column, BigInteger, JSON, DateTime, Text, update, select
from app.models.entities import TelemetrySample
from app.services.monitoring_projection import (
    payload,
    valid_expression,
    digest_expression,
)


def batch(db, *, after=0, limit=500, execute=False):
    if not 1 <= limit <= 500 or after < 0:
        raise ValueError("Bounded cursor required")
    statement = (
        select(TelemetrySample, valid_expression().label("valid"))
        .where(TelemetrySample.id > after)
        .order_by(TelemetrySample.id)
        .limit(limit)
        .execution_options(populate_existing=True)
    )
    if execute:
        statement = statement.with_for_update(skip_locked=True)
    rows = list(db.execute(statement))
    rebuilt = 0
    writes = []
    changed = []
    for sample, valid in rows:
        if execute and not valid:
            derived = payload(sample)
            if derived is not None:
                writes.append(
                    (sample.id, sample.sampled_at, derived, json.dumps(derived))
                )
                changed.append(sample)
                rebuilt += 1
    if writes:
        derived = values(
            column("id", BigInteger),
            column("at", DateTime(timezone=True)),
            column("projection", JSON),
            column("projection_original", Text),
            name="derived",
        ).data(writes)
        table = TelemetrySample.__table__
        db.execute(
            update(table)
            .where(table.c.id == derived.c.id)
            .values(
                alert_projection=derived.c.projection,
                alert_projection_at=derived.c.at,
                alert_projection_digest=digest_expression(
                    table.c.raw_data, derived.c.projection_original
                ),
            )
        )
        for sample in changed:
            db.expire(
                sample,
                ["alert_projection", "alert_projection_at", "alert_projection_digest"],
            )
    return {
        "scanned": len(rows),
        "rebuilt": rebuilt,
        "after": rows[-1][0].id if rows else after,
        "execute": execute,
        "raw_history_modified": False,
    }


if __name__ == "__main__":
    from app.core.database import SessionLocal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--after", type=int, default=0)
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Explicitly authorize one bounded database write transaction",
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        if db.get_bind().dialect.name != "postgresql":
            raise ValueError("PostgreSQL required")
        result = batch(db, after=args.after, limit=args.limit, execute=args.execute)
        if args.execute:
            db.commit()
        print(json.dumps(result))
