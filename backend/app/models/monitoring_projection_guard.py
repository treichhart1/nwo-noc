"""Write-enforced projection validity, avoiding raw-history hashing on every read.

A CHECK also verifies the maintained guard after *all* BEFORE triggers, so a
missing/disabled/misordered trigger fails closed instead of admitting stale data.
No extension, elevated function privileges or application cache is required.
"""

from sqlalchemy import text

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


def _names(connection, table):
    schema = connection.schema_for_object(table) or "public"
    quote = connection.dialect.identifier_preparer.quote_identifier
    return quote(schema) + "." + quote(FUNCTION), quote(schema) + "." + quote(
        table.name
    )


def _existing(connection, function):
    existing = connection.execute(
        text("""SELECT p.prosrc,p.prosecdef,p.proconfig,l.lanname,
        p.prorettype::regtype::text AS resulttype FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_language l ON l.oid=p.prolang
        WHERE p.oid=pg_catalog.to_regprocedure(:name)"""),
        {"name": function + "()"},
    ).first()
    if existing is not None and (
        existing.prosrc.strip() != FUNCTION_BODY.strip()
        or existing.prosecdef
        or existing.proconfig != ["search_path=pg_catalog"]
        or existing.lanname != "plpgsql"
        or existing.resulttype != "trigger"
    ):
        raise ValueError("Existing monitoring guard requires explicit schema review")
    return existing


def install(connection, table):
    if connection.dialect.name != "postgresql":
        return
    function, qualified = _names(connection, table)
    quote = connection.dialect.identifier_preparer.quote_identifier
    if _existing(connection, function) is None:
        connection.exec_driver_sql(
            "CREATE FUNCTION "
            + function
            + "() RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog AS $noc_guard$"
            + FUNCTION_BODY
            + "$noc_guard$"
        )
    connection.exec_driver_sql(
        "CREATE TRIGGER "
        + quote(TRIGGER)
        + " BEFORE INSERT OR UPDATE ON "
        + qualified
        + " FOR EACH ROW EXECUTE FUNCTION "
        + function
        + "()"
    )


def uninstall(connection, table):
    """Pair metadata table teardown with its exact guard; never cascade dependencies."""
    if connection.dialect.name != "postgresql":
        return
    function, _ = _names(connection, table)
    if _existing(connection, function) is not None:
        # Refuse unexpected dependencies instead of deleting unrelated objects.
        connection.exec_driver_sql("DROP FUNCTION " + function + "()")
