"""Explicit installed-node contract and bounded local telemetry retention."""
from alembic import op
import sqlalchemy as sa

revision='0047_libreqos_node'
down_revision='0046_support_oncall'
branch_labels=None
depends_on=None


def upgrade():
    op.add_column('customer_health_servers',sa.Column('contract_profile',sa.String(40),nullable=False,server_default='v3_0_10'))
    op.add_column('customer_health_servers',sa.Column('retention_days',sa.Integer(),nullable=False,server_default='30'))
    op.add_column('customer_health_servers',sa.Column('consecutive_failures',sa.Integer(),nullable=False,server_default='0'))
    op.create_index('ix_health_circuit_retention_server','customer_health_samples',['server_id','observed_at','id'])


def downgrade():
    raise RuntimeError('Reviewed full backup restoration required; destructive health downgrade refused')
