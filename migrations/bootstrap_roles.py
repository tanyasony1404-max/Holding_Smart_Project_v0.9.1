"""Provision separate PostgreSQL migration-owner and application roles.

This command must run with a bootstrap/admin connection during first deployment.
The API process never receives the bootstrap administrator credentials.
"""
from __future__ import annotations

import os
import sys

import psycopg
from psycopg import sql


APP_ROLE = "holding_app"
MIGRATOR_ROLE = "holding_migrator"


def provision_roles() -> None:
    admin_url = os.getenv("DATABASE_ADMIN_URL", "").strip()
    app_password = os.getenv("POSTGRES_APP_PASSWORD", "")
    migrator_password = os.getenv("POSTGRES_MIGRATOR_PASSWORD", "")
    migrations_url = os.getenv("MIGRATIONS_DATABASE_URL", "").strip()
    rls_secret = os.getenv("HOLDING_RLS_SECRET", "")
    if not admin_url or len(app_password) < 24 or len(migrator_password) < 24:

        raise RuntimeError(
            "DATABASE_ADMIN_URL, POSTGRES_APP_PASSWORD and POSTGRES_MIGRATOR_PASSWORD "
            "must be configured; role passwords must be at least 24 characters."
        )
    if not migrations_url or len(rls_secret) < 64:
        raise RuntimeError(
            "MIGRATIONS_DATABASE_URL and a HOLDING_RLS_SECRET of at least 64 characters are required."
        )

    with psycopg.connect(admin_url) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        database_name = db.execute("SELECT current_database()").fetchone()[0]

        for role, password in (
            (APP_ROLE, app_password),
            (MIGRATOR_ROLE, migrator_password),
        ):
            exists = db.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
            ).fetchone()
            if exists:
                statement = sql.SQL(
                    "ALTER ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal(password))
            else:
                statement = sql.SQL(
                    "CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal(password))
            db.execute(statement)

        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                sql.Identifier(database_name),
                sql.Identifier(APP_ROLE),
                sql.Identifier(MIGRATOR_ROLE),
            )
        )
        db.execute(
            sql.SQL("GRANT CREATE ON DATABASE {} TO {}").format(
                sql.Identifier(database_name),
                sql.Identifier(MIGRATOR_ROLE),
            )
        )
        db.execute(
            sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                sql.Identifier(MIGRATOR_ROLE)
            )
        )
        db.execute(
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                sql.Identifier(APP_ROLE)
            )
        )

        # Apply privileges to future objects owned by the migration role.
        db.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
            ).format(sql.Identifier(MIGRATOR_ROLE), sql.Identifier(APP_ROLE))
        )
        db.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT USAGE, SELECT ON SEQUENCES TO {}"
            ).format(sql.Identifier(MIGRATOR_ROLE), sql.Identifier(APP_ROLE))
        )

        # Also grant on already-created objects when this command is rerun.
        db.execute(
            sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(
                sql.Identifier(APP_ROLE)
            )
        )
        db.execute(
            sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(
                sql.Identifier(APP_ROLE)
            )
        )

    # Apply migrations as the non-superuser owner, then seed the private RLS key
    # through the bootstrap connection. The app role cannot read this schema.
    from migrations.runner import upgrade_database
    upgrade_database(migrations_url)

    with psycopg.connect(admin_url) as db:
        db.execute(
            """INSERT INTO holding_private.rls_secrets(id, secret)
               VALUES(1, %s)
               ON CONFLICT(id) DO UPDATE SET secret=EXCLUDED.secret""",
            (rls_secret.encode("utf-8"),),
        )
        # Tighten identity and audit tables beyond the general business DML grant.
        db.execute("REVOKE UPDATE, DELETE ON auth_users, company_memberships FROM holding_app")
        db.execute("REVOKE UPDATE, DELETE ON auth_sessions FROM holding_app")
        db.execute("GRANT UPDATE (revoked_at) ON auth_sessions TO holding_app")
        db.execute("REVOKE UPDATE, DELETE ON audit_events FROM holding_app")
        db.execute("REVOKE ALL ON holding_private.rls_secrets FROM holding_app")

    print("PostgreSQL application and migration roles are provisioned.")
    print("Schema migrations are applied by the non-superuser migrator role.")
    print("The runtime application role is not a superuser and does not own tables.")


if __name__ == "__main__":
    try:
        provision_roles()
    except Exception as exc:
        print(f"PostgreSQL role provisioning failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
