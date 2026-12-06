"""Checksum-verified PostgreSQL SQL migration runner."""
from __future__ import annotations

import hashlib
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS_DIR = Path(__file__).parent / "versions"
MIGRATION_LOCK_ID = 81372491026


def upgrade_database(url: str | None = None) -> list[str]:
    """Apply ordered SQL migrations once, failing if an applied file changes."""
    url = url or __import__("os").getenv("MIGRATIONS_DATABASE_URL") or __import__("os").getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("MIGRATIONS_DATABASE_URL or DATABASE_URL must be configured.")
    applied_now: list[str] = []
    with psycopg.connect(url, row_factory=dict_row) as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
        db.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                checksum_sha256 TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.commit()

    migrations = sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))
    with psycopg.connect(url, row_factory=dict_row) as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
        for path in migrations:
            sql = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            existing = db.execute(
                "SELECT checksum_sha256 FROM schema_migrations WHERE version=%s",
                (path.name,),
            ).fetchone()
            if existing:
                if existing["checksum_sha256"] != checksum:
                    raise RuntimeError(
                        f"Applied migration {path.name} has changed; create a new migration."
                    )
                continue

            # psycopg's simple-query protocol accepts the complete trusted
            # migration file, including trigger/function definitions.
            db.execute(sql, prepare=False)
            db.execute(
                "INSERT INTO schema_migrations(version,checksum_sha256) VALUES(%s,%s)",
                (path.name, checksum),
            )
            applied_now.append(path.name)
    return applied_now
