"""Keep customer trouble tickets private and allow write-only public intake."""
from alembic import op
import sqlalchemy as sa

revision = "0039_customer_support"
down_revision = "0038_monitoring_projection"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customer_support_tickets",
        sa.Column("submission_key", sa.Text, primary_key=True),
        sa.Column("digest", sa.Text, nullable=False),
        sa.Column("reference", sa.Text, unique=True, nullable=False),
        sa.Column("wrapped_key", sa.Text, nullable=False),
        sa.Column("pii_ciphertext", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_customer_support_queue", "customer_support_tickets", ["closed_at", "created_at"])
    op.execute("""
        CREATE FUNCTION public.noc_support_submit(text,text,text,text,text)
        RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
          INSERT INTO public.customer_support_tickets AS ticket
            (submission_key, digest, reference, wrapped_key, pii_ciphertext)
          VALUES ($1, $2, $3, $4, $5)
          ON CONFLICT (submission_key) DO UPDATE SET digest = ticket.digest
            WHERE ticket.digest = EXCLUDED.digest
          RETURNING ticket.reference
        $$;
        REVOKE ALL ON FUNCTION public.noc_support_submit(text,text,text,text,text) FROM PUBLIC;
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noc_signup') THEN
            GRANT EXECUTE ON FUNCTION public.noc_support_submit(text,text,text,text,text) TO noc_signup;
          END IF;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noc_app') THEN
            GRANT SELECT, UPDATE (closed_at) ON public.customer_support_tickets TO noc_app;
          END IF;
        END $$;
    """)


def downgrade():
    op.execute("DROP FUNCTION public.noc_support_submit(text,text,text,text,text)")
    op.drop_table("customer_support_tickets")
