"""PostgreSQL integration check for bounded connection reuse."""
from __future__ import annotations
import os
import pytest

pytest.importorskip("psycopg", reason="PostgreSQL pool integration test requires psycopg.")
pytest.importorskip("psycopg_pool", reason="PostgreSQL pool integration test requires psycopg_pool.")

from fastapi.testclient import TestClient
from app import database
from app.main import app

pytestmark = pytest.mark.skipif(
    not database.is_postgres(),
    reason="PostgreSQL connection pool test requires DATABASE_URL.",
)


def test_postgres_connection_pool_reuses_and_bounds_api_connections():
    with TestClient(app):
        pool = database._get_postgres_pool()
        assert pool.max_size == int(os.getenv("HOLDING_SMART_DB_POOL_MAX_SIZE", "30"))
        for expected in range(5):
            with database.connect() as db:
                row = db.execute("SELECT ? AS value", (expected,)).fetchone()
                assert row["value"] == expected
        assert database._get_postgres_pool() is pool
        stats = database.postgres_pool_stats()
        assert stats is not None
        assert int(stats["connections_num"]) <= pool.max_size
