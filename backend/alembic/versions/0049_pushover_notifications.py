"""Additive Pushover integration and emergency-receipt records."""
from alembic import op
import sqlalchemy as sa

revision = '0049_pushover_notifications'
down_revision = '0048_customer_private_fields'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('notification_pushover_integration',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('live_authorized', sa.Boolean(), nullable=False),
        sa.Column('authorization_reference', sa.String(120), nullable=True),
        sa.Column('health', sa.String(40), nullable=False),
        sa.Column('last_submission_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('quota_remaining', sa.Integer(), nullable=True),
        sa.Column('blocked_until', sa.DateTime(timezone=True), nullable=True))
    op.create_table('notification_pushover_messages',
        sa.Column('delivery_id', sa.Integer(), sa.ForeignKey('notification_deliveries.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('source_kind', sa.String(30), nullable=False),
        sa.Column('source_identifier', sa.String(80), nullable=False),
        sa.Column('incident_id', sa.Integer(), sa.ForeignKey('incidents.id'), nullable=True),
        sa.Column('topic', sa.String(80), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False),
        sa.Column('severity', sa.String(20), nullable=False),
        sa.Column('event', sa.String(40), nullable=False),
        sa.Column('approval', sa.JSON(), nullable=False),
        sa.Column('receipt', sa.String(30), nullable=True, unique=True),
        sa.Column('receipt_state', sa.String(30), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_poll_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('acknowledged_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_pushover_receipt_poll', 'notification_pushover_messages', ['receipt_state', 'next_poll_at'])
    op.create_index('ix_pushover_topic', 'notification_pushover_messages', ['topic', 'created_at'])
    op.execute('REVOKE ALL ON TABLE public.notification_pushover_integration, public.notification_pushover_messages FROM PUBLIC')


def downgrade():
    raise RuntimeError('Reviewed full backup restoration required; notification evidence removal refused')
