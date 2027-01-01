"""Validate deployment-wide PostgreSQL connection-pool capacity without DB access.

The pool is process-local. This helper budgets the configured maximum number of
API workers (including autoscaling maximum), not merely one worker's pool.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any


def evaluate_pool_budget(
    *,
    max_workers: int,
    pool_min_size: int,
    pool_max_size: int,
    postgres_max_connections: int,
    reserved_connections: int = 20,
) -> dict[str, Any]:
    """Return a deployment-wide pool budget; reject invalid sizing inputs."""
    values = {
        "max_workers": max_workers,
        "pool_min_size": pool_min_size,
        "pool_max_size": pool_max_size,
        "postgres_max_connections": postgres_max_connections,
        "reserved_connections": reserved_connections,
    }
    for name, value in values.items():
        if type(value) is not int:
            raise ValueError(f"{name} must be an integer")

    if max_workers < 1:
        raise ValueError("max_workers must be at least 1")
    if pool_min_size < 0:
        raise ValueError("pool_min_size cannot be negative")
    if pool_max_size < 1:
        raise ValueError("pool_max_size must be at least 1")
    if pool_min_size > pool_max_size:
        raise ValueError("pool_min_size cannot exceed pool_max_size")
    if postgres_max_connections < 1:
        raise ValueError("postgres_max_connections must be at least 1")
    if reserved_connections < 0:
        raise ValueError("reserved_connections cannot be negative")
    if reserved_connections >= postgres_max_connections:
        raise ValueError("reserved_connections must be below postgres_max_connections")

    deployment_min_connections = max_workers * pool_min_size
    deployment_max_connections = max_workers * pool_max_size
    api_connection_budget = postgres_max_connections - reserved_connections
    headroom_after_max_pool = api_connection_budget - deployment_max_connections

    return {
        "max_workers": max_workers,
        "pool_min_size_per_worker": pool_min_size,
        "pool_max_size_per_worker": pool_max_size,
        "deployment_min_connections": deployment_min_connections,
        "deployment_max_connections": deployment_max_connections,
        "postgres_max_connections": postgres_max_connections,
        "reserved_connections": reserved_connections,
        "api_connection_budget": api_connection_budget,
        "headroom_after_max_pool": headroom_after_max_pool,
        "fits": headroom_after_max_pool >= 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--max-workers",
        type=int,
        required=True,
        help="total maximum API worker processes across every replica; multiply max replicas by worker processes per replica",
    )
    parser.add_argument("--pool-min-size", type=int, default=2)
    parser.add_argument("--pool-max-size", type=int, default=30)
    parser.add_argument("--postgres-max-connections", type=int, required=True)
    parser.add_argument(
        "--reserved-connections",
        type=int,
        default=20,
        help="connections reserved for migrations, administration, monitoring and other clients",
    )
    args = parser.parse_args(argv)

    try:
        report = evaluate_pool_budget(
            max_workers=args.max_workers,
            pool_min_size=args.pool_min_size,
            pool_max_size=args.pool_max_size,
            postgres_max_connections=args.postgres_max_connections,
            reserved_connections=args.reserved_connections,
        )
    except ValueError as exc:
        parser.error(str(exc))

    print(json.dumps(report, sort_keys=True))
    if not report["fits"]:
        print(
            "ERROR: deployment-wide API pool maximum exceeds the available PostgreSQL connection budget.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
