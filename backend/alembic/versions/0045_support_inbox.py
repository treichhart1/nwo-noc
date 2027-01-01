"""Private per-staff view state for canonical support conversations."""
from alembic import op
import sqlalchemy as sa
revision='0045_support_inbox'
down_revision='0044_uisp_servers'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('support_inbox_state',
        sa.Column('conversation_id',sa.Text(),sa.ForeignKey('support_conversations.id'),primary_key=True),
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id'),primary_key=True),
        sa.Column('read_through',sa.Integer(),nullable=False,server_default='0'),
        sa.Column('starred',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.CheckConstraint('read_through >= 0',name='ck_support_inbox_read_cursor'))
    op.execute('REVOKE ALL ON TABLE public.support_inbox_state FROM PUBLIC')

def downgrade():
    raise RuntimeError('Support inbox rollback requires reviewed backup restoration; no implicit deletion')
