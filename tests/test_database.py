import sqlite3

import pytest

from app import database


def test_sqlite_context_manager_commits_and_closes_file_handle(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = tmp_path / "context-managed.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", path)
    connection = database.connect()

    with connection as db:
        db.execute("CREATE TABLE sample(value TEXT NOT NULL)")
        db.execute("INSERT INTO sample(value) VALUES(?)", ("committed",))

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")

    with database.connect() as db:
        assert db.execute("SELECT value FROM sample").fetchone()["value"] == "committed"

    # Windows refuses to rename a file while any SQLite connection still holds it.
    renamed = tmp_path / "context-managed-renamed.sqlite3"
    path.rename(renamed)
    assert renamed.is_file()


def test_sqlite_context_manager_rolls_back_and_closes_on_error(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = tmp_path / "rollback.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", path)
    with database.connect() as setup:
        setup.execute("CREATE TABLE sample(value TEXT NOT NULL)")

    connection = database.connect()
    with pytest.raises(RuntimeError, match="rollback-test"):
        with connection as db:
            db.execute("INSERT INTO sample(value) VALUES(?)", ("not-committed",))
            raise RuntimeError("rollback-test")

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")

    with database.connect() as db:
        row = db.execute("SELECT value FROM sample").fetchone()
        assert row is None


def test_sqlite_initialize_separates_legacy_archive_state(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = tmp_path / "legacy-archive.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", path)
    with database.connect() as db:
        db.execute("""CREATE TABLE contracts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            contract_number TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            current_version INTEGER NOT NULL DEFAULT 1,
            approved_version INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, contract_number)
        )""")
        db.execute(
            "INSERT INTO contracts(company_id,contract_number,title,status,current_version,approved_version) "
            "VALUES('legacy-co','LEG-1','قرارداد قدیمی','archived',2,2)"
        )

    database.initialize()

    with database.connect() as db:
        row = db.execute(
            "SELECT status,archive_status,archived_at,archived_by "
            "FROM contracts WHERE contract_number='LEG-1'"
        ).fetchone()
        assert row["status"] == "approved"
        assert row["archive_status"] == "archived"
        assert row["archived_at"] is None
        assert row["archived_by"] is None

class _FakePsycopgError(Exception):
    def __init__(self, sqlstate: str):
        self.sqlstate = sqlstate
        super().__init__(f"postgres error {sqlstate}")


class _FakeUniqueViolation(_FakePsycopgError):
    pass


class _FakePsycopgErrors:
    UniqueViolation = _FakeUniqueViolation


class _FakePsycopg:
    Error = _FakePsycopgError
    errors = _FakePsycopgErrors


class _FakePostgresCursor:
    rowcount = 0

    def __init__(self, connection):
        self.connection = connection

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def executemany(self, _statement, _parameters):
        if self.connection.execute_error is not None:
            raise self.connection.execute_error
        return self


class _FakePostgresConnection:
    def __init__(self, execute_error=None, commit_error=None):
        self.execute_error = execute_error
        self.commit_error = commit_error
        self.rollback_count = 0
        self.close_count = 0

    def execute(self, _statement, _parameters=None):
        if self.execute_error is not None:
            raise self.execute_error
        return _FakePostgresCursor(self)

    def cursor(self):
        return _FakePostgresCursor(self)

    def commit(self):
        if self.commit_error is not None:
            raise self.commit_error

    def rollback(self):
        self.rollback_count += 1

    def close(self):
        self.close_count += 1


def _fake_postgres_adapter(connection):
    from app.database import PostgresConnection

    adapter = PostgresConnection.__new__(PostgresConnection)
    adapter._psycopg = _FakePsycopg
    adapter._connection = connection
    adapter._pool = None
    adapter._released = False
    return adapter


@pytest.mark.parametrize("sqlstate", ["40001", "40P01"])
@pytest.mark.parametrize("operation", ["execute", "executemany"])
def test_postgres_query_serialization_and_deadlock_errors_are_translated_and_rolled_back(sqlstate, operation):
    from app.database import TransientTransactionError

    underlying = _FakePostgresConnection(execute_error=_FakePsycopgError(sqlstate))
    adapter = _fake_postgres_adapter(underlying)

    with pytest.raises(TransientTransactionError) as raised:
        with adapter as db:
            if operation == "execute":
                db.execute("SELECT 1")
            else:
                db.executemany("INSERT INTO sample(value) VALUES(?)", [(1,), (2,)])

    assert raised.value.sqlstate == sqlstate
    assert underlying.rollback_count == 1
    assert underlying.close_count == 1


@pytest.mark.parametrize("sqlstate", ["40001", "40P01"])
def test_postgres_commit_serialization_and_deadlock_errors_are_translated_and_rolled_back(sqlstate):
    from app.database import TransientTransactionError

    underlying = _FakePostgresConnection(commit_error=_FakePsycopgError(sqlstate))
    adapter = _fake_postgres_adapter(underlying)

    with pytest.raises(TransientTransactionError) as raised:
        with adapter:
            pass

    assert raised.value.sqlstate == sqlstate
    assert underlying.rollback_count == 1
    assert underlying.close_count == 1


def test_postgres_unique_violation_keeps_existing_sqlite_compatibility_mapping():
    import sqlite3

    underlying = _FakePostgresConnection(execute_error=_FakeUniqueViolation("23505"))
    adapter = _fake_postgres_adapter(underlying)

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE constraint failed"):
        with adapter as db:
            db.execute("INSERT INTO sample(value) VALUES(?)", (1,))

    assert underlying.rollback_count == 1
    assert underlying.close_count == 1


def test_unrelated_postgres_errors_are_not_mislabeled_as_transient():
    from app.database import TransientTransactionError

    underlying = _FakePostgresConnection(execute_error=_FakePsycopgError("23503"))
    adapter = _fake_postgres_adapter(underlying)

    with pytest.raises(_FakePsycopgError) as raised:
        with adapter as db:
            db.execute("INSERT INTO sample(value) VALUES(?)", (1,))

    assert not isinstance(raised.value, TransientTransactionError)
    assert raised.value.sqlstate == "23503"
    assert underlying.rollback_count == 1
    assert underlying.close_count == 1


def test_transient_transaction_http_handler_returns_retry_after_without_sqlstate():
    import asyncio
    import importlib
    import json
    from starlette.requests import Request

    from app.database import TransientTransactionError

    main_module = importlib.import_module("app.main")
    handler = main_module.app.exception_handlers[TransientTransactionError]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/contracts",
        "raw_path": b"/api/contracts",
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 123),
        "server": ("testserver", 80),
        "root_path": "",
    }

    response = asyncio.run(handler(Request(scope), TransientTransactionError("40P01")))
    body = json.loads(response.body)

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "1"
    assert body["code"] == "transient_transaction_conflict"
    assert body["transient"] is True
    assert body["automatic_retry"] is False
    assert "sqlstate" not in body
    assert "40P01" not in response.body.decode("utf-8")



def test_postgres_pool_settings_defaults_and_validates_limits(monkeypatch):
    monkeypatch.delenv("HOLDING_SMART_DB_POOL_MIN_SIZE", raising=False)
    monkeypatch.delenv("HOLDING_SMART_DB_POOL_MAX_SIZE", raising=False)
    monkeypatch.delenv("HOLDING_SMART_DB_POOL_MAX_WAITING", raising=False)
    monkeypatch.delenv("HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS", raising=False)
    assert database._postgres_pool_settings() == {
        "min_size": 2, "max_size": 30, "max_waiting": 500, "timeout": 20.0,
    }
    monkeypatch.setenv("HOLDING_SMART_DB_POOL_MIN_SIZE", "31")
    monkeypatch.setenv("HOLDING_SMART_DB_POOL_MAX_SIZE", "30")
    with pytest.raises(ValueError, match="cannot exceed"):
        database._postgres_pool_settings()
    monkeypatch.setenv("HOLDING_SMART_DB_POOL_MIN_SIZE", "2")
    monkeypatch.setenv("HOLDING_SMART_DB_POOL_MAX_SIZE", "301")
    with pytest.raises(ValueError, match="between 1 and 200"):
        database._postgres_pool_settings()


def test_postgres_adapter_returns_pooled_connection_once_after_commit():
    underlying = _FakePostgresConnection()
    adapter = _fake_postgres_adapter(underlying)
    class FakePool:
        def __init__(self): self.returned = []
        def putconn(self, connection): self.returned.append(connection)
    pool = FakePool()
    adapter._pool = pool
    with adapter:
        pass
    assert underlying.close_count == 0
    assert pool.returned == [underlying]
    adapter.close()
    assert pool.returned == [underlying]


def test_postgres_adapter_returns_pooled_connection_after_rollback():
    underlying = _FakePostgresConnection()
    adapter = _fake_postgres_adapter(underlying)
    class FakePool:
        def __init__(self): self.returned = []
        def putconn(self, connection): self.returned.append(connection)
    pool = FakePool()
    adapter._pool = pool
    with pytest.raises(RuntimeError, match="rollback pooled connection"):
        with adapter:
            raise RuntimeError("rollback pooled connection")
    assert underlying.rollback_count == 1
    assert underlying.close_count == 0
    assert pool.returned == [underlying]



def test_database_pool_timeout_handler_returns_retry_after_without_replaying():
    import asyncio
    import json
    from starlette.requests import Request

    from app.database import DatabasePoolTimeout
    from app.main import app

    handler = app.exception_handlers[DatabasePoolTimeout]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/contracts",
        "raw_path": b"/api/contracts",
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 123),
        "server": ("testserver", 80),
        "root_path": "",
    }
    response = asyncio.run(handler(Request(scope), DatabasePoolTimeout("busy")))
    body = json.loads(response.body)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "2"
    assert body["code"] == "database_pool_exhausted"
    assert body["transient"] is True
    assert body["automatic_retry"] is False
