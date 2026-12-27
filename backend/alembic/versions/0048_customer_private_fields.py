"""Additive private canonical field storage; legacy conversion is explicit."""
from alembic import op
import sqlalchemy as sa

revision = '0048_customer_private_fields'
down_revision = '0047_libreqos_node'
branch_labels = None
depends_on = None


def upgrade():
    for field in ('name', 'phone', 'email'):
        op.alter_column('customer_accounts', field, type_=sa.Text())
    op.alter_column('customer_services', 'address', type_=sa.Text())
    op.add_column('customer_accounts', sa.Column('email_identity', sa.String(64), nullable=True))
    op.create_index('ix_customer_accounts_email_identity', 'customer_accounts', ['email_identity'])
    op.add_column('customer_accounts', sa.Column('phone_identity', sa.String(64), nullable=True))
    op.create_index('ix_customer_accounts_phone_identity', 'customer_accounts', ['phone_identity'])
    op.add_column('powercode_connection', sa.Column('source_key', sa.String(36), nullable=True))
    op.add_column('powercode_connection', sa.Column('native_options', sa.JSON(), nullable=False, server_default='{}'))
    op.add_column('powercode_connection', sa.Column('native_state', sa.JSON(), nullable=False, server_default='{}'))
    op.create_table('powercode_observations',
        sa.Column('source_key', sa.String(36), primary_key=True),
        sa.Column('kind', sa.String(30), primary_key=True),
        sa.Column('external_id', sa.String(120), primary_key=True),
        sa.Column('wrapped_key', sa.Text(), nullable=False),
        sa.Column('pii_ciphertext', sa.Text(), nullable=False),
        sa.Column('digest', sa.String(64), nullable=False),
        sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('customer_id', sa.Integer(), sa.ForeignKey('customer_accounts.id'), nullable=True),
        sa.Column('service_id', sa.Integer(), sa.ForeignKey('customer_services.id'), nullable=True),
        sa.Column('device_id', sa.Integer(), sa.ForeignKey('devices.id'), nullable=True),
        sa.Column('site_id', sa.Integer(), sa.ForeignKey('sites.id'), nullable=True),
        sa.Column('ticket_key', sa.Text(), sa.ForeignKey('customer_support_tickets.submission_key'), nullable=True),
        sa.Column('review_state', sa.String(64), nullable=False),
        sa.Column('evidence_kind', sa.String(30), nullable=False, server_default='candidate_unverified'),
        sa.Column('classification',sa.String(40),nullable=True),
        sa.Column('reviewed_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=True),
        sa.Column('reviewed_at',sa.DateTime(timezone=True),nullable=True))
    op.create_index('ix_powercode_observations_customer_id', 'powercode_observations', ['customer_id'])
    op.create_index('ix_powercode_observations_service_id', 'powercode_observations', ['service_id'])
    op.execute('REVOKE ALL ON TABLE public.powercode_observations FROM PUBLIC')
    op.execute(r'''
    CREATE FUNCTION public.noc_sms_enforce_opt_out(p_phone text, p_at timestamptz, p_hash text)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public AS $f$
    BEGIN
      IF p_phone IS NULL OR p_phone !~ '^\+[1-9][0-9]{7,14}$' OR p_at IS NULL
         OR p_hash IS NULL OR p_hash !~ '^[a-f0-9]{64}$' THEN
        RAISE EXCEPTION 'Invalid SMS opt-out input';
      END IF;
      UPDATE public.customer_accounts SET sms_opt_out=true, opt_out_at=p_at
        WHERE phone=p_phone OR phone_identity=p_hash;
      INSERT INTO public.notification_suppressions(customer_id,reason,created_at)
        SELECT id,'opt_out',p_at FROM public.customer_accounts WHERE phone=p_phone OR phone_identity=p_hash
        ON CONFLICT (customer_id) DO NOTHING;
      UPDATE public.notification_deliveries SET state='suppressed',last_error='verified_opt_out',completed_at=p_at
        WHERE channel='sms' AND state IN ('queued','retry') AND recipient_id IN
        (SELECT r.id FROM public.notification_recipients r JOIN public.customer_accounts c
          ON c.id=r.customer_id WHERE c.phone=p_phone OR c.phone_identity=p_hash);
    END $f$;
    REVOKE ALL ON FUNCTION public.noc_sms_enforce_opt_out(text,timestamptz,text) FROM PUBLIC;
    DO $r$ BEGIN IF EXISTS(SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='noc_app') THEN
      GRANT EXECUTE ON FUNCTION public.noc_sms_enforce_opt_out(text,timestamptz,text) TO noc_app;
    END IF;
    IF EXISTS(SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='noc_sms_gateway_access') THEN
      GRANT EXECUTE ON FUNCTION public.noc_sms_enforce_opt_out(text,timestamptz,text) TO noc_sms_gateway_access;
    END IF; END $r$;
    ''')


def downgrade():
    raise RuntimeError('Reviewed full backup restoration required; encrypted field truncation refused')
