"""SQLite development and PostgreSQL runtime database adapters."""
from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

DB_PATH = Path(os.getenv("HOLDING_SMART_DB", "holding_smart_dev.sqlite3"))

# One bounded PostgreSQL pool per application process. The configured maximum
# is per worker process, so deployment sizing must account for worker count.
_postgres_pool_lock = threading.Lock()
_postgres_pool = None
_postgres_pool_url: str | None = None


class DatabasePoolTimeout(RuntimeError):
    """A PostgreSQL connection was not available within the configured wait."""


def _postgres_pool_settings() -> dict[str, int | float]:
    def integer(name: str, default: int, minimum: int, maximum: int) -> int:
        raw = os.getenv(name, str(default)).strip()
        try:
            value = int(raw)
        except ValueError as exc:
            raise ValueError(f"{name} must be an integer") from exc
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    minimum = integer("HOLDING_SMART_DB_POOL_MIN_SIZE", 2, 0, 200)
    maximum = integer("HOLDING_SMART_DB_POOL_MAX_SIZE", 30, 1, 200)
    waiting = integer("HOLDING_SMART_DB_POOL_MAX_WAITING", 500, 1, 5000)
    timeout_raw = os.getenv("HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS", "20").strip()
    try:
        timeout = float(timeout_raw)
    except ValueError as exc:
        raise ValueError("HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS must be numeric") from exc
    if not 0.1 <= timeout <= 300:
        raise ValueError("HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS must be between 0.1 and 300")
    if minimum > maximum:
        raise ValueError("HOLDING_SMART_DB_POOL_MIN_SIZE cannot exceed MAX_SIZE")
    return {"min_size": minimum, "max_size": maximum, "max_waiting": waiting, "timeout": timeout}


def _get_postgres_pool(url: str | None = None):
    global _postgres_pool, _postgres_pool_url
    connection_string = (url or database_url()).strip()
    if not connection_string:
        raise RuntimeError("DATABASE_URL is required for PostgreSQL connections")
    with _postgres_pool_lock:
        if _postgres_pool is not None:
            if _postgres_pool_url != connection_string:
                raise RuntimeError(
                    "DATABASE_URL changed while the PostgreSQL pool was open; close the pool first"
                )
            return _postgres_pool
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL pooling requires psycopg[binary,pool]; install project dependencies."
            ) from exc
        settings = _postgres_pool_settings()
        pool = ConnectionPool(
            conninfo=connection_string,
            min_size=int(settings["min_size"]),
            max_size=int(settings["max_size"]),
            max_waiting=int(settings["max_waiting"]),
            timeout=float(settings["timeout"]),
            kwargs={"row_factory": dict_row},
            name="holding-smart-api",
            open=True,
        )
        _postgres_pool = pool
        _postgres_pool_url = connection_string
        return pool


def close_postgres_pool() -> None:
    """Close the process-local pool after the ASGI server drains requests."""
    global _postgres_pool, _postgres_pool_url
    with _postgres_pool_lock:
        pool = _postgres_pool
        _postgres_pool = None
        _postgres_pool_url = None
    if pool is not None:
        pool.close(timeout=5.0)


def postgres_pool_stats() -> dict[str, int | float] | None:
    """Return local pool counters for diagnostics/tests, never credentials."""
    with _postgres_pool_lock:
        pool = _postgres_pool
        return dict(pool.get_stats()) if pool is not None else None


def postgres_pool_capacity() -> int | None:
    """Return this process's configured maximum; deployment-wide total is per-worker."""
    with _postgres_pool_lock:
        return int(_postgres_pool.max_size) if _postgres_pool is not None else None


def database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    url = database_url().lower()
    return url.startswith("postgresql://") or url.startswith("postgres://")


class TransientTransactionError(RuntimeError):
    """A PostgreSQL transaction was aborted by a transient concurrency conflict."""

    RETRYABLE_SQLSTATES = frozenset({"40001", "40P01"})

    def __init__(self, sqlstate: str):
        if sqlstate not in self.RETRYABLE_SQLSTATES:
            raise ValueError("Unsupported transient transaction SQLSTATE")
        self.sqlstate = sqlstate
        super().__init__("PostgreSQL transaction aborted by a concurrency conflict")


class SQLiteConnection(sqlite3.Connection):
    """SQLite connection with the same commit/rollback/close lifecycle as PostgreSQL.

    sqlite3's built-in context manager commits or rolls back but deliberately
    leaves the connection open. Application services consistently use with
    connect(); closing here prevents leaked file handles, especially on
    Windows where an open database cannot be renamed or replaced.
    """

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class PostgresCursor:
    def __init__(self, connection: "PostgresConnection", cursor: Any):
        self._connection = connection
        self._cursor = cursor
        self._lastrowid_loaded = False
        self._lastrowid_value: int | None = None

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    @property
    def lastrowid(self) -> int | None:
        # Capture LASTVAL only once. Subsequent inserts (for example audit
        # records written after the business row) must not change this cursor's ID.
        if not self._lastrowid_loaded:
            row = self._connection._connection.execute(
                "SELECT LASTVAL() AS lastrowid"
            ).fetchone()
            self._lastrowid_value = int(row["lastrowid"]) if row else None
            self._lastrowid_loaded = True
        return self._lastrowid_value


class PostgresConnection:
    """Small DB-API adapter preserving the SQL interface used by app services.

    The application SQL uses qmark parameters and mapping-style rows. This
    adapter translates qmarks for psycopg 3 and exposes identity values through
    PostgreSQL LASTVAL(). Database schema changes are managed only by migrations.
    """

    def __init__(self, url: str, *, pool=None, connection=None):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL support requires psycopg[binary,pool]; install project dependencies."
            ) from exc
        self._psycopg = psycopg
        self._pool = pool
        self._released = False
        self._connection = (
            connection if connection is not None
            else psycopg.connect(url, row_factory=dict_row)
        )

    @staticmethod
    def _sql(statement: str) -> str:
        # Application statements do not contain literal question marks.
        return statement.replace("?", "%s")

    @staticmethod
    def _raise_if_transient(exc: BaseException) -> None:
        sqlstate = getattr(exc, "sqlstate", None)
        if sqlstate in TransientTransactionError.RETRYABLE_SQLSTATES:
            # Never replay an endpoint body here: the adapter cannot know
            # whether its business operation is idempotent.
            raise TransientTransactionError(sqlstate) from exc

    def execute(self, statement: str, parameters: Iterable[Any] | None = None):
        normalized = statement.strip().upper()
        if normalized == "BEGIN IMMEDIATE":
            # psycopg opens a transaction on the next statement. Row-level
            # SELECT ... FOR UPDATE statements provide the required write lock.
            return PostgresCursor(self, self._connection.execute("SELECT 1"))
        try:
            if parameters is None:
                cursor = self._connection.execute(self._sql(statement))
            else:
                cursor = self._connection.execute(self._sql(statement), tuple(parameters))
            return PostgresCursor(self, cursor)
        except self._psycopg.errors.UniqueViolation as exc:
            raise sqlite3.IntegrityError("UNIQUE constraint failed") from exc
        except self._psycopg.Error as exc:
            self._raise_if_transient(exc)
            raise

    def executemany(self, statement: str, parameters: Iterable[Iterable[Any]]):
        try:
            cursor = self._connection.cursor()
            cursor.executemany(self._sql(statement), parameters)
            return PostgresCursor(self, cursor)
        except self._psycopg.errors.UniqueViolation as exc:
            raise sqlite3.IntegrityError("UNIQUE constraint failed") from exc
        except self._psycopg.Error as exc:
            self._raise_if_transient(exc)
            raise

    def executescript(self, _script: str):
        raise RuntimeError(
            "Runtime schema creation is disabled for PostgreSQL; apply versioned migrations."
        )

    def commit(self) -> None:
        """Commit the current transaction and translate aborted concurrency commits."""
        try:
            self._connection.commit()
        except self._psycopg.Error as exc:
            # A failed COMMIT must still leave the connection clean before close.
            try:
                self._connection.rollback()
            except Exception:
                pass
            self._raise_if_transient(exc)
            raise

    def rollback(self) -> None:
        """Roll back the current transaction using the DB-API connection contract."""
        self._connection.rollback()

    def close(self) -> None:
        """Return a pooled connection safely, or close an isolated one-off connection."""
        if self._released:
            return
        self._released = True
        if self._pool is None:
            self._connection.close()
            return
        try:
            status = getattr(
                getattr(self._connection, "info", None),
                "transaction_status",
                0,
            )
            if status is not None and int(status) != 0:  # psycopg IDLE == 0
                self._connection.rollback()
            self._pool.putconn(self._connection)
        except Exception:
            try:
                self._connection.close()
            except Exception:
                pass

    def __enter__(self) -> "PostgresConnection":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is None:
                self.commit()
            else:
                try:
                    self._connection.rollback()
                except Exception:
                    # Preserve the original transaction failure; closing below
                    # remains the final cleanup boundary.
                    pass
                if isinstance(exc_value, self._psycopg.Error):
                    self._raise_if_transient(exc_value)
        finally:
            # Return pooled API connections through the adapter's safe release
            # path; explicit management connections are still closed directly.
            self.close()
        return False


def connect(url: str | None = None):
    # Explicit URLs are reserved for isolated management/provisioning commands;
    # normal API traffic always uses the bounded process-local pool.
    if url:
        return PostgresConnection(url)
    if is_postgres():
        pool = _get_postgres_pool(database_url())
        try:
            from psycopg_pool import PoolTimeout, TooManyRequests
            connection = pool.getconn()
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL pooling requires psycopg[binary,pool]; install project dependencies."
            ) from exc
        except (PoolTimeout, TooManyRequests) as exc:
            raise DatabasePoolTimeout(
                "PostgreSQL connection pool is busy; retry with the same idempotency key."
            ) from exc
        try:
            return PostgresConnection(database_url(), pool=pool, connection=connection)
        except Exception:
            try:
                pool.putconn(connection)
            except Exception:
                try:
                    connection.close()
                except Exception:
                    pass
            raise

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30, factory=SQLiteConnection)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def initialize() -> None:
    if is_postgres():
        migration_url = os.getenv("MIGRATIONS_DATABASE_URL", "").strip()
        if migration_url:
            from migrations.runner import upgrade_database
            upgrade_database(migration_url)
        else:
            # Runtime app credentials are intentionally not schema owners.
            # Deployment/bootstrap applies migrations before the API starts.
            with connect() as db:
                row = db.execute(
                    "SELECT to_regclass('public.schema_migrations') AS migration_table"
                ).fetchone()
                if not row or not row["migration_table"]:
                    raise RuntimeError(
                        "PostgreSQL schema is not initialized. Run the migration bootstrap "
                        "with MIGRATIONS_DATABASE_URL before starting the API."
                    )
        return

    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contracts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            contract_number TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK(status IN ('draft','review','approved','archived')),
            archive_status TEXT NOT NULL DEFAULT 'active'
                CHECK(archive_status IN ('active','archived')),
            archived_at TEXT,
            archived_by TEXT,
            current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version > 0),
            approved_version INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, contract_number)
        );
        """)
        contract_columns = {
            "contract_type": "TEXT NOT NULL DEFAULT 'other'",
            "counterparty_name": "TEXT NOT NULL DEFAULT ''",
            "counterparty_registration_no": "TEXT NOT NULL DEFAULT ''",
            "responsible_person": "TEXT NOT NULL DEFAULT ''",
            "amount_minor": "INTEGER",
            "currency": "TEXT NOT NULL DEFAULT 'IRR'",
            "start_date": "TEXT",
            "end_date": "TEXT",
            "notes": "TEXT NOT NULL DEFAULT ''",
            "archive_status": "TEXT NOT NULL DEFAULT 'active' CHECK(archive_status IN ('active','archived'))",
            "archived_at": "TEXT",
            "archived_by": "TEXT",
        }
        existing_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contracts)")
        }
        for column, definition in contract_columns.items():
            if column not in existing_columns:
                db.execute(f"ALTER TABLE contracts ADD COLUMN {column} {definition}")
        # Preserve legacy archive records while moving their archive state out of lifecycle status.
        db.execute(
            """UPDATE contracts
               SET archive_status='archived',
                   status=CASE WHEN approved_version=current_version THEN 'approved' ELSE status END
               WHERE status='archived'"""
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contracts_company_type_status "
            "ON contracts(company_id, contract_type, status, id DESC)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contracts_company_end_date "
            "ON contracts(company_id, end_date)"
        )
