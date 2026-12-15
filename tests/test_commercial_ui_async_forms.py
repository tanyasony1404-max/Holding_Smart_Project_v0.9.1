"""Regression tests for asynchronous inventory form submissions."""
from __future__ import annotations

from pathlib import Path


def _handler(source: str, start: str, end: str) -> str:
    first = source.index(start)
    last = source.index(end, first + len(start))
    return source[first:last]


def test_stock_unit_submit_captures_form_before_await():
    source = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-unit-form").addEventListener',
        '$("#stock-item-form").addEventListener',
    )

    capture = handler.index("const form=e.currentTarget")
    request = handler.index("await request(")
    clear = handler.index("form.elements.code.value=''")
    refresh = handler.index("await loadStockCatalog(")

    assert capture < request < clear < refresh
    assert "e.currentTarget.elements" not in handler


def test_stock_item_submit_captures_form_before_await():
    source = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-item-form").addEventListener',
        '$("#stock-item-unit-form").addEventListener',
    )

    capture = handler.index("const form=e.currentTarget")
    request = handler.index("await request(")
    clear = handler.index("form.elements.sku.value=''")
    refresh = handler.index("await loadStockCatalog(")

    assert capture < request < clear < refresh
    assert "e.currentTarget.elements" not in handler
