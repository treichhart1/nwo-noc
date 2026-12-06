"""Operator access to the customer support queue."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from app.core.database import get_db
from app.customers.routes import customer_operator
from app.signup.crypto import unseal

router = APIRouter(
    prefix="/api/customer-support",
    dependencies=[Depends(customer_operator)],
)


@router.get("/tickets")
def tickets(offset: int = Query(0, ge=0, le=10000), db=Depends(get_db)):
    rows = db.execute(text("""
        SELECT reference, created_at, wrapped_key, pii_ciphertext
        FROM customer_support_tickets WHERE closed_at IS NULL
        ORDER BY created_at DESC, reference LIMIT 51 OFFSET :offset
    """), {"offset": offset}).all()
    try:
        items = [
            {"reference": row.reference, "created_at": row.created_at, **unseal(row, row.pii_ciphertext)}
            for row in rows[:50]
        ]
    except (ValueError, OSError):
        raise HTTPException(503, "Ticket records cannot be unlocked.") from None
    return {"items": items, "next_offset": offset + 50 if len(rows) > 50 else None}


@router.post("/tickets/{reference}/close")
def close(reference: str, db=Depends(get_db)):
    closed = db.scalar(text("""
        UPDATE customer_support_tickets SET closed_at = COALESCE(closed_at, now())
        WHERE reference = :ref RETURNING closed_at
    """), {"ref": reference})
    if closed is None:
        raise HTTPException(404, "Ticket not found")
    db.commit()
    return {"closed_at": closed}
