from sqlalchemy import (
    Column as C,
    Integer as I,
    String as S,
    Text,
    Date,
    DateTime as DT,
    JSON,
    Boolean as B,
    Float as F,
    ForeignKey as FK,
    UniqueConstraint as U,
    Index,
    CheckConstraint as CK,
)
from app.core.database import Base
from app.field.models import now


class Company(Base):
    __tablename__ = "bdc_companies"
    id = C(I, primary_key=True)
    wrapped_key = C(Text, nullable=False)
    pii_ciphertext = C(Text, nullable=False)
    created_by = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Regulation(Base):
    __tablename__ = "bdc_regulations"
    version = C(S(80), primary_key=True)
    facts = C(JSON, nullable=False)
    digest = C(S(64), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Fabric(Base):
    __tablename__ = "bdc_fabric_versions"
    id = C(I, primary_key=True)
    version = C(S(100), unique=True, nullable=False)
    as_of = C(Date, nullable=False)
    license_reference = C(S(160), nullable=False)
    source_reference = C(S(500), nullable=False)
    retention_until = C(Date, nullable=False)
    counties = C(JSON, nullable=False)
    synthetic = C(B, nullable=False, default=False)
    exports_authorized = C(B, nullable=False, default=False)
    complete = C(B, nullable=False, default=False)
    frozen = C(B, nullable=False, default=False)
    created_by = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Location(Base):
    __tablename__ = "bdc_fabric_locations"
    __table_args__ = (
        U("fabric_id", "location_id", name="uq_bdc_location_version"),
        Index("ix_bdc_location_bounds", "fabric_id", "longitude", "latitude"),
        Index("ix_bdc_address_key", "fabric_id", "address_key"),
    )
    id = C(I, primary_key=True)
    fabric_id = C(I, FK("bdc_fabric_versions.id"), nullable=False, index=True)
    location_id = C(S(10), nullable=False)
    address_key = C(S(64), nullable=False)
    latitude = C(F, nullable=False)
    longitude = C(F, nullable=False)
    county = C(S(5), nullable=False, index=True)
    wrapped_key = C(Text, nullable=False)
    pii_ciphertext = C(Text, nullable=False)


class Tract(Base):
    __tablename__ = "bdc_census_tracts"
    code = C(S(11), primary_key=True)
    vintage = C(S(4), nullable=False)
    source_reference = C(S(500), nullable=False)
    synthetic = C(B, nullable=False, default=False)


class Period(Base):
    __tablename__ = "bdc_periods"
    __table_args__ = (
        U("as_of", "revision_number", name="uq_bdc_period_revision"),
        CK("format IN ('locations','polygons')", name="ck_bdc_reporting_format"),
    )
    id = C(I, primary_key=True)
    as_of = C(Date, nullable=False)
    revision_number = C(I, nullable=False)
    format = C(S(12), nullable=False)
    company_id = C(I, FK("bdc_companies.id"), nullable=False)
    fabric_id = C(I, FK("bdc_fabric_versions.id"), nullable=False)
    spec_version = C(S(80), FK("bdc_regulations.version"), nullable=False)
    spec_review = C(JSON, nullable=False, default=dict)
    deadline = C(Date, nullable=False)
    deadline_source = C(S(500), nullable=False)
    state = C(S(20), nullable=False, default="draft")
    revision = C(I, nullable=False, default=1)
    previous_id = C(I, FK("bdc_periods.id"))
    created_by = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Match(Base):
    __tablename__ = "bdc_service_matches"
    __table_args__ = (U("fabric_id", "service_id", name="uq_bdc_match_service"),)
    id = C(I, primary_key=True)
    fabric_id = C(I, FK("bdc_fabric_versions.id"), nullable=False)
    service_id = C(I, FK("customer_services.id"), nullable=False)
    location_id = C(I, FK("bdc_fabric_locations.id"), nullable=False)
    confidence = C(S(30), nullable=False)
    evidence = C(S(500), nullable=False)
    approved_by = C(I, FK("users.id"), nullable=False)


class Availability(Base):
    __tablename__ = "bdc_availability"
    __table_args__ = (U("period_id", "claim_key", name="uq_bdc_availability_claim"),)
    id = C(I, primary_key=True)
    period_id = C(I, FK("bdc_periods.id"), nullable=False, index=True)
    claim_key = C(S(64), nullable=False)
    location_id = C(I, FK("bdc_fabric_locations.id"))
    technology = C(I, nullable=False)
    attributes = C(JSON, nullable=False)
    geometry = C(JSON)
    evidence = C(JSON, nullable=False)
    approved_by = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Subscription(Base):
    __tablename__ = "bdc_subscriptions"
    __table_args__ = (
        U("period_id", "connection_key", name="uq_bdc_subscription"),
        Index("ix_bdc_sub_group", "period_id", "tract", "technology"),
    )
    id = C(I, primary_key=True)
    period_id = C(I, FK("bdc_periods.id"), nullable=False)
    connection_key = C(S(64), nullable=False)
    service_id = C(I, FK("customer_services.id"))
    tract = C(S(11), FK("bdc_census_tracts.code"), nullable=False)
    technology = C(I, nullable=False)
    down = C(S(30), nullable=False)
    up = C(S(30), nullable=False)
    consumer = C(B, nullable=False)
    included = C(B, nullable=False)
    source_reference = C(S(160), nullable=False)
    approved_by = C(I, FK("users.id"), nullable=False)


class Engineering(Base):
    __tablename__ = "bdc_engineering"
    __table_args__ = (U("period_id", "technology", name="uq_bdc_support_technology"),)
    id = C(I, primary_key=True)
    period_id = C(I, FK("bdc_periods.id"), nullable=False, index=True)
    technology = C(I, nullable=False)
    payload = C(JSON, nullable=False)
    document_ids = C(JSON, nullable=False)
    approved_by = C(I, FK("users.id"), nullable=False)


class Snapshot(Base):
    __tablename__ = "bdc_snapshots"
    id = C(I, primary_key=True)
    period_id = C(I, FK("bdc_periods.id"), unique=True, nullable=False)
    digest = C(S(64), nullable=False)
    wrapped_key = C(Text, nullable=False)
    pii_ciphertext = C(Text, nullable=False)
    approved_by = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Event(Base):
    __tablename__ = "bdc_events"
    id = C(I, primary_key=True)
    period_id = C(I, FK("bdc_periods.id"), index=True)
    operation_key = C(S(36), unique=True, nullable=False)
    request_digest = C(S(64), nullable=False)
    action = C(S(60), nullable=False)
    result = C(JSON, nullable=False)
    actor_id = C(I, FK("users.id"), nullable=False)
    created_at = C(DT(timezone=True), default=now, nullable=False)


class Challenge(Base):
    __tablename__ = "bdc_challenges"
    id = C(I, primary_key=True)
    external_reference = C(S(120), unique=True, nullable=False)
    kind = C(S(20), nullable=False)
    location_id = C(I, FK("bdc_fabric_locations.id"))
    confirmed_notification = C(Date)
    deadline = C(Date)
    rule_reference = C(S(500), nullable=False)
    revision = C(I, nullable=False, default=1)
    wrapped_key = C(Text, nullable=False)
    pii_ciphertext = C(Text, nullable=False)
    state = C(S(30), nullable=False, default="open")
    created_by = C(I, FK("users.id"), nullable=False)
