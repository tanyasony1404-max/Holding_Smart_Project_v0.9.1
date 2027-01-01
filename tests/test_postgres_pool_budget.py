import json
import subprocess
import sys

import pytest

from scripts.validate_postgres_pool_budget import evaluate_pool_budget


def test_pool_budget_accepts_two_workers_with_reserved_headroom():
    result = evaluate_pool_budget(max_workers=2, pool_min_size=2, pool_max_size=30,
                                  postgres_max_connections=100, reserved_connections=20)
    assert result["deployment_min_connections"] == 4
    assert result["deployment_max_connections"] == 60
    assert result["api_connection_budget"] == 80
    assert result["headroom_after_max_pool"] == 20
    assert result["fits"] is True


def test_pool_budget_rejects_three_workers_with_thirty_connections_each():
    result = evaluate_pool_budget(max_workers=3, pool_min_size=2, pool_max_size=30,
                                  postgres_max_connections=100, reserved_connections=20)
    assert result["deployment_max_connections"] == 90
    assert result["api_connection_budget"] == 80
    assert result["headroom_after_max_pool"] == -10
    assert result["fits"] is False


def test_pool_budget_supports_exactly_fitting_configuration():
    result = evaluate_pool_budget(max_workers=4, pool_min_size=1, pool_max_size=20,
                                  postgres_max_connections=100, reserved_connections=20)
    assert result["deployment_max_connections"] == 80
    assert result["headroom_after_max_pool"] == 0
    assert result["fits"] is True


@pytest.mark.parametrize(("overrides", "message"), [
    ({"max_workers": 0}, "max_workers must be at least 1"),
    ({"pool_min_size": -1}, "pool_min_size cannot be negative"),
    ({"pool_max_size": 0}, "pool_max_size must be at least 1"),
    ({"pool_min_size": 5, "pool_max_size": 4}, "pool_min_size cannot exceed pool_max_size"),
    ({"postgres_max_connections": 0}, "postgres_max_connections must be at least 1"),
    ({"reserved_connections": -1}, "reserved_connections cannot be negative"),
    ({"reserved_connections": 100}, "reserved_connections must be below postgres_max_connections"),
    ({"max_workers": True}, "max_workers must be an integer"),
])
def test_pool_budget_rejects_invalid_inputs(overrides, message):
    values = {"max_workers": 2, "pool_min_size": 2, "pool_max_size": 30,
              "postgres_max_connections": 100, "reserved_connections": 20}
    values.update(overrides)
    with pytest.raises(ValueError, match=message):
        evaluate_pool_budget(**values)


def test_pool_budget_cli_emits_json_and_returns_nonzero_when_overcommitted():
    completed = subprocess.run([
        sys.executable, "-m", "scripts.validate_postgres_pool_budget",
        "--max-workers", "3", "--pool-min-size", "2", "--pool-max-size", "30",
        "--postgres-max-connections", "100", "--reserved-connections", "20",
    ], check=False, capture_output=True, text=True)
    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert report["deployment_max_connections"] == 90
    assert report["fits"] is False
    assert "exceeds the available PostgreSQL connection budget" in completed.stderr


def test_pool_budget_cli_returns_zero_when_capacity_fits():
    completed = subprocess.run([
        sys.executable, "-m", "scripts.validate_postgres_pool_budget",
        "--max-workers", "2", "--pool-min-size", "2", "--pool-max-size", "30",
        "--postgres-max-connections", "100", "--reserved-connections", "20",
    ], check=False, capture_output=True, text=True)
    assert completed.returncode == 0
    assert json.loads(completed.stdout)["fits"] is True


def test_worker_count_resolves_replica_topology_without_manual_multiplication():
    from scripts.validate_postgres_pool_budget import resolve_worker_count
    workers, topology = resolve_worker_count(max_replicas=3, workers_per_replica=2)
    assert workers == 6
    assert topology == {"mode": "replicas_times_workers_per_replica", "max_replicas": 3,
                        "workers_per_replica": 2, "max_workers": 6}


def test_worker_count_keeps_explicit_total_mode_backward_compatible():
    from scripts.validate_postgres_pool_budget import resolve_worker_count
    workers, topology = resolve_worker_count(max_workers=4)
    assert workers == 4
    assert topology == {"mode": "explicit_total", "max_workers": 4}


@pytest.mark.parametrize(("overrides", "message"), [
    ({"max_replicas": 3}, "provide --max-workers or both --max-replicas and --workers-per-replica"),
    ({"workers_per_replica": 2}, "provide --max-workers or both --max-replicas and --workers-per-replica"),
    ({"max_workers": 2, "max_replicas": 3, "workers_per_replica": 2}, "use --max-workers OR"),
    ({"max_replicas": 0, "workers_per_replica": 2}, "max_replicas must be at least 1"),
    ({"max_replicas": 2, "workers_per_replica": 0}, "workers_per_replica must be at least 1"),
    ({"max_replicas": True, "workers_per_replica": 2}, "max_replicas must be an integer"),
])
def test_worker_count_rejects_partial_conflicting_or_invalid_topology(overrides, message):
    from scripts.validate_postgres_pool_budget import resolve_worker_count
    with pytest.raises(ValueError, match=message):
        resolve_worker_count(**overrides)


def test_pool_budget_cli_multiplies_replica_topology_and_reports_it():
    completed = subprocess.run([
        sys.executable, "-m", "scripts.validate_postgres_pool_budget",
        "--max-replicas", "3", "--workers-per-replica", "2",
        "--pool-min-size", "2", "--pool-max-size", "15",
        "--postgres-max-connections", "100", "--reserved-connections", "20",
    ], check=False, capture_output=True, text=True)
    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert report["max_workers"] == 6
    assert report["deployment_max_connections"] == 90
    assert report["fits"] is False
    assert report["worker_topology"] == {
        "mode": "replicas_times_workers_per_replica", "max_replicas": 3,
        "workers_per_replica": 2, "max_workers": 6}


def test_pool_budget_cli_rejects_missing_workers_per_replica():
    completed = subprocess.run([
        sys.executable, "-m", "scripts.validate_postgres_pool_budget",
        "--max-replicas", "3", "--postgres-max-connections", "100",
    ], check=False, capture_output=True, text=True)
    assert completed.returncode == 2
    assert "provide --max-workers or both --max-replicas and --workers-per-replica" in completed.stderr
