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
    connection = database.connect()

    with pytest.raises(RuntimeError, match="rollback-test"):
        with connection as db:
            db.execute("CREATE TABLE sample(value TEXT NOT NULL)")
            db.execute("INSERT INTO sample(value) VALUES(?)", ("not-committed",))
            raise RuntimeError("rollback-test")

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")

    with database.connect() as db:
        table = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sample'"
        ).fetchone()
        assert table is None
