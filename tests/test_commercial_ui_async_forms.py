"""Regression tests for forms that await network requests before UI cleanup."""
from __future__ import annotations

from pathlib import Path


APP_JS = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "static"
    / "app.js"
)


def _handler(source: str, start: str, end: str) -> str:
    first = source.index(start)
    last = source.index(end, first + len(start))
    return source[first:last]


def _assert_form_is_captured_before_first_await(handler: str) -> None:
    capture = handler.index("const form=e.currentTarget")
    first_await = handler.index("await ")
    assert capture < first_await
    assert "e.currentTarget" not in handler[first_await:]


def test_stock_unit_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-unit-form").addEventListener',
        '$("#stock-item-form").addEventListener',
    )
    _assert_form_is_captured_before_first_await(handler)
    assert "form.elements.code.value=''" in handler
    assert "await loadStockCatalog(" in handler


def test_stock_item_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-item-form").addEventListener',
        '$("#stock-item-unit-form").addEventListener',
    )
    _assert_form_is_captured_before_first_await(handler)
    assert "form.elements.sku.value=''" in handler
    assert "await loadStockCatalog(" in handler


def test_contract_create_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-form").addEventListener',
        '$("#refresh-contracts").addEventListener',
    )
    _assert_form_is_captured_before_first_await(handler)
    assert 'form.reset();form.elements.company_id.value="company-demo"' in handler


def test_contract_obligation_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-obligation-form").addEventListener',
        '$("#contract-obligations-table").addEventListener',
    )
    _assert_form_is_captured_before_first_await(handler)
    assert "form.reset()" in handler
    assert "form.elements.contract_id.value=String(contractId)" in handler


def test_request_conversion_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-request-convert-form").addEventListener',
        "function buildCsvReportUrl",
    )
    _assert_form_is_captured_before_first_await(handler)
    assert 'form.classList.add("hidden")' in handler
