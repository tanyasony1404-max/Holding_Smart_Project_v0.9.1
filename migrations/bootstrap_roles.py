"""Provision PostgreSQL bootstrap, migration, lookup and account-provisioning roles.

The API process never receives bootstrap, migration or account-provisioning credentials.
"""
from __future__ import annotations

import os
import sys

import psycopg
from psycopg import sql


APP_ROLE = "holding_app"
MIGRATOR_ROLE = "holding_migrator"
AUTH_LOOKUP_ROLE = "holding_auth_lookup"
PROVISIONER_ROLE = "holding_provisioner"


def _ensure_role(db, role: str, password: str | None, *, login: bool, bypass_rls: bool) -> None:
    exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
    options = [
        "LOGIN" if login else "NOLOGIN",
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOREPLICATION",
        "BYPASSRLS" if bypass_rls else "NOBYPASSRLS",
    ]
    if password is not None:
        options.append("PASSWORD " + sql.Literal(password).as_string(db))
    statement = sql.SQL("{} ROLE {} WITH " + " ".join(options)).format(
        sql.SQL("ALTER" if exists else "CREATE"),
        sql.Identifier(role),
    )
    db.execute(statement)


def provision_roles() -> None:
    admin_url = os.getenv("DATABASE_ADMIN_URL", "").strip()
    app_password = os.getenv("POSTGRES_APP_PASSWORD", "")
    migrator_password = os.getenv("POSTGRES_MIGRATOR_PASSWORD", "")
    provisioner_password = os.getenv("POSTGRES_PROVISIONER_PASSWORD", "")
    migrations_url = os.getenv("MIGRATIONS_DATABASE_URL", "").strip()
    provisioner_url = os.getenv("DATABASE_PROVISIONER_URL", "").strip()
    rls_secret = os.getenv("HOLDING_RLS_SECRET", "")

    if (
        not admin_url
        or len(app_password) < 24
        or len(migrator_password) < 24
        or len(provisioner_password) < 24
    ):
        raise RuntimeError(
            "Database administrator URL and distinct app, migrator and provisioner "
            "passwords of at least 24 characters are required."
        )
    if not migrations_url or not provisioner_url or len(rls_secret) < 64:
        raise RuntimeError(
            "MIGRATIONS_DATABASE_URL, DATABASE_PROVISIONER_URL and an "
            "HOLDING_RLS_SECRET of at least 64 characters are required."
        )

    with psycopg.connect(admin_url) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        database_name = db.execute("SELECT current_database()").fetchone()[0]

        _ensure_role(db, APP_ROLE, app_password, login=True, bypass_rls=False)
        _ensure_role(db, MIGRATOR_ROLE, migrator_password, login=True, bypass_rls=False)
        _ensure_role(db, PROVISIONER_ROLE, provisioner_password, login=True, bypass_rls=True)
        _ensure_role(db, AUTH_LOOKUP_ROLE, None, login=False, bypass_rls=True)

        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}, {}, {}").format(
                sql.Identifier(database_name),
                sql.Identifier(APP_ROLE),
                sql.Identifier(MIGRATOR_ROLE),
                sql.Identifier(PROVISIONER_ROLE),
                sql.Identifier(AUTH_LOOKUP_ROLE),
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
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}, {}, {}").format(
                sql.Identifier(APP_ROLE),
                sql.Identifier(PROVISIONER_ROLE),
                sql.Identifier(AUTH_LOOKUP_ROLE),
            )
        )
        db.execute(
            sql.SQL("GRANT {} TO {}").format(
                sql.Identifier(AUTH_LOOKUP_ROLE),
                sql.Identifier(MIGRATOR_ROLE),
            )
        )

        # Default privileges grant baseline business DML to the API role.
        # Migration 006 narrows auth table grants after applying its policies.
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
        db.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT USAGE, SELECT ON SEQUENCES TO {}"
            ).format(sql.Identifier(MIGRATOR_ROLE), sql.Identifier(PROVISIONER_ROLE))
        )

    from migrations.runner import upgrade_database
    upgrade_database(migrations_url)

    with psycopg.connect(admin_url) as db:
        db.execute(
            """INSERT INTO holding_private.rls_secrets(id, secret)
               VALUES(1, %s)
               ON CONFLICT(id) DO UPDATE SET secret=EXCLUDED.secret""",
            (rls_secret.encode("utf-8"),),
        )

        # The private schema is created by migration 003; grant its rights after migrations.
        db.execute(
            sql.SQL("GRANT USAGE, CREATE ON SCHEMA holding_private TO {}").format(
                sql.Identifier(AUTH_LOOKUP_ROLE)
            )
        )

        # SECURITY DEFINER lookup functions use this non-login BYPASSRLS owner.
        db.execute(
            sql.SQL("GRANT SELECT ON auth_users, company_memberships, auth_sessions TO {}").format(
                sql.Identifier(AUTH_LOOKUP_ROLE)
            )
        )
        db.execute(
            sql.SQL("GRANT UPDATE (revoked_at) ON auth_sessions TO {}").format(
                sql.Identifier(AUTH_LOOKUP_ROLE)
            )
        )
        db.execute(
            sql.SQL("GRANT SELECT ON holding_private.rls_secrets TO {}").format(
                sql.Identifier(AUTH_LOOKUP_ROLE)
            )
        )

        # Public API cannot enumerate users, administer memberships, or inspect sessions.
        db.execute("REVOKE ALL ON auth_users FROM holding_app")
        db.execute("REVOKE ALL ON company_memberships FROM holding_app")
        db.execute("GRANT SELECT ON company_memberships TO holding_app")
        db.execute("REVOKE ALL ON auth_sessions FROM holding_app")
        db.execute("GRANT INSERT ON auth_sessions TO holding_app")
        db.execute("REVOKE ALL ON holding_private.rls_secrets FROM holding_app")

        # Local account administration runs through DATABASE_PROVISIONER_URL only.
        db.execute("REVOKE ALL ON auth_users, company_memberships FROM holding_provisioner")
        db.execute("GRANT SELECT, INSERT ON auth_users, company_memberships TO holding_provisioner")
        # auth_users.id is generated by a single identity sequence.
        # Do not grant the provisioner access to unrelated business sequences.
        auth_user_sequence = db.execute(
            "SELECT pg_get_serial_sequence('public.auth_users','id')"
        ).fetchone()[0]
        if not auth_user_sequence:
            raise RuntimeError("The auth_users identity sequence could not be resolved.")
        sequence_parts = auth_user_sequence.split(".")
        if len(sequence_parts) != 2:
            raise RuntimeError("Unexpected qualified auth_users sequence name.")
        db.execute(
            sql.SQL("GRANT USAGE, SELECT ON SEQUENCE {} TO {}").format(
                sql.Identifier(*sequence_parts),
                sql.Identifier(PROVISIONER_ROLE),
            )
        )

        # Preserve append-only audit rights for the runtime role.
        db.execute("REVOKE UPDATE, DELETE ON audit_events FROM holding_app")
        db.execute("REVOKE UPDATE, DELETE ON contract_documents FROM holding_app")

    print("PostgreSQL bootstrap, migration, auth-lookup and account-provisioner roles are ready.")
    print("The API role cannot read password hashes or sessions and cannot create accounts.")
    print("Account provisioning uses the separate DATABASE_PROVISIONER_URL.")


if __name__ == "__main__":
    try:
        provision_roles()
    except Exception as exc:
        print(f"PostgreSQL role provisioning failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
