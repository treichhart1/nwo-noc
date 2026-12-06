"""Transaction-bound, invalidating derived monitoring facts; raw history untouched."""

from alembic import op
import sqlalchemy as sa

revision = "0038_monitoring_projection"
down_revision = "0037_fcc_bdc"
branch_labels = None
depends_on = None

# Frozen migration DDL; no import of evolving application code.
FUNCTION = "noc_monitoring_projection_guard_v1"
TRIGGER = "zz_noc_monitoring_projection_guard_v1"
CHECK_NAME = "ck_monitoring_projection_guard"
DIGEST_SQL = r"""CASE WHEN pg_catalog.json_typeof(alert_projection) = 'object'
THEN pg_catalog.sha256(pg_catalog.convert_to(raw_data::text || E'\n' || alert_projection::text, 'UTF8'))
ELSE NULL END"""
CHECK_SQL = (
    "("
    + DIGEST_SQL
    + ") IS NOT DISTINCT FROM alert_projection_guard_digest AND (alert_projection->>'validator') IS NOT DISTINCT FROM alert_projection_validator"
)
FUNCTION_BODY = r"""BEGIN
    IF pg_catalog.json_typeof(NEW.alert_projection) = 'object' THEN
        NEW.alert_projection_guard_digest := pg_catalog.sha256(pg_catalog.convert_to(NEW.raw_data::text || E'\n' || NEW.alert_projection::text, 'UTF8'));
    ELSE
        NEW.alert_projection_guard_digest := NULL;
    END IF;
    NEW.alert_projection_validator := NEW.alert_projection->>'validator';
    RETURN NEW;
END;"""


def upgrade():
    op.create_index(
        "ix_monitoring_receipt_job_sample",
        "monitoring_receipts",
        ["job_key", "sample_id"],
    )
    op.add_column(
        "telemetry_samples", sa.Column("alert_projection", sa.JSON(), nullable=True)
    )
    op.add_column(
        "telemetry_samples",
        sa.Column("alert_projection_digest", sa.LargeBinary(), nullable=True),
    )
    op.add_column(
        "telemetry_samples",
        sa.Column("alert_projection_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "telemetry_samples",
        sa.Column("alert_projection_guard_digest", sa.LargeBinary(), nullable=True),
    )
    op.add_column(
        "telemetry_samples",
        sa.Column("alert_projection_validator", sa.Text(), nullable=True),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE FUNCTION "
            + FUNCTION
            + "() RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog AS $noc_guard$"
            + FUNCTION_BODY
            + "$noc_guard$"
        )
        op.execute(
            "CREATE TRIGGER "
            + TRIGGER
            + " BEFORE INSERT OR UPDATE ON telemetry_samples FOR EACH ROW EXECUTE FUNCTION "
            + FUNCTION
            + "()"
        )
        op.create_check_constraint(CHECK_NAME, "telemetry_samples", CHECK_SQL)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(CHECK_NAME, "telemetry_samples", type_="check")
        op.execute("DROP TRIGGER " + TRIGGER + " ON telemetry_samples")
        op.execute("DROP FUNCTION " + FUNCTION + "()")
    op.drop_column("telemetry_samples", "alert_projection_validator")
    op.drop_column("telemetry_samples", "alert_projection_guard_digest")
    op.drop_index("ix_monitoring_receipt_job_sample", table_name="monitoring_receipts")
    # Only disposable rebuildable derived fields; no raw samples or receipts removed.
    op.drop_column("telemetry_samples", "alert_projection_at")
    op.drop_column("telemetry_samples", "alert_projection_digest")
    op.drop_column("telemetry_samples", "alert_projection")
