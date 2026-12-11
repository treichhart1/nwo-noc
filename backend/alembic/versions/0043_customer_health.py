"""Private LibreQoS evidence; no public role grants. Historical schema is explicit."""
from alembic import op
import sqlalchemy as sa

revision='0043_customer_health'
down_revision='0042_support_workspace'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('customer_health_servers',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('name',sa.String(80),nullable=False,unique=True),
        sa.Column('origin',sa.String(255),nullable=False),
        sa.Column('credential',sa.Text(),nullable=False),
        sa.Column('enabled',sa.Boolean(),nullable=False),
        sa.Column('approved',sa.Boolean(),nullable=False),
        sa.Column('interval_seconds',sa.Integer(),nullable=False),
        sa.Column('stale_seconds',sa.Integer(),nullable=False),
        sa.Column('reviewed_circuit_cap',sa.Integer(),nullable=False),
        sa.Column('entitlement_note',sa.String(255),nullable=False),
        sa.Column('version',sa.String(40)),
        sa.Column('status',sa.String(30),nullable=False),
        sa.Column('last_error',sa.String(40)),
        sa.Column('last_attempt_at',sa.DateTime(timezone=True)),
        sa.Column('last_success_at',sa.DateTime(timezone=True)),
        sa.Column('circuit_count',sa.Integer(),nullable=False),
        sa.Column('queue_totals',sa.JSON(),nullable=False))
    op.create_table('customer_health_bindings',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('server_id',sa.Integer(),sa.ForeignKey('customer_health_servers.id'),nullable=False),
        sa.Column('circuit_id',sa.String(120),nullable=False),
        sa.Column('service_id',sa.Integer(),sa.ForeignKey('customer_services.id',ondelete='CASCADE'),nullable=False),
        sa.Column('approved_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('approved_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('inventory_digest',sa.String(64),nullable=False),
        sa.UniqueConstraint('server_id','circuit_id',name='uq_health_server_circuit'))
    for column in ['server_id','service_id']:
        op.create_index('ix_customer_health_bindings_'+column,'customer_health_bindings',[column])
    op.create_table('customer_health_samples',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('server_id',sa.Integer(),sa.ForeignKey('customer_health_servers.id'),nullable=False),
        sa.Column('circuit_id',sa.String(120),nullable=False),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('inventory_digest',sa.String(64),nullable=False),
        sa.Column('metrics',sa.JSON(),nullable=False),
        sa.Column('evidence_kind',sa.String(20),nullable=False),
        sa.UniqueConstraint('server_id','circuit_id','observed_at',name='uq_health_observation'))
    op.create_index('ix_health_history','customer_health_samples',['server_id','circuit_id','observed_at'])
    op.create_index('ix_health_retention','customer_health_samples',['observed_at','id'])
    op.create_table('customer_health_server_samples',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('server_id',sa.Integer(),sa.ForeignKey('customer_health_servers.id'),nullable=False),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('metrics',sa.JSON(),nullable=False),
        sa.Column('evidence_kind',sa.String(20),nullable=False),
        sa.UniqueConstraint('server_id','observed_at',name='uq_health_server_observation'))
    op.create_index('ix_health_server_history','customer_health_server_samples',['server_id','observed_at'])
    op.create_index('ix_health_server_retention','customer_health_server_samples',['observed_at','id'])
    for name in ['customer_health_servers','customer_health_bindings','customer_health_samples','customer_health_server_samples']:
        op.execute('REVOKE ALL ON TABLE public.'+name+' FROM PUBLIC')


def downgrade():
    raise RuntimeError('Customer evidence destructive downgrade refused; use reviewed backup recovery')
