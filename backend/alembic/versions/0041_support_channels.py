"""Private support channel bindings and canonical encrypted delivery extensions."""

from alembic import op
import sqlalchemy as sa

revision = "0041_support_channels"
down_revision = "0040_support_conversations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "support_conversations",
        sa.Column("control_revision", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "support_channel_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("authorized_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("authorization_reference", sa.Text()),
        sa.Column("authorized_revision", sa.Integer()),
        sa.Column("authorized_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "support_channel_bindings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "provider",
            sa.String(20),
            sa.ForeignKey("notification_sms_providers.name"),
            nullable=False,
        ),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("contact_hash", sa.Text(), nullable=False),
        sa.Column(
            "conversation_id",
            sa.Text(),
            sa.ForeignKey("support_conversations.id"),
            nullable=False,
        ),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "provider", "number", "contact_hash", name="uq_support_peer"
        ),
    )
    op.create_index(
        "ix_support_channel_bindings_conversation_id",
        "support_channel_bindings",
        ["conversation_id"],
    )
    op.create_table(
        "support_channel_inbound",
        sa.Column(
            "event_key",
            sa.String(64),
            sa.ForeignKey("notification_sms_events.key"),
            primary_key=True,
        ),
        sa.Column(
            "conversation_id", sa.Text(), sa.ForeignKey("support_conversations.id")
        ),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "support_delivery_envelopes",
        sa.Column(
            "delivery_id",
            sa.Integer(),
            sa.ForeignKey("notification_deliveries.id"),
            primary_key=True,
        ),
        sa.Column(
            "conversation_id",
            sa.Text(),
            sa.ForeignKey("support_conversations.id"),
            nullable=False,
        ),
        sa.Column("source_key", sa.Text(), unique=True, nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("policy_revision", sa.Integer(), nullable=False),
        sa.Column("provider_revision", sa.Integer(), nullable=False),
        sa.Column("control_revision", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_index(
        "ix_support_delivery_envelopes_conversation_id",
        "support_delivery_envelopes",
        ["conversation_id"],
    )
    op.create_table(
        "support_knowledge_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.add_column(
        "notification_email_envelopes",
        sa.Column(
            "support_delivery_id",
            sa.Integer(),
            sa.ForeignKey("support_delivery_envelopes.delivery_id"),
        ),
    )
    op.alter_column("notification_email_envelopes", "template_id", nullable=True)
    op.alter_column("notification_email_envelopes", "preference_id", nullable=True)
    op.create_check_constraint(
        "ck_email_support_or_preference",
        "notification_email_envelopes",
        "(support_delivery_id IS NULL AND template_id IS NOT NULL AND preference_id IS NOT NULL) OR (support_delivery_id IS NOT NULL AND support_delivery_id = delivery_id AND template_id IS NULL AND preference_id IS NULL)",
    )
    # Public gateway can only enqueue an opaque request against its existing session capability.
    op.execute("""CREATE FUNCTION public.noc_support_request_code(p_key text, p_request text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    DECLARE c public.support_conversations%ROWTYPE;
    BEGIN
      IF p_key IS NULL OR length(p_key)<>64 OR p_request IS NULL OR p_request !~ '^[0-9a-f-]{36}$' THEN RETURN false; END IF;
      SELECT * INTO c FROM public.support_conversations WHERE token_hash=p_key FOR UPDATE;
      IF NOT FOUND OR c.expires_at <= now() OR c.verified_at IS NOT NULL OR c.code_issues >= 3
        OR c.verification_attempts >= 5 THEN RETURN false; END IF;
      IF EXISTS (SELECT 1 FROM public.support_events WHERE conversation_id=c.id AND kind='verification_request'
          AND created_at > now()-interval '60 seconds') THEN RETURN false; END IF;
      INSERT INTO public.support_events(conversation_id,request_key,kind,created_at)
        VALUES(c.id,p_request,'verification_request',now()) ON CONFLICT DO NOTHING;
      RETURN true;
    END $$""")
    op.execute(
        "REVOKE ALL ON FUNCTION public.noc_support_request_code(text,text) FROM PUBLIC"
    )
    op.execute(
        "DO $$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_signup') THEN GRANT EXECUTE ON FUNCTION public.noc_support_request_code(text,text) TO noc_signup; END IF; END $$"
    )

    op.execute("""CREATE FUNCTION public.noc_support_handoff(p_key text,p_request text,p_hash text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE c public.support_conversations%ROWTYPE;
    BEGIN
      IF p_hash IS NULL OR p_hash !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
      IF p_key IS NULL OR length(p_key)<>64 OR p_request IS NULL OR p_request !~ '^[0-9a-f-]{36}$' THEN RETURN false; END IF;
      SELECT * INTO c FROM public.support_conversations WHERE token_hash=p_key FOR UPDATE;
      IF NOT FOUND OR c.verified_at IS NULL OR c.expires_at<=now() OR c.state='closed' THEN RETURN false; END IF;
      IF EXISTS(SELECT 1 FROM public.support_events WHERE conversation_id=c.id AND kind='channel_handoff' AND created_at>now()-interval '60 seconds') THEN RETURN false; END IF;
      UPDATE public.support_events SET processed_at=now() WHERE conversation_id=c.id AND kind='channel_handoff' AND processed_at IS NULL;
      INSERT INTO public.support_events(conversation_id,request_key,kind,digest,created_at) VALUES(c.id,p_request,'channel_handoff',p_hash,now());
      RETURN true;
    END $$""")
    op.execute(
        "REVOKE ALL ON FUNCTION public.noc_support_handoff(text,text,text) FROM PUBLIC"
    )
    op.execute(
        "DO $$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_signup') THEN GRANT EXECUTE ON FUNCTION public.noc_support_handoff(text,text,text) TO noc_signup; END IF; END $$"
    )

    op.execute(
        "DO $$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_app') THEN GRANT EXECUTE ON FUNCTION public.noc_support_verify(text,text) TO noc_app; END IF; END $$;"
    )


def downgrade():
    raise RuntimeError(
        "Support delivery and verification evidence require an operator-reviewed restore, not destructive downgrade"
    )
