"""Least-privilege runtime role in the explicitly generated isolated DB only."""

import re, subprocess, sys
from pathlib import Path
from validate_config import validate

ROOT = Path(__file__).resolve().parents[2]


def sms_opt_out_acl_sql():
    return '\n'.join(
        f"DO $$ BEGIN IF to_regprocedure('public.{signature}') IS NOT NULL THEN REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC; IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_app') THEN GRANT EXECUTE ON FUNCTION public.{signature} TO noc_app; END IF; IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_sms_gateway_access') THEN GRANT EXECUTE ON FUNCTION public.{signature} TO noc_sms_gateway_access; END IF; END IF; END $$;"
        for signature in ('noc_sms_enforce_opt_out(text,timestamptz)', 'noc_sms_enforce_opt_out(text,timestamptz,text)'))


def support_function_acl_sql():
    # pg_restore --no-privileges recreates default PUBLIC function execution.
    # Restore only the existing capability boundaries, never broad function grants.
    signatures = [
        "noc_support_submit(text,text,text,text,text)",
        "noc_support_start(text,text,text,text)",
        "noc_support_session(text)",
        "noc_support_verify(text,text)",
        "noc_support_message(text,text,text,text)",
        "noc_support_request_code(text,text)",
        "noc_support_handoff(text,text,text)",
        "noc_support_public_options()",
    ]
    support_acl = "\n".join(
        f"DO $$ BEGIN IF to_regprocedure('public.{signature}') IS NOT NULL THEN REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC; IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='noc_signup') THEN GRANT EXECUTE ON FUNCTION public.{signature} TO noc_signup; END IF; END IF; END $$;"
        for signature in signatures
    )
    support_acl += "\nDO $$ BEGIN IF to_regprocedure('public.noc_support_verify(text,text)') IS NOT NULL THEN GRANT EXECUTE ON FUNCTION public.noc_support_verify(text,text) TO noc_app; END IF; END $$;"
    support_acl += "\nDO $$ BEGIN IF to_regprocedure('public.noc_support_activity_immutable()') IS NOT NULL THEN REVOKE ALL ON FUNCTION public.noc_support_activity_immutable() FROM PUBLIC; END IF; END $$;"
    return support_acl


def runtime_role_sql(password, owner="noc_test"):
    if not re.fullmatch("[a-f0-9]{48}", password):
        raise ValueError("Generated isolated runtime password required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", owner):
        raise ValueError("Validated migration owner required")
    support_acl = support_function_acl_sql()+'\n'+sms_opt_out_acl_sql()
    # Generated hex is validated before literal interpolation; never put it in argv/logs.
    return f"""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='noc_app') THEN CREATE ROLE noc_app LOGIN; END IF; END $$;
DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname='noc_app') THEN RAISE EXCEPTION 'Unexpected runtime role membership'; END IF; END $$;
ALTER ROLE noc_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}';
GRANT CONNECT ON DATABASE nwo_noc TO noc_app;
REVOKE TEMPORARY ON DATABASE nwo_noc FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO noc_app;
DO $$ BEGIN IF EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='noc_analytics') THEN GRANT USAGE ON SCHEMA noc_analytics TO noc_app; GRANT SELECT ON ALL TABLES IN SCHEMA noc_analytics TO noc_app; END IF; IF EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='noc_public_status') THEN GRANT USAGE ON SCHEMA noc_public_status TO noc_app; GRANT SELECT ON ALL TABLES IN SCHEMA noc_public_status TO noc_app; END IF; END $$;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO noc_app;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO noc_app;
-- pg_restore --no-privileges intentionally omits ACLs; reapply the one-way boundary.
DO $$ BEGIN IF to_regprocedure('public.noc_sms_enforce_opt_out(text,timestamptz)') IS NOT NULL THEN REVOKE ALL ON FUNCTION public.noc_sms_enforce_opt_out(text,timestamptz) FROM PUBLIC; GRANT EXECUTE ON FUNCTION public.noc_sms_enforce_opt_out(text,timestamptz) TO noc_app; END IF; END $$;
DO $$ BEGIN IF to_regprocedure('public.noc_slack_interaction_allowed(text,text,text,integer)') IS NOT NULL THEN REVOKE ALL ON FUNCTION public.noc_slack_interaction_allowed(text,text,text,integer) FROM PUBLIC; GRANT EXECUTE ON FUNCTION public.noc_slack_interaction_allowed(text,text,text,integer) TO noc_app; END IF; END $$;
{support_acl}
ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO noc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT USAGE,SELECT ON SEQUENCES TO noc_app;
"""


def main(state):
    values = validate(Path(state) / "acceptance.env")
    sql = runtime_role_sql(values["APP_DATABASE_PASSWORD"])
    result = subprocess.run(
        [
            str(ROOT / "scripts/release/manage.sh"),
            str(state),
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "noc_test",
            "-d",
            "nwo_noc",
            "-v",
            "ON_ERROR_STOP=1",
        ],
        input=sql,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(
            "Isolated runtime-role bootstrap failed; retain state and inspect database permissions"
        )
    print(
        "Isolated noc_app runtime role prepared without schema/role administration privileges"
    )


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ['--capability-acls']:
            print(support_function_acl_sql()+'\n'+sms_opt_out_acl_sql())
        else:
            main(sys.argv[1])
    except (ValueError, KeyError, OSError, IndexError):
        raise SystemExit(
            "Runtime database preparation rejected; verify generated isolated configuration. No credentials are logged."
        )
