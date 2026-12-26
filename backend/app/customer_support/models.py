"""Support conversation state and existing ticket metadata; no duplicate customer registry."""

from datetime import datetime, timezone
from sqlalchemy import (
    Text,
    DateTime,
    Integer,
    Boolean,
    ForeignKey,
    JSON,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class Ticket(Base):
    __tablename__ = "customer_support_tickets"
    __table_args__ = (Index("ix_customer_support_queue", "closed_at", "created_at"),)
    submission_key: Mapped[str] = mapped_column(Text, primary_key=True)
    digest: Mapped[str] = mapped_column(Text)
    reference: Mapped[str] = mapped_column(Text, unique=True)
    wrapped_key: Mapped[str] = mapped_column(Text)
    pii_ciphertext: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_accounts.id"), nullable=True
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_services.id"), nullable=True, index=True
    )
    assigned_to: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    priority: Mapped[str] = mapped_column(
        Text, server_default="normal", default="normal"
    )
    status: Mapped[str] = mapped_column(Text, server_default="open", default="open")
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_mode: Mapped[str | None] = mapped_column(Text)
    resolution_category: Mapped[str | None] = mapped_column(Text)


class TicketActivity(Base):
    """Append-only, encrypted review evidence; key erasure follows the ticket."""
    __tablename__ = "support_ticket_activity"
    __table_args__ = (UniqueConstraint("reference", "request_key", name="uq_support_ticket_action"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(ForeignKey("customer_support_tickets.reference"), index=True)
    request_key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    ciphertext: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())


class Conversation(Base):
    __tablename__ = "support_conversations"
    __table_args__ = (
        Index("ix_support_conversation_pending", "pending", "expires_at"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    wrapped_key: Mapped[str] = mapped_column(Text)
    pii_ciphertext: Mapped[str] = mapped_column(Text)
    operator_wrapped_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_accounts.id"), nullable=True
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_services.id"), nullable=True
    )
    assigned_to: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    control_revision: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1"
    )
    diagnosed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    code_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verification_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    code_issues: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    message_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    state: Mapped[str] = mapped_column(
        Text, default="verification_pending", server_default="verification_pending"
    )
    takeover: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    pending: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    ticket_reference: Mapped[str | None] = mapped_column(
        ForeignKey("customer_support_tickets.reference"), nullable=True
    )
    public_snapshot: Mapped[dict] = mapped_column(
        JSON, default=dict, server_default="{}"
    )


class Event(Base):
    __tablename__ = "support_events"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "request_key", name="uq_support_event_request"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("support_conversations.id"), index=True
    )
    request_key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    digest: Mapped[str | None] = mapped_column(Text, nullable=True)
    ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class InboxState(Base):
    """Per-staff presentation state, never a separate conversation or queue."""
    __tablename__ = 'support_inbox_state'
    conversation_id: Mapped[str] = mapped_column(ForeignKey('support_conversations.id'), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    read_through: Mapped[int] = mapped_column(default=0, server_default='0')
    starred: Mapped[bool] = mapped_column(Boolean, default=False, server_default='false')


class OnCallState(Base):
    """Private acknowledgement metadata attached to a canonical ticket."""
    __tablename__='support_oncall_state'
    reference: Mapped[str] = mapped_column(ForeignKey('customer_support_tickets.reference'),primary_key=True)
    cycle: Mapped[int] = mapped_column(Integer,default=0,server_default='0')
    cycle_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'),nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
