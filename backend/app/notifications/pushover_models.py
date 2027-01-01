"""Pushover metadata extends the canonical NOC notification outbox."""

from datetime import datetime
from sqlalchemy import String, Boolean, Integer, DateTime, JSON, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.notifications.models import now


class PushoverIntegration(Base):
    __tablename__ = "notification_pushover_integration"
    id: Mapped[int] = mapped_column(primary_key=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    live_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    authorization_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    health: Mapped[str] = mapped_column(String(40), default="not_verified")
    last_submission_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quota_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PushoverMessage(Base):
    __tablename__ = "notification_pushover_messages"
    __table_args__ = (
        Index("ix_pushover_receipt_poll", "receipt_state", "next_poll_at"),
        Index("ix_pushover_topic", "topic", "created_at"),
    )
    delivery_id: Mapped[int] = mapped_column(
        ForeignKey("notification_deliveries.id", ondelete="CASCADE"), primary_key=True
    )
    source_kind: Mapped[str] = mapped_column(String(30))
    source_identifier: Mapped[str] = mapped_column(String(80))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    topic: Mapped[str] = mapped_column(String(80))
    priority: Mapped[int] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(20))
    event: Mapped[str] = mapped_column(String(40))
    approval: Mapped[dict] = mapped_column(JSON)
    # Emergency receipts only: none, waiting, acknowledged, expired, cancel_requested, cancelled, unknown.
    receipt: Mapped[str | None] = mapped_column(String(30), nullable=True, unique=True)
    receipt_state: Mapped[str] = mapped_column(String(30), default="none")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
