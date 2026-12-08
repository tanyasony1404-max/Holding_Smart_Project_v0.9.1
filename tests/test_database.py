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
