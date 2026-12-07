"""Capability-scoped support conversations; existing tickets remain canonical."""

from alembic import op
import sqlalchemy as sa

revision = "0040_support_conversations"
down_revision = "0039_customer_support"
branch_labels = None
depends_on = None


def upgrade():
    for name, target in [
        ("customer_id", "customer_accounts.id"),
        ("service_id", "customer_services.id"),
        ("assigned_to", "users.id"),
    ]:
        op.add_column(
            "customer_support_tickets",
            sa.Column(name, sa.Integer(), sa.ForeignKey(target), nullable=True),
        )
    op.add_column(
        "customer_support_tickets",
        sa.Column("priority", sa.Text(), nullable=False, server_default="normal"),
    )
    op.add_column(
        "customer_support_tickets",
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
    )
    op.create_index(
        "ix_customer_support_tickets_service_id",
        "customer_support_tickets",
        ["service_id"],
    )
    op.create_table(
        "support_conversations",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("wrapped_key", sa.Text(), nullable=False),
        sa.Column("pii_ciphertext", sa.Text(), nullable=False),
        sa.Column("operator_wrapped_key", sa.Text()),
        sa.Column("operator_ciphertext", sa.Text()),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer_accounts.id")),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("customer_services.id")),
        sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("diagnosed_at", sa.DateTime(timezone=True)),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("code_hash", sa.Text()),
        sa.Column("code_expires_at", sa.DateTime(timezone=True)),
        sa.Column(
            "verification_attempts", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("code_issues", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "state", sa.Text(), nullable=False, server_default="verification_pending"
        ),
        sa.Column("takeover", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("pending", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "ticket_reference",
            sa.Text(),
            sa.ForeignKey("customer_support_tickets.reference"),
        ),
        sa.Column("public_snapshot", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.create_index(
        "ix_support_conversation_pending",
        "support_conversations",
        ["pending", "expires_at"],
    )
    op.create_table(
        "support_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Text(),
            sa.ForeignKey("support_conversations.id"),
            nullable=False,
        ),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("digest", sa.Text()),
        sa.Column("ciphertext", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "conversation_id", "request_key", name="uq_support_event_request"
        ),
    )
    op.create_index(
        "ix_support_events_conversation_id", "support_events", ["conversation_id"]
    )
    op.execute("""
CREATE FUNCTION public.noc_support_start(text,text,text,text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF length($1)<>36 OR length($2)<>64 OR length($3)>2048 OR length($4)>8192 THEN RETURN false; END IF;
 PERFORM pg_advisory_xact_lock(74002,1);
 IF (SELECT count(*) FROM public.support_conversations WHERE expires_at>now())>=100 THEN RETURN false; END IF;
 INSERT INTO public.support_conversations(id,token_hash,wrapped_key,pii_ciphertext,expires_at)
 VALUES($1,$2,$3,$4,now()+interval '30 minutes'); RETURN true;
END $$;
CREATE FUNCTION public.noc_support_session(text) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('id',id,'wrapped_key',wrapped_key,'pii_ciphertext',pii_ciphertext,
 'verified',verified_at IS NOT NULL,'state',CASE WHEN verified_at IS NULL THEN 'verification_pending' ELSE state END,
 'snapshot',CASE WHEN verified_at IS NULL THEN '{}'::jsonb ELSE public_snapshot::jsonb END,
 'pending',CASE WHEN verified_at IS NULL THEN false ELSE pending END,
 'ticket_reference',CASE WHEN verified_at IS NULL THEN NULL ELSE ticket_reference END)
 FROM public.support_conversations WHERE token_hash=$1 AND expires_at>now() AND state<>'closed'
$$;
CREATE FUNCTION public.noc_support_verify(text,text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c public.support_conversations; BEGIN
 SELECT * INTO c FROM public.support_conversations WHERE token_hash=$1 FOR UPDATE;
 IF NOT FOUND OR c.expires_at<=now() OR c.verified_at IS NOT NULL OR c.verification_attempts>=5 OR c.state='closed' THEN RETURN false; END IF;
 UPDATE public.support_conversations SET verification_attempts=verification_attempts+1 WHERE id=c.id;
 IF c.code_hash IS NULL OR c.code_expires_at IS NULL OR c.code_expires_at<=now() OR c.code_hash IS DISTINCT FROM $2 OR c.customer_id IS NULL OR c.service_id IS NULL THEN
 INSERT INTO public.support_events(conversation_id,request_key,kind) VALUES(c.id,'verification_attempt_'||(c.verification_attempts+1)::text,'verification_rejected'); RETURN false; END IF;
 UPDATE public.support_conversations SET verified_at=now(),code_hash=NULL,state='verified',pending=true WHERE id=c.id;
 INSERT INTO public.support_events(conversation_id,request_key,kind) VALUES(c.id,'identity_verified','identity_verified'); RETURN true;
END $$;
CREATE FUNCTION public.noc_support_message(text,text,text,text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c public.support_conversations; BEGIN
 SELECT * INTO c FROM public.support_conversations WHERE token_hash=$1 FOR UPDATE;
 IF NOT FOUND OR c.expires_at<=now() OR c.verified_at IS NULL OR c.state='closed' THEN RETURN 'unavailable'; END IF;
 IF EXISTS(SELECT 1 FROM public.support_events WHERE conversation_id=c.id AND request_key=$2) THEN
 IF EXISTS(SELECT 1 FROM public.support_events WHERE conversation_id=c.id AND request_key=$2 AND digest=$4) THEN RETURN 'accepted'; ELSE RETURN 'conflict'; END IF; END IF;
 IF c.message_count>=20 OR length($2)<>36 OR length($3)>8192 OR $4 IS NULL OR length($4)<>64 THEN RETURN 'limited'; END IF;
 IF c.pending THEN RETURN 'busy'; END IF;
 INSERT INTO public.support_events(conversation_id,request_key,kind,ciphertext,digest) VALUES(c.id,$2,'message',$3,$4);
 UPDATE public.support_conversations SET pending=true,message_count=message_count+1 WHERE id=c.id; RETURN 'accepted';
END $$;
REVOKE ALL ON TABLE public.support_conversations,public.support_events FROM PUBLIC;
REVOKE ALL ON FUNCTION public.noc_support_start(text,text,text,text),public.noc_support_session(text),public.noc_support_verify(text,text),public.noc_support_message(text,text,text,text) FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_signup') THEN
  REVOKE ALL ON public.support_conversations,public.support_events,public.customer_support_tickets FROM noc_signup;
  GRANT EXECUTE ON FUNCTION public.noc_support_start(text,text,text,text),public.noc_support_session(text),public.noc_support_verify(text,text),public.noc_support_message(text,text,text,text) TO noc_signup;
 END IF;
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_app') THEN
  GRANT SELECT,INSERT,UPDATE ON public.support_conversations,public.support_events,public.customer_support_tickets TO noc_app;
  GRANT USAGE,SELECT ON SEQUENCE public.support_events_id_seq TO noc_app;
 END IF;
END $$;
""")


def downgrade():
    for signature in [
        "noc_support_message(text,text,text,text)",
        "noc_support_verify(text,text)",
        "noc_support_session(text)",
        "noc_support_start(text,text,text,text)",
    ]:
        op.execute("DROP FUNCTION public." + signature)
    op.drop_table("support_events")
    op.drop_table("support_conversations")
    op.drop_index(
        "ix_customer_support_tickets_service_id", table_name="customer_support_tickets"
    )
    for name in ["status", "priority", "assigned_to", "service_id", "customer_id"]:
        op.drop_column("customer_support_tickets", name)
