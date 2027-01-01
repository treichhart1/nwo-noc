"""Durable private acknowledgement metadata, existing tickets/outbox remain canonical."""
from alembic import op
import sqlalchemy as sa
revision='0046_support_oncall'
down_revision='0045_support_inbox'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('support_oncall_state',
        sa.Column('reference',sa.Text(),sa.ForeignKey('customer_support_tickets.reference'),primary_key=True),
        sa.Column('cycle',sa.Integer(),nullable=False,server_default='0'),
        sa.Column('cycle_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('acknowledged_by',sa.Integer(),sa.ForeignKey('users.id')),
        sa.Column('acknowledged_at',sa.DateTime(timezone=True)),
        sa.Column('reviewed_at',sa.DateTime(timezone=True)))
    op.execute('REVOKE ALL ON TABLE public.support_oncall_state FROM PUBLIC')

def downgrade():
    raise RuntimeError('On-call rollback requires reviewed full backup restoration; no implicit deletion')
