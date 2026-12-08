"""Customer trouble-ticket intake on the restricted public gateway."""

import json
import re
from types import SimpleNamespace
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import text

from app.core.config import settings
from app.core.database import get_db
from app.signup import crypto, providers, public_service as shared
from app.signup.public_app import app, execute


class TicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    submission_key: UUID
    phone: Annotated[str, StringConstraints(pattern=r"^\+?[0-9(). -]{7,25}$")]
    address: str = Field(min_length=4, max_length=300)
    issue: Literal["No internet", "Slow speeds", "Connection keeps dropping", "Other"]
    troubleshooting: Literal["skipped", "attempted"]
    notes: str = Field(default="", max_length=1000)
    turnstile_token: str = Field(min_length=1, max_length=2048)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        digits = re.sub(r"[^0-9]", "", value)
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        if len(digits) != 10:
            raise ValueError("Enter a 10-digit callback number")
        return digits


def enabled():
    shared.enabled()
    if not settings.customer_support_enabled:
        raise HTTPException(
            503, "Online support is unavailable. Please call the office."
        )


@app.get("/public/support/config")
def config(request: Request, response: Response, db=Depends(get_db)):
    def read():
        enabled()
        shared.budget(db, request, "support_config")
        token = shared.csrf_issue()
        fixture = settings.signup_public_test_mode and providers.isolated()
        response.set_cookie(
            "signup_csrf",
            token,
            httponly=True,
            secure=not fixture,
            samesite="strict",
            max_age=900,
            path="/",
        )
        return {
            "public_options": db.scalar(text('SELECT public.noc_support_public_options()')),
            "csrf_token": token,
            "site_key": settings.signup_turnstile_site_key
            if settings.signup_turnstile_mode == "turnstile"
            else None,
            "fixture_mode": fixture,
        }

    return execute(db, read)


@app.post("/public/support/tickets")
def submit(body: TicketInput, request: Request, db=Depends(get_db)):
    def write():
        enabled()
        shared.csrf_check(
            request.headers.get("origin"),
            request.cookies.get("signup_csrf"),
            request.headers.get("x-signup-csrf"),
        )
        shared.budget(db, request, "support_submit")
        if not providers.turnstile(body.turnstile_token, body.submission_key):
            raise PermissionError()
        shared.budget(db, request, "support_submit", contact_key=body.phone)
        payload = body.model_dump(exclude={"turnstile_token", "submission_key"})
        digest = crypto.digest(
            "support_submission", json.dumps(payload, sort_keys=True)
        )
        record = SimpleNamespace()
        crypto.initialize(record, payload)
        db.execute(text("SET LOCAL statement_timeout='5000ms'"))
        reference = db.scalar(
            text("SELECT public.noc_support_submit(:key,:digest,:ref,:wrapped,:pii)"),
            {
                "key": str(body.submission_key),
                "digest": digest,
                "ref": "NWO-" + uuid4().hex[:16].upper(),
                "wrapped": record.wrapped_key,
                "pii": record.pii_ciphertext,
            },
        )
        if reference is None:
            raise HTTPException(409, "This submission reference was already used.")
        return {"reference": reference}

    return execute(db, write)


from . import (
    conversation_public as _conversation_public,
)  # capability-scoped endpoints only
