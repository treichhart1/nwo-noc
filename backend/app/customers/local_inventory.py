"""Operator-reviewed local export upsert; no provider connection or fixture bypass.

Uses the existing canonical contract, synchronization lock, consent preservation
and history. Missing records are retained; native cursors are not advanced.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from sqlalchemy import select
from app.customers.providers import parse, ProviderFailure
from app.customers.sync import synchronize
from app.models.entities import AuditLog, User


def import_snapshot(db, raw, *, administrator, approved_sha256=None):
    if len(raw) > 4_000_000 or db.get_bind().dialect.name != "postgresql":
        raise ValueError("Bounded local PostgreSQL snapshot required")
    from sqlalchemy import text
    db.execute(text("SET LOCAL statement_timeout='5000ms'"))
    actor = db.scalar(select(User).where(User.username == administrator, User.role == "admin", User.is_active.is_(True)))
    if not actor:
        raise PermissionError("Existing active administrator required")
    digest = hashlib.sha256(raw).hexdigest()
    if approved_sha256 is not None and approved_sha256 != digest:
        raise ValueError("Snapshot changed after review")
    batch = parse(json.loads(raw))
    if batch.mode != "full" or not batch.complete or batch.packages or any(r.deleted for r in batch.accounts + batch.services):
        raise ValueError("Complete submitted inventory, no deletions or package publication")
    if not 0 <= (datetime.now(timezone.utc)-batch.as_of).total_seconds() <= 86400:
        raise ValueError("Reviewed export observation must be within24hours; do not fabricate timestamps")
    if any(r.model_fields_set & {"package_id", "monthly_recurring", "currency", "revenue_basis"} for r in batch.services):
        raise ValueError("Financial package/revenue updates are outside monitoring inventory import")
    # Same canonical lock used by native/export reconciliation. Dry runs also
    # acquire it and perform real conflict checks before rolling back.
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(950001)")):
        raise ProviderFailure("overlap_skipped")
    existing = db.scalar(select(AuditLog.id).where(AuditLog.action == "customer.operator_inventory",
        AuditLog.details['source_sha256'].as_string() == digest).limit(1))
    if existing:
        db.rollback()
        return {"status": "already_applied", "source_sha256": digest, "provider_connected": False}
    class Snapshot:
        def fetch(self, *, cursor=None): return batch
    result = synchronize(db, Snapshot(), user_id=actor.id, operator_upsert=True)
    if result['status'] == 'failed':
        db.rollback()
        raise ProviderFailure(result['error_code'])
    if approved_sha256:
        db.add(AuditLog(user_id=actor.id, action="customer.operator_inventory", entity_type="customer_data", entity_id="powercode",
                        details={"source_sha256": digest, "accounts": len(batch.accounts), "services": len(batch.services),
                                 "provider_connected": False, "omissions_deleted": False}))
        db.commit()
    else:
        db.rollback()
    return {"status": "committed" if approved_sha256 else "preview", "source_sha256": digest,
            "accounts": len(batch.accounts), "services": len(batch.services), "omissions_deleted": False,
            "provider_connected": False, "mapping_review_required": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--administrator", required=True)
    p.add_argument("--approve-sha256")
    args = p.parse_args()
    from app.core.database import SessionLocal
    raw = sys.stdin.buffer.read(4_000_001)
    with SessionLocal() as db:
        result = import_snapshot(db, raw, administrator=args.administrator, approved_sha256=args.approve_sha256)
    print(json.dumps(result))


if __name__ == "__main__":
    try: main()
    except Exception:
        print('{"status":"rejected","reason":"invalid_inventory_authorization_or_conflict","provider_connected":false}')
        raise SystemExit(1)
