from datetime import datetime, timezone
from sqlalchemy import String, Text, Integer, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class HealthServer(Base):
    __tablename__ = 'customer_health_servers'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    origin: Mapped[str] = mapped_column(String(255))
    credential: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, default=300)
    stale_seconds: Mapped[int] = mapped_column(Integer, default=600)
    reviewed_circuit_cap: Mapped[int] = mapped_column(Integer, default=1000)
    entitlement_note: Mapped[str] = mapped_column(String(255), default='Operator review required')
    version: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default='not_tested')
    last_error: Mapped[str | None] = mapped_column(String(40))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    circuit_count: Mapped[int] = mapped_column(Integer, default=0)
    queue_totals: Mapped[dict] = mapped_column(JSON, default=dict)
    contract_profile: Mapped[str] = mapped_column(String(40),default='v3_0_10',server_default='v3_0_10')
    retention_days: Mapped[int] = mapped_column(Integer,default=30,server_default='30')
    consecutive_failures: Mapped[int] = mapped_column(Integer,default=0,server_default='0')


class HealthBinding(Base):
    __tablename__ = 'customer_health_bindings'
    __table_args__ = (UniqueConstraint('server_id', 'circuit_id', name='uq_health_server_circuit'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(ForeignKey('customer_health_servers.id'), index=True)
    circuit_id: Mapped[str] = mapped_column(String(120))
    service_id: Mapped[int] = mapped_column(ForeignKey('customer_services.id',ondelete='CASCADE'), index=True)
    approved_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    inventory_digest: Mapped[str] = mapped_column(String(64))


class HealthSample(Base):
    __tablename__ = 'customer_health_samples'
    __table_args__ = (
        UniqueConstraint('server_id','circuit_id','observed_at',name='uq_health_observation'),
        Index('ix_health_history','server_id','circuit_id','observed_at'),
        Index('ix_health_retention','observed_at','id'),
        Index('ix_health_circuit_retention_server','server_id','observed_at','id'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(ForeignKey('customer_health_servers.id'))
    circuit_id: Mapped[str] = mapped_column(String(120))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    inventory_digest: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict] = mapped_column(JSON)
    evidence_kind: Mapped[str] = mapped_column(String(20), default='native_read')


class HealthServerSample(Base):
    __tablename__ = 'customer_health_server_samples'
    __table_args__ = (UniqueConstraint('server_id','observed_at',name='uq_health_server_observation'),Index('ix_health_server_history','server_id','observed_at'),Index('ix_health_server_retention','observed_at','id'))
    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(ForeignKey('customer_health_servers.id'))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    metrics: Mapped[dict] = mapped_column(JSON)
    evidence_kind: Mapped[str] = mapped_column(String(20),default='native_read')
