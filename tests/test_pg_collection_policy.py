"""Keep PostgreSQL-only modules collectable in SQLite-only developer environments."""
from __future__ import annotations

import ast
from pathlib import Path


TESTS_DIR = Path(__file__).parent


def test_postgres_test_modules_guard_driver_import_with_pytest_importorskip():
    modules = sorted(TESTS_DIR.glob("test_postgres*.py"))
    assert modules, "Expected PostgreSQL-specific test modules to be present."

    unguarded: list[str] = []
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        driver_import_lines: list[int] = []
        pytest_import_line = None
        guard_line = None

        for node in tree.body:
            if isinstance(node, ast.Import):
                if any(alias.name == "pytest" for alias in node.names):
                    pytest_import_line = node.lineno
                if any(alias.name == "psycopg" or alias.name.startswith("psycopg.") for alias in node.names):
                    driver_import_lines.append(node.lineno)
            elif isinstance(node, ast.ImportFrom):
                if node.module == "psycopg" or (node.module or "").startswith("psycopg."):
                    driver_import_lines.append(node.lineno)
                if node.module == "pytest":
                    pytest_import_line = node.lineno
            elif isinstance(node, (ast.Assign, ast.Expr)):
                value = node.value if isinstance(node, ast.Expr) else node.value
                for call in (n for n in ast.walk(value) if isinstance(n, ast.Call)):
                    func = call.func
                    if (
                        isinstance(func, ast.Attribute)
                        and func.attr == "importorskip"
                        and isinstance(func.value, ast.Name)
                        and func.value.id == "pytest"
                        and call.args
                        and isinstance(call.args[0], ast.Constant)
                        and call.args[0].value == "psycopg"
                    ):
                        guard_line = node.lineno

        if not driver_import_lines:
            continue
        if (
            pytest_import_line is None
            or guard_line is None
            or guard_line <= pytest_import_line
            or any(line <= guard_line for line in driver_import_lines)
        ):
            unguarded.append(path.name)

    assert not unguarded, (
        "PostgreSQL-only modules must call pytest.importorskip('psycopg') after "
        "importing pytest and before importing psycopg or its submodules: "
        + ", ".join(unguarded)
    )
