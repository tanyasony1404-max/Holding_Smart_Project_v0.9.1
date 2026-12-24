"""Checksum-verified PostgreSQL SQL migration runner."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterable

MIGRATIONS_DIR = Path(__file__).parent / "versions"
MIGRATION_LOCK_ID = 81372491026
_MIGRATION_NAME_RE = re.compile(r"^(?P<sequence>[0-9]{3})_[a-z0-9][a-z0-9_]*\.sql$")


def validate_migration_catalog(
    migration_paths: Iterable[Path], applied_versions: Iterable[str]
) -> list[Path]:
    """Reject deleted/renamed applied migrations and ambiguous sequence numbers.

    A migration file is part of the database's durable schema history. Renaming or
    deleting an applied file must not make the runner silently forget that history.
    """
    paths = sorted((Path(path) for path in migration_paths), key=lambda path: path.name)
    sequences: dict[str, str] = {}
    invalid_names: list[str] = []
    for path in paths:
        match = _MIGRATION_NAME_RE.fullmatch(path.name)
        if match is None:
            invalid_names.append(path.name)
            continue
        sequence = match.group("sequence")
        previous = sequences.get(sequence)
        if previous is not None:
            raise RuntimeError(
                f"Duplicate migration sequence {sequence}: {previous} and {path.name}. "
                "Reconcile migration order before running database upgrades."
            )
        sequences[sequence] = path.name
    if invalid_names:
        raise RuntimeError(
            "Invalid migration filename(s): " + ", ".join(sorted(invalid_names))
        )

    available = {path.name for path in paths}
    missing = sorted(set(applied_versions) - available)
    if missing:
        raise RuntimeError(
            "Applied migration file(s) are missing from this source tree: "
            + ", ".join(missing)
            + ". Restore the exact historical files or create a reviewed, forward-only "
              "migration; do not rename or replace an applied migration."
        )

    # Never introduce an unapplied lower-numbered migration after a higher one
    # has already been recorded. This catches independently developed PRs that
    # arrive late with a backfilled sequence (for example 044 after 045).
    applied_sequences = [
        int(_MIGRATION_NAME_RE.fullmatch(name).group("sequence"))
        for name in set(applied_versions)
    ]
    if applied_sequences:
        highest_applied = max(applied_sequences)
        late_pending = [
            path.name
            for path in paths
            if int(_MIGRATION_NAME_RE.fullmatch(path.name).group("sequence")) <= highest_applied
            and path.name not in set(applied_versions)
        ]
        if late_pending:
            raise RuntimeError(
                "Unapplied migration(s) would run behind already-applied sequence "
                f"{highest_applied:03d}: " + ", ".join(late_pending)
                + ". Reconcile branch order and create a new forward-only migration; "
                  "do not backfill an earlier sequence after deployment."
            )
    return paths


def upgrade_database(url: str | None = None) -> list[str]:
    """Apply ordered SQL migrations once, failing on history or checksum drift."""
    # Keep the catalog validator importable in local environments that do not have
    # the PostgreSQL driver installed; the driver is required only for an upgrade.
    import psycopg
    from psycopg.rows import dict_row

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

    with psycopg.connect(url, row_factory=dict_row) as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
        applied_rows = db.execute("SELECT version FROM schema_migrations").fetchall()
        migrations = validate_migration_catalog(
            MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"),
            (row["version"] for row in applied_rows),
        )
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
