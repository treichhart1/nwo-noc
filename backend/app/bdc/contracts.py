from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator


class Closed(BaseModel):
    model_config = ConfigDict(
        extra="forbid", hide_input_in_errors=True, allow_inf_nan=False
    )


class Change(Closed):
    operation_key: UUID
    reason: str = Field(min_length=10, max_length=500)


class CompanyInput(Change):
    name: str = Field(min_length=2, max_length=120)
    brand: str = Field(min_length=2, max_length=120)
    frn: str = Field(pattern=r"^\d{10}$")
    provider_id: str = Field(pattern=r"^\d{6}$")
    contact_name: str = Field(min_length=2, max_length=120)
    contact_email: EmailStr
    officer: str = Field(min_length=2, max_length=120)
    engineer: str = Field(min_length=2, max_length=120)
    engineer_qualification: Literal[
        "corporate_engineering_officer",
        "degree_and_seven_years",
        "specialized_training_and_ten_years",
        "pending_review",
    ]


class FabricInput(Change):
    version: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")
    as_of: date
    license_reference: str = Field(min_length=8, max_length=160)
    source_reference: str = Field(min_length=8, max_length=500)
    retention_until: date
    counties: list[str] = Field(min_length=1, max_length=100)
    synthetic: bool = Field(False, strict=True)
    authorized: bool = Field(False, strict=True)
    exports_authorized: bool = Field(False, strict=True)
    content: str = Field(min_length=1, max_length=2000000)
    encoding: Literal["csv", "zip_base64"] = "csv"
    columns: dict[str, str] = Field(min_length=6, max_length=12)
    preview_digest: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")

    @field_validator("counties")
    @classmethod
    def counties_valid(cls, v):
        import re

        if len(v) != len(set(v)) or any(not re.fullmatch(r"\d{5}", c) for c in v):
            raise ValueError("Explicit unique county GEOIDs required")
        return v


class PeriodInput(Change):
    as_of: date
    format: Literal["locations", "polygons"]
    company_id: int = Field(gt=0)
    fabric_id: int = Field(gt=0)
    previous_id: int | None = Field(None, gt=0)


class PeriodChange(Change):
    expected_revision: int = Field(gt=0)


class Review(PeriodChange):
    current_sources_reviewed: bool = False
    reference: str = Field(min_length=10, max_length=500)
    fabric_period_verified: bool = False
    subscription_scope: Literal["legacy_200kbps", "mass_market_broadband_2026"]
    change_explanation: str = Field("", max_length=2000)
    adjustment_date: date | None = None
    adjustment_notice: str | None = Field(None, max_length=500)


class Candidate(Closed):
    fabric_id: int = Field(gt=0)
    service_id: int | None = Field(None, gt=0)
    address: str = Field(min_length=2, max_length=500)
    unit: str = Field("", max_length=80)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)


class MatchInput(Change):
    fabric_id: int = Field(gt=0)
    service_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    candidate_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    address: str = Field(min_length=2, max_length=500)
    unit: str = Field("", max_length=80)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    confidence: Literal["address_and_unit", "geographic_candidate", "manual_verified"]
    explicit_identity_review: bool = False


class Evidence(Closed):
    method: Literal[
        "field_verified",
        "existing_connection",
        "reviewed_propagation",
        "constructed_fiber",
    ]
    site_id: int | None = Field(None, gt=0)
    sector_id: int | None = Field(None, gt=0)
    fiber_link_id: int | None = Field(None, gt=0)
    fiber_edge_id: int | None = Field(None, gt=0)
    planning_job_id: int | None = Field(None, gt=0)
    document_ids: list[int] = Field(default_factory=list, max_length=20)
    source_reference: str = Field(min_length=10, max_length=500)
    observed_on: date
    operational_as_of: date
    facilities_based: bool
    arrangement: Literal[
        "facilities_based_fixed", "cellular_resale", "mobile", "unknown"
    ]
    standard_installation: bool
    installation_business_days: int = Field(ge=0, le=365)
    network_extension_required: bool
    capacity_mbps: float = Field(ge=0, le=1000000)
    route_feet: float | None = Field(None, ge=0)
    drop_feet: float | None = Field(None, ge=0)


class Claim(PeriodChange):
    location_id: str | None = Field(None, pattern=r"^1\d{9}$")
    technology: int
    down: int = Field(ge=0, le=1000000)
    up: int = Field(ge=0, le=1000000)
    low_latency: Literal[0, 1]
    category: Literal["B", "R", "X"]
    geometry: dict | None = None
    evidence: Evidence


class SubscriberInput(PeriodChange):
    csv_text: str = Field(min_length=1, max_length=1800000)
    source_reference: str = Field(min_length=10, max_length=160)
    snapshot_complete: bool
    preview_digest: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")


class SupportInput(PeriodChange):
    technology: int
    methodology: str = Field(min_length=20, max_length=4000)
    explanation: str = Field(min_length=20, max_length=4000)
    source_reference: str = Field(min_length=10, max_length=500)
    maximum_route_feet: float | None = Field(None, ge=0)
    files: dict[str, str] = Field(default_factory=dict, max_length=5)
    document_ids: list[int] = Field(min_length=1, max_length=20)


class ChallengeInput(Change):
    external_reference: str = Field(min_length=3, max_length=120)
    kind: Literal["availability", "fabric"]
    location_id: int | None = Field(None, gt=0)
    confirmed_notification: date | None = None
    rule_verified: bool = False
    rule_reference: str = Field(min_length=10, max_length=500)
    manual_deadline: date | None = None
    notes: str = Field(min_length=10, max_length=4000)
    document_ids: list[int] = Field(default_factory=list, max_length=20)
    work_order_id: int | None = Field(None, gt=0)


class ChallengeUpdate(Change):
    expected_revision: int = Field(gt=0)
    state: Literal[
        "open", "investigating", "response_prepared", "resolved", "withdrawn"
    ]
    notes: str = Field(min_length=10, max_length=4000)


class TractsInput(Change):
    source_reference: str = Field(min_length=10, max_length=500)
    csv_text: str = Field(min_length=1, max_length=1000000)
    synthetic: bool = Field(False, strict=True)


class ExternalStatus(Change):
    action: Literal[
        "submission_confirmation", "fcc_validation", "revision_needed", "reminder_draft"
    ]
    reference: str = Field(min_length=10, max_length=500)
    reminder_days: Literal[90, 60, 30, 14, 7, 1] | None = None


class ValidateFile(Closed):
    format: Literal["locations", "polygons", "subscriptions"]
    content: str = Field(min_length=1, max_length=1800000)


class ExportInput(Change):
    snapshot_id: int = Field(gt=0)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    official: bool = Field(False, strict=True)
    privacy_reviewed: bool = Field(False, strict=True)
