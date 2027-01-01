import json
import subprocess
import sys

import pytest

from scripts.validate_postgres_pool_budget import evaluate_pool_budget


def test_pool_budget_accepts_two_workers_with_reserved_headroom():
    result = evaluate_pool_budget(
        max_workers=2,
        pool_min_size=2,
        pool_max_size=30,
        postgres_max_connections=100,
        reserved_connections=20,
    )
    assert result["deployment_min_connections"] == 4
    assert result["deployment_max_connections"] == 60
    assert result["api_connection_budget"] == 80
    assert result["headroom_after_max_pool"] == 20
    assert result["fits"] is True


def test_pool_budget_rejects_three_workers_with_thirty_connections_each():
    result = evaluate_pool_budget(
        max_workers=3,
        pool_min_size=2,
        pool_max_size=30,
        postgres_max_connections=100,
        reserved_connections=20,
    )
    assert result["deployment_max_connections"] == 90
    assert result["api_connection_budget"] == 80
    assert result["headroom_after_max_pool"] == -10
    assert result["fits"] is False


def test_pool_budget_supports_exactly_fitting_configuration():
    result = evaluate_pool_budget(
        max_workers=4,
        pool_min_size=1,
        pool_max_size=20,
        postgres_max_connections=100,
        reserved_connections=20,
    )
    assert result["deployment_max_connections"] == 80
    assert result["headroom_after_max_pool"] == 0
    assert result["fits"] is True


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"max_workers": 0}, "max_workers must be at least 1"),
        ({"pool_min_size": -1}, "pool_min_size cannot be negative"),
        ({"pool_max_size": 0}, "pool_max_size must be at least 1"),
        ({"pool_min_size": 5, "pool_max_size": 4}, "pool_min_size cannot exceed pool_max_size"),
        ({"postgres_max_connections": 0}, "postgres_max_connections must be at least 1"),
        ({"reserved_connections": -1}, "reserved_connections cannot be negative"),
        ({"reserved_connections": 100}, "reserved_connections must be below postgres_max_connections"),
        ({"max_workers": True}, "max_workers must be an integer"),
    ],
)
def test_pool_budget_rejects_invalid_inputs(overrides, message):
    values = {
        "max_workers": 2,
        "pool_min_size": 2,
        "pool_max_size": 30,
        "postgres_max_connections": 100,
        "reserved_connections": 20,
    }
    values.update(overrides)
    with pytest.raises(ValueError, match=message):
        evaluate_pool_budget(**values)


def test_pool_budget_cli_emits_json_and_returns_nonzero_when_overcommitted():
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.validate_postgres_pool_budget",
            "--max-workers", "3",
            "--pool-min-size", "2",
            "--pool-max-size", "30",
            "--postgres-max-connections", "100",
            "--reserved-connections", "20",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert report["deployment_max_connections"] == 90
    assert report["fits"] is False
    assert "exceeds the available PostgreSQL connection budget" in completed.stderr


def test_pool_budget_cli_returns_zero_when_capacity_fits():
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.validate_postgres_pool_budget",
            "--max-workers", "2",
            "--pool-min-size", "2",
            "--pool-max-size", "30",
            "--postgres-max-connections", "100",
            "--reserved-connections", "20",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert json.loads(completed.stdout)["fits"] is True
