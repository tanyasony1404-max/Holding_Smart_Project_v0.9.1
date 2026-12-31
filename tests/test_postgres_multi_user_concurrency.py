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
from threading import Barrier
from time import perf_counter
import uuid

import pytest

psycopg = pytest.importorskip(
    "psycopg", reason="PostgreSQL multi-user concurrency tests require psycopg."
)
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL multi-user concurrency tests require DATABASE_URL.",
)


def _p95_ms(durations: list[float]) -> float:
    ordered = sorted(durations)
    return round(ordered[max(0, ceil(len(ordered) * 0.95) - 1)] * 1000, 2)


def _run_simultaneous(count: int, operation):
    """Release all workers together and return results plus client-side latency."""
    barrier = Barrier(count)

    def invoke(index: int):
        barrier.wait(timeout=30)
        started = perf_counter()
        result = operation(index)
        return result, perf_counter() - started

    with ThreadPoolExecutor(max_workers=count) as executor:
        futures = [executor.submit(invoke, index) for index in range(count)]
        completed = [future.result(timeout=90) for future in futures]

    return [item[0] for item in completed], [item[1] for item in completed]


def test_independent_authenticated_users_write_concurrently_without_tenant_leaks(
    monkeypatch, record_property
):
    if os.getenv("HOLDING_SMART_CONCURRENCY_TEST_ENABLED", "").lower() != "true":
        pytest.skip("explicit opt-in required; use a disposable PostgreSQL test database")

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")

    user_count = int(os.getenv("HOLDING_SMART_CONCURRENT_USERS", "25"))
    if not 2 <= user_count <= 100:
        pytest.fail("HOLDING_SMART_CONCURRENT_USERS must be between 2 and 100.")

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

        login_results, login_latencies = _run_simultaneous(
            user_count,
            lambda index: client.post(
                "/api/auth/login",
                json={"email": identities[index]["email"], "password": password},
            ),
        )
        assert all(response.status_code == 200 for response in login_results), [
            (response.status_code, response.text) for response in login_results
        ]
        tokens = [response.json()["access_token"] for response in login_results]
        assert len(set(tokens)) == user_count
        auth_headers = [{"Authorization": f"Bearer {token}"} for token in tokens]

        contract_keys = [f"multi-user-contract-{uuid.uuid4().hex}" for _ in identities]
        supplier_keys = [f"multi-user-supplier-{uuid.uuid4().hex}" for _ in identities]
        contract_results, contract_latencies = _run_simultaneous(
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
        )
        assert all(response.status_code == 201 for response in contract_results), [
            (response.status_code, response.text) for response in contract_results
        ]

        supplier_results, supplier_latencies = _run_simultaneous(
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

        isolation_results, isolation_latencies = _run_simultaneous(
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

    phases = {
        "login": login_latencies,
        "contract_create": contract_latencies,
        "supplier_create": supplier_latencies,
        "cross_tenant_denial": isolation_latencies,
    }
    metrics = {
        name: {
            "requests": len(durations),
            "p50_ms": round(sorted(durations)[max(0, len(durations) // 2)] * 1000, 2),
            "p95_ms": _p95_ms(durations),
        }
        for name, durations in phases.items()
    }
    record_property("concurrent_authenticated_users", user_count)
    record_property("concurrent_write_requests", user_count * 2)
    record_property("cross_tenant_denials", user_count * 2)
    record_property("concurrency_latency_metrics", json.dumps(metrics, sort_keys=True))
    print(
        "POSTGRES_MULTI_USER_CONCURRENCY="
        + json.dumps(
            {
                "users": user_count,
                "companies": user_count,
                "successful_concurrent_writes": user_count * 2,
                "cross_tenant_denials": user_count * 2,
                "latency": metrics,
            },
            sort_keys=True,
        )
    )
