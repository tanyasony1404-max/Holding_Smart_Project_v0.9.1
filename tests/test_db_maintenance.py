import sqlite3
from contextlib import closing

import pytest

from scripts.db_maintenance import backup, integrity_check, restore


def make_database(path, value):
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sample(value TEXT NOT NULL)")
        db.execute("DELETE FROM sample")
        db.execute("INSERT INTO sample(value) VALUES(?)", (value,))
        db.commit()


def read_value(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT value FROM sample").fetchone()[0]


def test_backup_creates_verified_database_copy(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"
    make_database(source, "before")
    assert backup(source, destination) == destination
    assert read_value(destination) == "before"
    integrity_check(destination)


def test_restore_replaces_database_and_keeps_safety_copy(tmp_path):
    source = tmp_path / "backup.sqlite3"
    destination = tmp_path / "active.sqlite3"
    make_database(source, "recovered")
    make_database(destination, "current")
    restore(source, destination)
    assert read_value(destination) == "recovered"
    safety = list(tmp_path.glob("active.sqlite3.pre-restore-*.bak"))
    assert len(safety) == 1
    assert read_value(safety[0]) == "current"


def test_backup_refuses_to_overwrite_and_rejects_corrupt_source(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"
    make_database(source, "safe")
    backup(source, destination)
    with pytest.raises(FileExistsError):
        backup(source, destination)
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"not a sqlite database")
    with pytest.raises(sqlite3.DatabaseError):
        integrity_check(corrupt)
