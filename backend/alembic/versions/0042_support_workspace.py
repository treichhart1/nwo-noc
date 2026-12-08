"""Canonical ticket lifecycle and immutable encrypted operator review history."""

from alembic import op
import sqlalchemy as sa

revision = "0042_support_workspace"
down_revision = "0041_support_channels"
branch_labels = None
depends_on = None


def upgrade():
    # Phase1 closures predate the status column (0040 defaulted every old row to open).
    # Preserve the authoritative closure timestamp and ciphertext; do not reopen history.
    op.execute(
        "UPDATE public.customer_support_tickets SET status='closed' WHERE closed_at IS NOT NULL AND status<>'closed'"
    )
    for column in [
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_response_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolution_mode", sa.Text()),
        sa.Column("resolution_category", sa.Text()),
    ]:
        op.add_column("customer_support_tickets", column)
    op.create_table(
        "support_ticket_activity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "reference",
            sa.Text(),
            sa.ForeignKey("customer_support_tickets.reference"),
            nullable=False,
        ),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "reference", "request_key", name="uq_support_ticket_action"
        ),
    )
    op.create_index(
        "ix_support_ticket_activity_reference", "support_ticket_activity", ["reference"]
    )
    op.execute("""CREATE FUNCTION public.noc_support_activity_immutable() RETURNS trigger
      LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
      RAISE EXCEPTION 'Support history is append-only; erase the parent encryption key under retention policy'; END $$""")
    op.execute(
        "REVOKE ALL ON FUNCTION public.noc_support_activity_immutable() FROM PUBLIC"
    )
    op.execute(
        "CREATE TRIGGER support_activity_immutable BEFORE UPDATE OR DELETE ON public.support_ticket_activity FOR EACH ROW EXECUTE FUNCTION public.noc_support_activity_immutable()"
    )
    op.execute("""CREATE FUNCTION public.noc_support_public_options() RETURNS jsonb
      LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
      SELECT COALESCE((SELECT jsonb_build_object('contact',config->>'support_contact',
        'support_number',CASE WHEN (config->>'enabled')='true' AND (config->>'emergency_disabled')='false'
          THEN config->'numbers'->>(config->>'provider') ELSE NULL END,
        'after_hours_message',config->>'after_hours_message', 'emergency_instructions',config->>'emergency_instructions')
        FROM public.support_channel_policy p JOIN public.users u ON u.id=p.authorized_by
        WHERE p.id=1 AND p.authorized_revision=p.revision AND p.authorized_at IS NOT NULL
          AND u.is_active AND u.role='admin'), '{}'::jsonb) $$""")
    op.execute("REVOKE ALL ON FUNCTION public.noc_support_public_options() FROM PUBLIC")
    op.execute(
        "DO $$ BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_signup') THEN GRANT EXECUTE ON FUNCTION public.noc_support_public_options() TO noc_signup; END IF; END $$"
    )


def downgrade():
    raise RuntimeError(
        "Reviewed encrypted restore required; do not discard support history"
    )
