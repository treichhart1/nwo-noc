"""Explicit, bounded support configuration. No settings imply live approval."""

from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.customers.contracts import e164
from datetime import date


class ServiceHours(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int = Field(default=8, ge=0, le=23)
    end: int = Field(default=17, ge=1, le=24)

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError(
                "Hours must be ordered; overnight shifts require separate days"
            )
        return self


class SupportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enabled: bool = False
    emergency_disabled: bool = True
    provider: Literal["twilio", "telnyx"] = "twilio"
    numbers: dict[Literal["twilio", "telnyx"], str] = Field(
        default_factory=dict, max_length=2
    )
    automatic_verification: bool = False
    email_provider: Literal["sendgrid", "smtp"] = "sendgrid"
    sms_replies: bool = False
    email_replies: bool = False
    ai_enabled: bool = False
    ai_provider: Literal["disabled", "local_ollama", "openai"] = "disabled"
    ai_model: str = Field(
        default="operator-provisioned-model",
        min_length=1,
        max_length=100,
        pattern=r"^[a-zA-Z0-9._:/-]+$",
    )
    ai_daily_calls: int = Field(default=100, ge=0, le=1000)
    ai_cost_per_call_microunits: int | None = Field(default=None, ge=1, le=1000000)
    ai_daily_budget_microunits: int = Field(default=0, ge=0, le=100000000)
    per_customer_daily_messages: int = Field(default=20, ge=1, le=50)
    global_hourly_messages: int = Field(default=100, ge=1, le=200)
    daily_messages: int = Field(default=500, ge=1, le=1000)
    monthly_messages: int = Field(default=5000, ge=1, le=30000)
    timezone: str = Field(default="America/New_York", max_length=80)
    business_start_hour: int = Field(default=8, ge=0, le=23)
    business_end_hour: int = Field(default=17, ge=1, le=24)
    after_hours: Literal["approved_guidance", "human_review"] = "human_review"
    schedule_enabled: bool = False
    after_hours_incident_review: bool = False
    weekly_hours: dict[Literal["0", "1", "2", "3", "4", "5", "6"], ServiceHours] = (
        Field(default_factory=lambda: {str(i): ServiceHours() for i in range(5)})
    )
    holidays: list[date] = Field(default_factory=list, max_length=100)
    after_hours_message: str = Field(
        default="Your request is retained for staff review. No response time is promised.",
        min_length=10,
        max_length=320,
    )
    emergency_instructions: str = Field(
        default="For an immediate safety emergency, contact the appropriate emergency service. Support cannot dispatch emergency services.",
        min_length=10,
        max_length=320,
    )
    overdue_hours: int = Field(default=24, ge=1, le=168)
    support_contact: str = Field(
        default="Contact the office through your established support channel.",
        max_length=160,
    )

    @model_validator(mode="after")
    def valid(self):
        from .natural import approved_text

        approved_text(self.after_hours_message)
        approved_text(self.emergency_instructions)
        if any(not e164(n) for n in self.numbers.values()):
            raise ValueError("Support numbers must be E.164")
        if self.business_start_hour >= self.business_end_hour:
            raise ValueError("Business hours must be ordered")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("IANA time zone required") from None
        if self.enabled and self.provider not in self.numbers:
            raise ValueError("Selected provider requires a dedicated number")
        if "\n" in self.support_contact or any(
            x in self.support_contact for x in ["http:", "<", ">"]
        ):
            raise ValueError("Plain approved business contact required")
        return self
