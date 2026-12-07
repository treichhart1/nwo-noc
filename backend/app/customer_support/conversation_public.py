"""No customer table access: restricted gateway calls capability-scoped functions."""

import secrets
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import text
from app.core.database import get_db
from app.signup import crypto, providers
from app.signup.public_app import app, execute
from .public import enabled, shared
from .contracts import Start, Verify, Message

COOKIE = "support_session"


def token_hash(request):
    value = request.cookies.get(COOKIE, "")
    if len(value) < 32 or len(value) > 100:
        raise HTTPException(401, "Support session unavailable; start again")
    return crypto.digest("support_session", value)


def guard(db, request, kind):
    enabled()
    shared.csrf_check(
        request.headers.get("origin"),
        request.cookies.get("signup_csrf"),
        request.headers.get("x-signup-csrf"),
    )
    shared.budget(db, request, kind)
    db.execute(text("SET LOCAL statement_timeout='1000ms'"))


def record(db, key):
    row = db.scalar(text("SELECT public.noc_support_session(:key)"), {"key": key})
    if not row:
        raise HTTPException(401, "Support session unavailable; start again")
    return row


def present(row):
    history = crypto.unseal(
        SimpleNamespace(wrapped_key=row["wrapped_key"]), row["pii_ciphertext"]
    )
    snapshot = row["snapshot"]
    try:
        fresh = (
            0
            <= (
                datetime.now(timezone.utc) - datetime.fromisoformat(snapshot["at"])
            ).total_seconds()
            <= 300
        )
    except (KeyError, ValueError, TypeError):
        fresh = False
    if not fresh:
        snapshot = {
            "evidence_status": "stale_or_unavailable",
            "known_outage": None,
            "maintenance": None,
        }
    return {
        "reference": row["id"],
        "verified": row["verified"],
        "state": row["state"],
        "pending": row["pending"],
        "ticket_reference": row["ticket_reference"],
        "history": history.get("history", []),
        "diagnostics": snapshot,
        "ai_mode": "approved_guidance_only",
        "accessible_alternative": "Contact the office for staff-assisted identity verification; support does not require SMS consent.",
    }


@app.post("/public/support/conversations")
def start(body: Start, request: Request, response: Response, db=Depends(get_db)):
    def write():
        guard(db, request, "support_start")
        if body.honeypot or not providers.turnstile(
            body.turnstile_token, body.request_key
        ):
            raise PermissionError()
        shared.budget(
            db, request, "support_start", contact_key=body.contact.strip().casefold()
        )
        token = secrets.token_urlsafe(32)
        key = crypto.digest("support_session", token)
        reference = str(uuid4())
        holder = SimpleNamespace()
        crypto.initialize(
            holder,
            {
                "identity": body.model_dump(
                    mode="json", exclude={"turnstile_token", "honeypot", "request_key"}
                ),
                "history": [],
            },
        )
        ok = db.scalar(
            text("SELECT public.noc_support_start(:id,:hash,:wrapped,:pii)"),
            {
                "id": reference,
                "hash": key,
                "wrapped": holder.wrapped_key,
                "pii": holder.pii_ciphertext,
            },
        )
        if not ok:
            raise HTTPException(503, "Support is temporarily busy; contact the office")
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=not (
                shared.settings.signup_public_test_mode and providers.isolated()
            ),
            samesite="strict",
            max_age=1800,
            path="/public/support",
        )
        return {
            "reference": reference,
            "verification": "pending",
            "message": "Contact the office for a code delivered through your registered contact after identity review. This response does not confirm an account exists.",
        }

    return execute(db, write)


@app.post("/public/support/verify")
def verify(body: Verify, request: Request, db=Depends(get_db)):
    def write():
        guard(db, request, "support_verify")
        key = token_hash(request)
        accepted = db.scalar(
            text("SELECT public.noc_support_verify(:key,:code)"),
            {"key": key, "code": crypto.digest("support_code", key + ":" + body.code)},
        )
        return {
            "verified": bool(accepted),
            "message": "Verification accepted."
            if accepted
            else "Verification was not accepted. Use staff-assisted verification or retry within the allowed attempts.",
        }

    return execute(db, write)


@app.get("/public/support/conversation")
def read(request: Request, db=Depends(get_db)):
    def run():
        enabled()
        shared.budget(db, request, "support_read")
        return present(record(db, token_hash(request)))

    return execute(db, run)


@app.post("/public/support/messages")
def message(body: Message, request: Request, db=Depends(get_db)):
    def write():
        guard(db, request, "support_chat")
        key = token_hash(request)
        row = record(db, key)
        sealed = crypto.seal(
            SimpleNamespace(wrapped_key=row["wrapped_key"]),
            body.model_dump(mode="json"),
        )
        result = db.scalar(
            text("SELECT public.noc_support_message(:key,:request,:cipher,:digest)"),
            {
                "key": key,
                "request": str(body.request_key),
                "cipher": sealed,
                "digest": crypto.digest(
                    "support_message",
                    json.dumps(body.model_dump(mode="json"), sort_keys=True),
                ),
            },
        )
        return {
            "status": result,
            "message": "Your request is retained for processing."
            if result == "accepted"
            else "Support request not accepted; retry later or contact the office.",
        }

    return execute(db, write)


@app.post("/public/support/request-code")
def request_code(request: Request, db=Depends(get_db)):
    def write():
        guard(db, request, "support_verify")
        db.scalar(
            text("SELECT public.noc_support_request_code(:key,:request)"),
            {"key": token_hash(request), "request": str(uuid4())},
        )
        return {
            "message": "If the registered details can be verified and delivery is authorized, a code will be sent to the registered contact. You may use staff-assisted verification instead.",
            "resend_after_seconds": 60,
        }

    return execute(db, write)


@app.post("/public/support/sms-handoff")
def sms_handoff(request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"

    def write():
        guard(db, request, "support_verify")
        code = secrets.token_hex(8).upper()
        ok = db.scalar(
            text("SELECT public.noc_support_handoff(:key,:request,:hash)"),
            {
                "key": token_hash(request),
                "request": str(uuid4()),
                "hash": crypto.digest("support_handoff", code),
            },
        )
        if not ok:
            raise HTTPException(
                409, "Verified active session and resend cooldown required"
            )
        return {
            "code": code,
            "expires_in_seconds": 180,
            "instructions": "From your currently registered telephone only, text LINK followed by this one-use code to the separately approved support number. Never share the code.",
        }

    return execute(db, write)
