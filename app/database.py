"""SQLite persistence for local development; replace with PostgreSQL before production."""
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("HOLDING_SMART_DB", "holding_smart_dev.sqlite3"))


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize() -> None:
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contracts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            contract_number TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK(status IN ('draft','review','approved','archived')),
            current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version > 0),
            approved_version INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, contract_number)
        );
        """)
