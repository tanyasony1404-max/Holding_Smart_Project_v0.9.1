"""PostgreSQL 16 encrypted backup and guarded restore drill.

This test uses the real pg_dump/pg_restore binaries from the PostgreSQL 16
maintenance image. It backs up the migrated application database, restores it
into an isolated database, checks RLS state, then restores the encrypted
pre-restore safety copy into a second isolated database.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

pytestmark = pytest.mark.skipif(
    not (
        os.getenv("DATABASE_ADMIN_URL")
        and os.getenv("HOLDING_PG_DUMP_BIN")
        and os.getenv("HOLDING_PG_RESTORE_BIN")
    ),
    reason="Requires the dedicated PostgreSQL 16 maintenance-tool integration job.",
)


def _database_url(base_url: str, database_name: str) -> str:
    parsed = urlsplit(base_url)
    return urlunsplit(
        (parsed.scheme, parsed.netloc, "/" + database_name, parsed.query, parsed.fragment)
    )


def _create_database(admin_url: str, database_name: str) -> None:
    import psycopg
    from psycopg import sql

    with psycopg.connect(admin_url, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))


def _drop_database(admin_url: str, database_name: str) -> None:
    import psycopg
    from psycopg import sql

    with psycopg.connect(admin_url, autocommit=True) as db:
        db.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(database_name)
            )
        )


def _scalar(database_url: str, statement: str):
    import psycopg

    with psycopg.connect(database_url) as db:
        return db.execute(statement).fetchone()[0]


def test_encrypted_postgres_backup_restore_and_pre_restore_recovery(tmp_path: Path):
    import psycopg

    from scripts.pg_maintenance import (
        MAGIC,
        create_encrypted_backup,
        restore_encrypted_backup,
    )

    admin_url = os.environ["DATABASE_ADMIN_URL"]
    source_url = admin_url
    token = uuid.uuid4().hex[:12]
    target_name = f"hs_restore_target_{token}"
    recovery_name = f"hs_restore_recovery_{token}"
    target_url = _database_url(admin_url, target_name)
    recovery_url = _database_url(admin_url, recovery_name)

    source_backup = tmp_path / "source-application-backup.pgdump.enc"
    pre_restore_backup = tmp_path / "pre-restore-safety-backup.pgdump.enc"
    recovery_safety_backup = tmp_path / "recovery-target-safety-backup.pgdump.enc"
    key = os.urandom(32)
    marker = f"pre-restore-marker-{uuid.uuid4().hex}"

    created: list[str] = []
    try:
        # The source must be the migrated application database, not an empty
        # fixture database. RLS settings and policies are checked after restore.
        with psycopg.connect(source_url) as source:
            contract_table = source.execute(
                "SELECT to_regclass('public.contracts')"
            ).fetchone()[0]
            assert contract_table is not None, "Source database is not migrated"
            source_rls = source.execute(
                """
                SELECT relrowsecurity, relforcerowsecurity
                FROM pg_class
                WHERE oid='public.contracts'::regclass
                """
            ).fetchone()
            assert source_rls == (True, True), (
                "Source contracts table must have RLS enabled and forced"
            )
            source_policy_count = source.execute(
                """
                SELECT COUNT(*) FROM pg_policies
                WHERE schemaname='public' AND tablename='contracts'
                """
            ).fetchone()[0]
            assert source_policy_count > 0, "Source contracts table has no RLS policies"

        create_encrypted_backup(source_url, source_backup, key)
        assert source_backup.is_file()
        encrypted_source = source_backup.read_bytes()
        assert encrypted_source.startswith(MAGIC)
        assert b"CREATE TABLE public.contracts" not in encrypted_source

        _create_database(admin_url, target_name)
        created.append(target_name)
        _create_database(admin_url, recovery_name)
        created.append(recovery_name)

        with psycopg.connect(target_url) as target:
            target.execute(
                """
                CREATE TABLE public.pre_restore_marker (
                    marker TEXT PRIMARY KEY
                )
                """
            )
            target.execute(
                "INSERT INTO public.pre_restore_marker(marker) VALUES (%s)",
                (marker,),
            )

        # A restore must create and encrypt a safety backup of the current
        # target before applying the source snapshot.
        restore_encrypted_backup(
            source_backup,
            target_url,
            pre_restore_backup,
            confirm_overwrite=True,
            key=key,
        )
        assert pre_restore_backup.is_file()
        assert pre_restore_backup.read_bytes().startswith(MAGIC)
        assert marker.encode("utf-8") not in pre_restore_backup.read_bytes()

        with psycopg.connect(target_url) as restored:
            assert restored.execute(
                "SELECT to_regclass('public.contracts')"
            ).fetchone()[0] is not None
            restored_rls = restored.execute(
                """
                SELECT relrowsecurity, relforcerowsecurity
                FROM pg_class
                WHERE oid='public.contracts'::regclass
                """
            ).fetchone()
            assert restored_rls == (True, True)
            restored_policy_count = restored.execute(
                """
                SELECT COUNT(*) FROM pg_policies
                WHERE schemaname='public' AND tablename='contracts'
                """
            ).fetchone()[0]
            assert restored_policy_count == source_policy_count

        # Prove the encrypted pre-restore backup is itself recoverable by
        # restoring it into a second isolated database.
        restore_encrypted_backup(
            pre_restore_backup,
            recovery_url,
            recovery_safety_backup,
            confirm_overwrite=True,
            key=key,
        )
        assert recovery_safety_backup.is_file()
        recovered_marker = _scalar(
            recovery_url,
            "SELECT marker FROM public.pre_restore_marker",
        )
        assert recovered_marker == marker
    finally:
        for database_name in reversed(created):
            _drop_database(admin_url, database_name)
