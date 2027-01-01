"""Explicit, bounded support configuration. No settings imply live approval."""

from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.customers.contracts import e164
from datetime import date, datetime
from uuid import UUID
from typing import Annotated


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


class PhoneRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["twilio", "telnyx"]
    number: str = Field(max_length=20)
    purpose: Literal["support", "sales", "emergency"] = "support"
    enabled: bool = False
    staff_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(default_factory=list, max_length=100)
    # Internal compatibility projection only; never accepted in stored route rules.
    legacy_staff_access: bool = False

    @model_validator(mode="after")
    def valid(self):
        if not e164(self.number) or any(type(i) is not int or i < 1 for i in self.staff_ids):
            raise ValueError("Valid business number and staff IDs required")
        if len(set(self.staff_ids)) != len(self.staff_ids):
            raise ValueError("Duplicate staff IDs")
        return self


class OnCallShift(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    staff_id: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    level: int = Field(default=1, ge=1, le=3)
    number: str | None = None

    @model_validator(mode="after")
    def valid(self):
        if not self.starts_at.tzinfo or not self.ends_at.tzinfo or not 0 < (self.ends_at-self.starts_at).total_seconds() <= 2678400:
            raise ValueError("Timezone-aware ordered shift of at most31days required")
        if self.number is not None and not e164(self.number):raise ValueError("Valid business number required")
        return self


class RegistrationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    id: UUID
    provider: Literal["twilio","telnyx"]
    number: str
    scheme: Literal["a2p_10dlc","toll_free","short_code","other_reviewed"]
    status: Literal["draft","submitted","pending","approved","rejected","suspended","withdrawn"]
    brand_reference: str = Field(default="",max_length=100,pattern=r"^[A-Za-z0-9_.:/ -]*$")
    campaign_reference: str = Field(default="",max_length=100,pattern=r"^[A-Za-z0-9_.:/ -]*$")
    evidence_reference: str = Field(min_length=3,max_length=160,pattern=r"^[A-Za-z0-9_.:/ -]+$")
    observed_at: datetime

    @model_validator(mode="after")
    def valid(self):
        if not e164(self.number) or not self.observed_at.tzinfo:raise ValueError("Valid number and timezone-aware observation required")
        return self


class PriorityRule(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    customer_id:int=Field(gt=0)
    category:Literal["vip","business"]
    reference:str=Field(min_length=3,max_length=160,pattern=r"^[A-Za-z0-9_.:/ -]+$")
    expires_at:datetime

    @model_validator(mode="after")
    def valid(self):
        if not self.expires_at.tzinfo:raise ValueError("Timezone-aware review expiry required")
        return self


class OutageMode(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:UUID
    plan_id:int=Field(gt=0)
    service_ids:list[int]=Field(default_factory=list,max_length=2500)
    expires_at:datetime
    enabled:bool=False

    @model_validator(mode='after')
    def valid(self):
        if not self.expires_at.tzinfo or len(set(self.service_ids))!=len(self.service_ids) or any(i<1 for i in self.service_ids):raise ValueError('Aware expiry and unique canonical services required')
        return self


class SupportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enabled: bool = False
    emergency_disabled: bool = True
    provider: Literal["twilio", "telnyx"] = "twilio"
    numbers: dict[Literal["twilio", "telnyx"], str] = Field(
        default_factory=dict, max_length=2
    )
    phone_routes: list[PhoneRoute] = Field(default_factory=list, max_length=20)
    outage_modes:list[OutageMode]=Field(default_factory=list,max_length=20)
    on_call_enabled: bool = False
    on_call_auto_slack: bool = False
    on_call_ack_minutes: int = Field(default=15,ge=1,le=240)
    on_call_escalation_minutes: int = Field(default=30,ge=2,le=480)
    priority_ack_minutes: int = Field(default=5,ge=1,le=240)
    on_call_shifts: list[OnCallShift] = Field(default_factory=list,max_length=100)
    registration_records: list[RegistrationRecord] = Field(default_factory=list,max_length=200)
    priority_rules: list[PriorityRule] = Field(default_factory=list,max_length=200)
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
        if self.on_call_escalation_minutes <= self.on_call_ack_minutes or self.priority_ack_minutes > self.on_call_ack_minutes:
            raise ValueError("Escalation must follow acknowledgement deadline; priority deadline cannot be later")
        if len({r.id for r in self.registration_records}) != len(self.registration_records) or len({r.id for r in self.on_call_shifts}) != len(self.on_call_shifts):
            raise ValueError("Duplicate review or shift identifier")
        for index,shift in enumerate(self.on_call_shifts):
            for other in self.on_call_shifts[index+1:]:
                if shift.level==other.level and (shift.number==other.number or shift.number is None or other.number is None) and max(shift.starts_at,other.starts_at)<min(shift.ends_at,other.ends_at):
                    raise ValueError("Ambiguous overlapping on-call shifts")
        if len({r.customer_id for r in self.priority_rules})!=len(self.priority_rules):raise ValueError("Duplicate priority policy")
        if any(r.legacy_staff_access for r in self.phone_routes):
            raise ValueError("Explicit number routes require individual staff grants")
        if len({r.number for r in self.phone_routes}) != len(self.phone_routes):
            raise ValueError("A business number may have only one provider route")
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
