from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Topic = Literal[
    "No internet",
    "Slow speeds",
    "Connection keeps dropping",
    "Wi-Fi problems",
    "Router troubleshooting",
    "Customer radio connectivity",
    "Known outage",
    "Scheduled maintenance",
    "Billing",
]


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_key: UUID
    account_reference: str = Field(min_length=1, max_length=120)
    contact: str = Field(min_length=3, max_length=255)
    contact_method: Literal["registered_phone", "registered_email"]
    turnstile_token: str = Field(min_length=1, max_length=2048)
    honeypot: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def normalize_contact(self):
        import re

        if self.contact_method == "registered_phone":
            digits = re.sub(r"[^0-9]", "", self.contact)
            if len(digits) == 11 and digits.startswith("1"):
                digits = digits[1:]
            if len(digits) != 10:
                raise ValueError("Use a registered US phone or email")
            self.contact = digits
        else:
            self.contact = self.contact.casefold()
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.contact):
                raise ValueError("Use a registered email")
        return self


class Verify(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^\d{6}$")


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_key: UUID
    topic: Topic
    text: str = Field(min_length=1, max_length=1000)
    answer: Literal[
        "not_answered",
        "all_devices",
        "one_device",
        "wired_affected",
        "wired_ok",
        "lights_checked",
        "unresolved",
        "resolved",
    ] = "not_answered"
    human: bool = False
    confirm_ticket: bool = False
    ticket_feedback: Literal["none", "confirmed", "unresolved"] = "none"
    satisfaction: int | None = Field(default=None, ge=1, le=5)

    @model_validator(mode="after")
    def feedback_scope(self):
        if self.satisfaction is not None and self.ticket_feedback != "confirmed":
            raise ValueError(
                "Optional satisfaction requires explicit resolution confirmation"
            )
        if self.confirm_ticket and self.ticket_feedback != "none":
            raise ValueError("Review one ticket action per message")
        return self

    def fingerprint_payload(self):
        value = self.model_dump(mode="json")
        if self.ticket_feedback == "none" and self.satisfaction is None:
            # Exact pre-0042 identity for safe replay of an old queued web request.
            value.pop("ticket_feedback")
            value.pop("satisfaction")
        return value
