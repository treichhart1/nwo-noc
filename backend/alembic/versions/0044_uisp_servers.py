"""Private independent UISP configuration; existing credentials/health/bindings reused."""
from alembic import op
import sqlalchemy as sa

revision='0044_uisp_servers'
down_revision='0043_customer_health'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('uisp_servers',
        sa.Column('id',sa.String(24),primary_key=True),
        sa.Column('name',sa.String(80),nullable=False),
        sa.Column('origin',sa.String(300),nullable=False,unique=True),
        sa.Column('enabled',sa.Boolean(),nullable=False),
        sa.Column('interval_seconds',sa.Integer(),nullable=False),
        sa.Column('max_items',sa.Integer(),nullable=False),
        sa.Column('site_mappings',sa.JSON(),nullable=False),
        sa.Column('revision',sa.Integer(),nullable=False),
        sa.Column('approved_fingerprint',sa.String(64)),
        sa.Column('approval_reference',sa.String(160)),
        sa.Column('updated_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('interval_seconds >= 300 AND interval_seconds <= 86400',name='ck_uisp_interval'),
        sa.CheckConstraint('max_items >= 1 AND max_items <= 2500',name='ck_uisp_items'),
        sa.CheckConstraint('revision >= 1',name='ck_uisp_revision'))
    # No public gateway role grants, credentials copied or existing identities changed.
    op.execute('REVOKE ALL ON TABLE public.uisp_servers FROM PUBLIC')

def downgrade():
    # Dropping grants/configuration while retaining ciphertext would lose owner
    # review evidence. Use supported complete backup restoration for rollback.
    raise RuntimeError('UISP configuration downgrade requires reviewed backup restoration; no implicit data deletion')
