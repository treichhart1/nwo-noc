"""Private channel bindings and encrypted extensions of the canonical outbox."""

from sqlalchemy import (
    String,
    Text,
    Integer,
    Boolean,
    JSON,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from .models import now


class SupportPolicy(Base):
    __tablename__ = "support_channel_policy"
    id: Mapped[int] = mapped_column(primary_key=True)
    config: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    authorized_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    authorization_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    authorized_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    authorized_at: Mapped[object | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SupportBinding(Base):
    __tablename__ = "support_channel_bindings"
    __table_args__ = (
        UniqueConstraint("provider", "number", "contact_hash", name="uq_support_peer"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(
        String(20), ForeignKey("notification_sms_providers.name")
    )
    number: Mapped[str] = mapped_column(Text)
    contact_hash: Mapped[str] = mapped_column(Text)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("support_conversations.id"), index=True
    )
    ciphertext: Mapped[str] = mapped_column(Text)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)


class SupportInbound(Base):
    __tablename__ = "support_channel_inbound"
    event_key: Mapped[str] = mapped_column(
        ForeignKey("notification_sms_events.key"), primary_key=True
    )
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("support_conversations.id"), nullable=True
    )
    outcome: Mapped[str] = mapped_column(Text)
    processed_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)


class SupportEnvelope(Base):
    __tablename__ = "support_delivery_envelopes"
    delivery_id: Mapped[int] = mapped_column(
        ForeignKey("notification_deliveries.id"), primary_key=True
    )
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("support_conversations.id"), index=True
    )
    source_key: Mapped[str] = mapped_column(Text, unique=True)
    purpose: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text)
    ciphertext: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text)
    policy_revision: Mapped[int] = mapped_column(Integer)
    provider_revision: Mapped[int] = mapped_column(Integer)
    control_revision: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    simulated: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )


class SupportKnowledge(Base):
    __tablename__ = "support_knowledge_revisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
