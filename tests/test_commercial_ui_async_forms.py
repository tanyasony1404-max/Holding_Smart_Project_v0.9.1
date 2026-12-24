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



def test_contract_document_submit_disables_button_and_restores_after_request():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-document-form").addEventListener',
        "const templatePlaceholderLabels=",
    )
    _assert_form_is_captured_before_first_await(handler)
    assert "if(submit?.disabled)return" in handler
    assert "if(submit)submit.disabled=true" in handler
    assert "finally{" in handler
    assert "if(submit)submit.disabled=false" in handler
    assert handler.index("if(submit)submit.disabled=true") < handler.index("try{")
    assert handler.index("finally{") > handler.index("catch(err)")




def test_contract_document_archive_import_preflights_then_requires_explicit_confirmation():
    source = APP_JS.read_text(encoding="utf-8")
    archive = _handler(
        source,
        "async function uploadContractDocumentArchive",
        '$("#contract-document-form").addEventListener',
    )
    preview_index = archive.index("const preview=await requestWithMetadata(archivePath")
    confirmation_index = archive.index("window.confirm(prompt)")
    confirmed_request_index = archive.index("imported=await requestWithMetadata")
    confirmed_path_index = archive.index('archivePath+"&confirm=true"', confirmed_request_index)
    assert preview_index < confirmation_index < confirmed_request_index < confirmed_path_index
    assert archive.count('headers:{"Idempotency-Key":idempotencyKey}') == 1
    assert '"X-Document-Archive-Preview":previewToken' in archive
    assert "clearContractWorkflowIdempotencyKey(scope)" in archive
    assert "rejected_files" in archive
    assert "ready_files" in archive
    assert "confirm=true" in archive
    assert "batch_duplicate_of" in archive


def test_contract_document_archive_preserves_idempotency_key_and_rejects_mixed_zip_selection():
    source = APP_JS.read_text(encoding="utf-8")
    archive = _handler(
        source,
        "async function uploadContractDocumentArchive",
        '$("#contract-document-form").addEventListener',
    )
    assert "archive_sha256:archiveSha256" in archive
    assert "archivePath" in archive
    assert archive.count('headers:{"Idempotency-Key":idempotencyKey}') == 1
    assert '"X-Document-Archive-Preview":previewToken' in archive
    assert 'archivePath+"&confirm=true"' in archive
    handler = _handler(
        source,
        '$("#contract-document-form").addEventListener',
        "const templatePlaceholderLabels=",
    )
    assert "const zipFiles=files.filter(file=>/\\.zip$/i.test(file.name)" in handler
    assert "if(zipFiles.length&&!isArchive)" in handler
    assert "برای پیش‌بررسی ZIP فقط یک فایل ZIP را به‌تنهایی انتخاب کنید." in handler


def test_contract_document_submit_routes_single_zip_separately_from_multi_file_batch():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-document-form").addEventListener',
        "const templatePlaceholderLabels=",
    )
    assert 'const zipFiles=files.filter(file=>/\\.zip$/i.test(file.name)' in handler
    assert "if(zipFiles.length&&!isArchive)" in handler
    assert "if(isArchive)" in handler
    assert handler.index("await uploadContractDocumentArchive") < handler.index("await uploadContractDocumentBatch")
    assert 'accept=\".pdf,.docx,.xlsx,.png,.jpg,.jpeg,.zip\"' not in handler



def test_contract_create_submit_captures_form_before_await():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#contract-form").addEventListener',
        '$("#refresh-contracts").addEventListener',
    )
    _assert_form_is_captured_before_first_await(handler)
    assert "const raw=formData(form)" in handler
    assert 'resetContractMetadataEditor(companyId||"company-demo")' in handler
    assert 'form.elements.metadata_edit_expected_version' in source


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


def test_rfq_close_cancel_buttons_use_persistent_operation_keys():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#rfqs-table").addEventListener',
        '$("#rfq-comparison-table").addEventListener',
    )
    assert "commercialMutationIdempotencyKey(scope,fingerprint)" in handler
    assert 'headers:{"Idempotency-Key":idempotencyKey}' in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{button.disabled=false}" in handler


def test_receipt_quality_button_uses_item_scoped_persistent_operation_key():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#receipts-table").addEventListener',
        '$("#receipt-form").addEventListener',
    )
    assert 'const scope="receipt-quality:"+company+":"+orderId+":"+receiptId+":"+itemId' in handler
    assert "commercialMutationIdempotencyKey(scope,fingerprint)" in handler
    assert 'headers:{"Idempotency-Key":idempotencyKey}' in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{button.disabled=false}" in handler



def test_stock_item_create_uses_persistent_idempotency_key_and_disables_submit():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-item-form").addEventListener',
        '$("#stock-item-unit-form").addEventListener',
    )
    assert 'commercialMutationIdempotencyKey(scope,payload)' in handler
    assert "headers:{'Idempotency-Key':idempotencyKey}" in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{if(submit)submit.disabled=false}" in handler


def test_stock_item_unit_conversion_uses_persistent_idempotency_key():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-item-unit-form").addEventListener',
        '$("#refresh-stock-items").addEventListener',
    )
    assert "commercialMutationIdempotencyKey(scope,{stock_item_id:stockItemId,...payload})" in handler
    assert "headers:{'Idempotency-Key':idempotencyKey}" in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{if(submit)submit.disabled=false}" in handler


def test_warehouse_create_uses_persistent_idempotency_key():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#warehouse-form").addEventListener',
        '$("#refresh-warehouses").addEventListener',
    )
    assert "commercialMutationIdempotencyKey(scope,data)" in handler
    assert 'headers:{"Idempotency-Key":idempotencyKey}' in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{if(submit)submit.disabled=false}" in handler


def test_stock_item_toggle_uses_persistent_idempotency_key():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-items-table").addEventListener',
        '$("#stock-item-unit-form [name=stock_item_id]").addEventListener',
    )
    assert "commercialMutationIdempotencyKey(scope,{stock_item_id:id,...payload})" in handler
    assert "headers:{'Idempotency-Key':idempotencyKey}" in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "finally{button.disabled=false}" in handler


def test_stock_transfer_submit_uses_persistent_idempotency_key():
    source = APP_JS.read_text(encoding="utf-8")
    handler = _handler(
        source,
        '$("#stock-transfer-form")?.addEventListener',
        '$("#stock-transfer-form [name=company_id]')
    _assert_form_is_captured_before_first_await(handler)
    assert "const scope='stock-transfer:'+company+':'+payload.transfer_number" in handler
    assert "commercialMutationIdempotencyKey(scope,payload)" in handler
    assert "headers:{'Idempotency-Key':idempotencyKey}" in handler
    assert "clearCommercialMutationIdempotencyKey(scope)" in handler
    assert "if(submit?.disabled)return" in handler
    assert "finally{if(submit)submit.disabled=false}" in handler
    assert handler.index("clearCommercialMutationIdempotencyKey(scope)") < handler.index("form.elements.transfer_number.value=''")
