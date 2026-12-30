"""Guard the pytest suite against silently shadowed test definitions."""
from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path


TESTS_DIR = Path(__file__).parent


def _scoped_test_names(tree: ast.Module):
    """Yield collected module/class scopes and their top-level test names."""
    yield "<module>", tree.body
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            yield node.name, node.body


def test_test_functions_are_unique_within_each_pytest_scope():
    duplicates: list[str] = []
    for path in sorted(TESTS_DIR.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for scope_name, statements in _scoped_test_names(tree):
            locations: dict[str, list[int]] = defaultdict(list)
            for node in statements:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                    locations[node.name].append(node.lineno)
            for name, lines in locations.items():
                if len(lines) > 1:
                    duplicates.append(
                        f"{path.relative_to(TESTS_DIR.parent)}::{scope_name}::{name} at lines {lines}"
                    )

    assert not duplicates, (
        "Duplicate pytest function names overwrite earlier definitions at import time:\n"
        + "\n".join(duplicates)
    )
