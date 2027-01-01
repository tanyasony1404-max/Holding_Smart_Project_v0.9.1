"""PostgreSQL smoke test for simultaneous authenticated users across tenants.

This is a bounded CI concurrency gate, not a production capacity certification.
It creates independent user/company scopes, runs concurrent login and writes,
then proves that cross-company reads remain denied.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from math import ceil
import json
import os
from threading import Barrier, Event, Lock, Thread
from time import perf_counter
import uuid

import pytest

psycopg = pytest.importorskip(
    "psycopg", reason="PostgreSQL multi-user concurrency tests require psycopg."
)
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect, is_postgres, postgres_pool_capacity, postgres_pool_stats
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL multi-user concurrency tests require DATABASE_URL.",
)


def _percentile_ms(durations: list[float], percentile: float) -> float:
    if not durations or not 0 < percentile <= 1:
        raise ValueError("durations and a percentile in (0, 1] are required")
    ordered = sorted(durations)
    index = max(0, ceil(len(ordered) * percentile) - 1)
    return round(ordered[index] * 1000, 2)


class _PoolStatsSampler:
    """Sample process-local PostgreSQL pool pressure during a concurrent phase."""

    def __init__(self, interval_seconds: float = 0.02):
        self._interval_seconds = interval_seconds
        self._stop_event = Event()
        self._lock = Lock()
        self._thread = Thread(target=self._sample_loop, name="pool-stats-sampler", daemon=True)
        self._samples = 0
        self._first: dict[str, int] | None = None
        self._last: dict[str, int] | None = None
        self._peak_connections = 0
        self._peak_waiting = 0

    def _capture(self) -> None:
        raw = postgres_pool_stats() or {}
        if not raw:
            return
        snapshot = {
            key: int(raw.get(key, 0) or 0)
            for key in ("connections_num", "requests_waiting", "requests_num", "requests_errors")
        }
        with self._lock:
            self._samples += 1
            if self._first is None:
                self._first = snapshot
            self._last = snapshot
            self._peak_connections = max(self._peak_connections, snapshot["connections_num"])
            self._peak_waiting = max(self._peak_waiting, snapshot["requests_waiting"])

    def _sample_loop(self) -> None:
        while not self._stop_event.is_set():
            self._capture()
            self._stop_event.wait(self._interval_seconds)

    def start(self) -> None:
        self._capture()
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._thread.join(timeout=5)
        if self._thread.is_alive():
            raise RuntimeError("PostgreSQL pool statistics sampler did not stop cleanly.")
        self._capture()

    def summary(self) -> dict[str, int]:
        with self._lock:
            first = self._first or {}
            last = self._last or {}
            return {
                "samples": self._samples,
                "peak_connections_num": self._peak_connections,
                "peak_requests_waiting": self._peak_waiting,
                "requests_num_delta": max(0, last.get("requests_num", 0) - first.get("requests_num", 0)),
                "requests_errors_delta": max(
                    0, last.get("requests_errors", 0) - first.get("requests_errors", 0)
                ),
            }


def _run_simultaneous(count: int, operation, *, timeout_seconds: float):
    """Release all workers together and return results, latency and pool pressure."""
    barrier = Barrier(count)
    barrier_timeout = min(60.0, timeout_seconds)
    pool_sampler = _PoolStatsSampler()

    def invoke(index: int):
        barrier.wait(timeout=barrier_timeout)
        started = perf_counter()
        result = operation(index)
        return result, perf_counter() - started

    pool_sampler.start()
    try:
        with ThreadPoolExecutor(max_workers=count) as executor:
            futures = [executor.submit(invoke, index) for index in range(count)]
            completed = [future.result(timeout=timeout_seconds) for future in futures]
    finally:
        pool_sampler.stop()

    return (
        [item[0] for item in completed],
        [item[1] for item in completed],
        pool_sampler.summary(),
    )


def test_independent_authenticated_users_write_concurrently_without_tenant_leaks(
    monkeypatch, record_property
):
    if os.getenv("HOLDING_SMART_CONCURRENCY_TEST_ENABLED", "").lower() != "true":
        pytest.skip("explicit opt-in required; use a disposable PostgreSQL test database")

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")

    try:
        user_count = int(os.getenv("HOLDING_SMART_CONCURRENT_USERS", "25"))
    except ValueError:
        pytest.fail("HOLDING_SMART_CONCURRENT_USERS must be an integer.")
    if not 2 <= user_count <= 600:
        pytest.fail("HOLDING_SMART_CONCURRENT_USERS must be between 2 and 600.")

    try:
        phase_timeout_seconds = float(
            os.getenv("HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS", "180")
        )
    except ValueError:
        pytest.fail("HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS must be numeric.")
    if not 30 <= phase_timeout_seconds <= 300:
        pytest.fail(
            "HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS must be between 30 and 300."
        )

    suffix = uuid.uuid4().hex[:12]
    password = "Concurrent-User-Smoke-2027!"
    identities = [
        {
            "email": f"multi-user-{suffix}-{index}@example.com",
            "company": f"multi-user-{suffix}-{index}",
        }
        for index in range(user_count)
    ]

    with TestClient(app) as client:
        for index, identity in enumerate(identities):
            create_user_membership(
                identity["email"], f"Concurrent User {index}", password,
                identity["company"], "manager",
            )

        login_results, login_latencies, login_pool_metrics = _run_simultaneous(
            user_count,
            lambda index: client.post(
                "/api/auth/login",
                json={"email": identities[index]["email"], "password": password},
            ),
            timeout_seconds=phase_timeout_seconds,
        )
        assert all(response.status_code == 200 for response in login_results), [
            (response.status_code, response.text) for response in login_results
        ]
        tokens = [response.json()["access_token"] for response in login_results]
        assert len(set(tokens)) == user_count
        auth_headers = [{"Authorization": f"Bearer {token}"} for token in tokens]

        contract_keys = [f"multi-user-contract-{uuid.uuid4().hex}" for _ in identities]
        supplier_keys = [f"multi-user-supplier-{uuid.uuid4().hex}" for _ in identities]
        contract_results, contract_latencies, contract_pool_metrics = _run_simultaneous(
            user_count,
            lambda index: client.post(
                "/api/contracts",
                headers={**auth_headers[index], "Idempotency-Key": contract_keys[index]},
                json={
                    "company_id": identities[index]["company"],
                    "contract_number": f"MU-{suffix}-{index:03d}",
                    "title": f"Concurrent contract {index}",
                },
            ),
            timeout_seconds=phase_timeout_seconds,
        )
        assert all(response.status_code == 201 for response in contract_results), [
            (response.status_code, response.text) for response in contract_results
        ]

        supplier_results, supplier_latencies, supplier_pool_metrics = _run_simultaneous(
            user_count,
            lambda index: client.post(
                "/api/commercial/suppliers",
                headers={**auth_headers[index], "Idempotency-Key": supplier_keys[index]},
                json={
                    "company_id": identities[index]["company"],
                    "supplier_code": f"MU-{suffix}-{index:03d}",
                    "name": f"Concurrent supplier {index}",
                },
            ),
            timeout_seconds=phase_timeout_seconds,
        )
        assert all(response.status_code == 201 for response in supplier_results), [
            (response.status_code, response.text) for response in supplier_results
        ]

        contract_ids = [response.json()["id"] for response in contract_results]
        supplier_ids = [response.json()["id"] for response in supplier_results]
        assert len(set(contract_ids)) == user_count
        assert len(set(supplier_ids)) == user_count
        assert all(
            response.json()["company_id"] == identities[index]["company"]
            for index, response in enumerate(contract_results)
        )
        assert all(
            response.json()["company_id"] == identities[index]["company"]
            for index, response in enumerate(supplier_results)
        )

        isolation_results, isolation_latencies, isolation_pool_metrics = _run_simultaneous(
            user_count,
            lambda index: (
                client.get(
                    "/api/contracts",
                    params={"company_id": identities[(index + 1) % user_count]["company"]},
                    headers=auth_headers[index],
                ),
                client.get(
                    "/api/commercial/suppliers",
                    params={"company_id": identities[(index + 1) % user_count]["company"]},
                    headers=auth_headers[index],
                ),
            ),
            timeout_seconds=phase_timeout_seconds,
        )
        assert all(
            contract_response.status_code == 403 and supplier_response.status_code == 403
            for contract_response, supplier_response in isolation_results
        ), [
            (
                contract_response.status_code, supplier_response.status_code,
                contract_response.text, supplier_response.text,
            )
            for contract_response, supplier_response in isolation_results
        ]

        own_scope_results = [
            (
                client.get(
                    "/api/contracts",
                    params={"company_id": identity["company"]},
                    headers=auth_headers[index],
                ),
                client.get(
                    "/api/commercial/suppliers",
                    params={"company_id": identity["company"]},
                    headers=auth_headers[index],
                ),
            )
            for index, identity in enumerate(identities)
        ]
        for index, (contracts, suppliers) in enumerate(own_scope_results):
            assert contracts.status_code == 200, contracts.text
            assert suppliers.status_code == 200, suppliers.text
            assert [row["id"] for row in contracts.json()] == [contract_ids[index]]
            assert [row["id"] for row in suppliers.json()] == [supplier_ids[index]]

        pool_phase_metrics = {
            "login": login_pool_metrics,
            "contract_create": contract_pool_metrics,
            "supplier_create": supplier_pool_metrics,
            "cross_tenant_denial": isolation_pool_metrics,
        }
        assert all(metrics["samples"] >= 2 for metrics in pool_phase_metrics.values()), (
            "PostgreSQL pool telemetry did not collect enough samples for every concurrent phase."
        )
        pool_max_size = postgres_pool_capacity()
        assert pool_max_size is not None and pool_max_size > 0
        assert all(
            metrics["peak_connections_num"] <= pool_max_size
            for metrics in pool_phase_metrics.values()
        ), "Observed PostgreSQL pool connections exceeded the configured pool maximum."
        pool_snapshot = postgres_pool_stats() or {}
        pool_connections_num = int(pool_snapshot.get("connections_num", 0))
        with connect() as db:
            postgres_max_connections = int(
                db.execute(
                    "SELECT current_setting('max_connections') AS max_connections"
                ).fetchone()["max_connections"]
            )
        assert pool_max_size <= postgres_max_connections, (
            f"API pool max_size {pool_max_size} exceeds PostgreSQL max_connections "
            f"{postgres_max_connections}"
        )
        assert 0 <= pool_connections_num <= pool_max_size, (
            f"Observed pool connections {pool_connections_num} exceed max_size {pool_max_size}"
        )

    phases = {
        "login": login_latencies,
        "contract_create": contract_latencies,
        "supplier_create": supplier_latencies,
        "cross_tenant_denial": isolation_latencies,
    }
    metrics = {
        name: {
            "requests": len(durations),
            "p50_ms": _percentile_ms(durations, 0.50),
            "p95_ms": _percentile_ms(durations, 0.95),
            "p99_ms": _percentile_ms(durations, 0.99),
        }
        for name, durations in phases.items()
    }
    record_property("concurrent_authenticated_users", user_count)
    record_property("concurrent_write_requests", user_count * 2)
    record_property("cross_tenant_denials", user_count * 2)
    record_property("postgres_pool_max_size", pool_max_size)
    record_property("postgres_pool_connections_num", pool_connections_num)
    record_property("postgres_max_connections", postgres_max_connections)
    record_property("concurrency_latency_metrics", json.dumps(metrics, sort_keys=True))
    record_property("postgres_pool_phase_metrics", json.dumps(pool_phase_metrics, sort_keys=True))
    print(
        "POSTGRES_MULTI_USER_CONCURRENCY="
        + json.dumps(
            {
                "users": user_count,
                "companies": user_count,
                "successful_concurrent_writes": user_count * 2,
                "cross_tenant_denials": user_count * 2,
                "postgres_pool": {
                    "max_size": pool_max_size,
                    "connections_num_after_workload": pool_connections_num,
                    "requests_waiting_snapshot": pool_snapshot.get("requests_waiting", 0),
                    "configured_max_waiting": int(
                        os.getenv("HOLDING_SMART_DB_POOL_MAX_WAITING", "500")
                    ),
                    "postgres_max_connections": postgres_max_connections,
                },
                "phase_metrics": pool_phase_metrics,
                "latency": metrics,
            },
            sort_keys=True,
        )
    )
