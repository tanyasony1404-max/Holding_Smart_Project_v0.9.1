from fastapi.testclient import TestClient
from app.main import app


def test_dashboard_and_static_assets_are_served():
    with TestClient(app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert 'lang="fa" dir="rtl"' in page.text
        assert "قراردادها" in page.text
        assert 'id="template-contract-form"' in page.text
        assert 'id="contract-workflow-form"' in page.text
        assert 'id="contract-version-form"' in page.text
        assert 'id="contract-versions-table"' in page.text
        assert 'id="contract-document-form"' in page.text
        assert 'id="contract-document-result"' in page.text
        assert 'id="refresh-contract-documents"' in page.text
        assert 'id="contract-documents-table"' in page.text
        assert 'id="template-choice"' in page.text
        assert 'id="view-inventory"' in page.text
        assert 'data-view="inventory"' in page.text
        assert 'name="warehouse_id"' in page.text
        assert 'id="view-audit"' in page.text
        assert 'id="purchase-order-item-form"' in page.text
        assert 'id="order-items-table"' in page.text
        assert 'id="receipts-table"' in page.text
        assert 'id="receipt-allocation-list"' in page.text
        assert 'id="return-allocation-list"' in page.text
        assert 'id="load-receipt-items"' in page.text
        assert 'id="load-return-items"' in page.text
        assert 'readonly required' in page.text
        assert 'id="audit-table"' in page.text
        assert 'id="login-form"' in page.text
        assert 'id="company-context"' in page.text
        assert 'id="company-switcher"' in page.text
        assert 'id="company-role"' in page.text
        assert 'id="logout-button"' in page.text
        assert "سفارش، رسید و مرجوعی" in page.text
        assert 'id="view-orders"' in page.text
        assert 'id="metric-rfqs"' in page.text
        assert 'id="metric-orders"' in page.text
        assert 'id="rfqs-table"' in page.text
        assert 'id="refresh-rfqs"' in page.text
        assert 'id="rfq-comparison-panel"' in page.text
        assert 'id="rfq-comparison-table"' in page.text
        css = client.get("/static/styles.css")
        js = client.get("/static/app.js")
        assert css.status_code == 200
        assert "grid-template-columns" in css.text
        assert js.status_code == 200
        assert "/api/commercial/suppliers" in js.text
        assert "/api/commercial/purchase-orders" in js.text
        assert '"/api/commercial/purchase-orders?company_id="' in js.text
        assert '"/api/commercial/rfqs?company_id="' in js.text
        assert "/api/commercial/rfqs?company_id=" in js.text
        assert 'data-rfq-action="close"' in js.text
        assert "/comparison?company_id=" in js.text
        assert "loadRfqComparison" in js.text
        assert "data-quotation-award" in js.text
        assert "rfq.awarded" not in js.text
        assert "#receipt-form" in js.text
        assert "/api/auth/login" in js.text
        assert "function applyCompanyContext(memberships)" in js.text
        assert "activeCompanyRoles" in js.text
        assert 'const company=(activeCompanyId||' in js.text
        assert 'syncCompanyFields(activeCompanyId)' in js.text
        assert "function clearAuthenticatedWorkspace()" in js.text
        assert 'function navigate(view){Array.from(document.querySelectorAll(".view"))' in js.text
        assert 'Array.from(document.querySelectorAll(".nav-item"))' in js.text
        assert "$Array" not in js.text
        assert 'options.body instanceof FormData' in js.text
        assert 'async function loadContractDocuments()' in js.text
        assert 'async function downloadContractDocument' in js.text
        assert '$("#contract-document-form").addEventListener("submit"' in js.text
        assert '/documents?company_id=' in js.text
        assert 'Array.from(document.querySelectorAll(\'input[name="company_id"],#order-company,#audit-company\'))' in js.text
        assert 'Array.from(document.querySelectorAll(".nav-item"))' in js.text
        assert 'Array.from(document.querySelectorAll(".view"))' in js.text
        assert 'const company="company-demo";' not in js.text
        assert "/api/templates/" in js.text
        assert "/api/contracts/" in js.text
        assert "/versions?company_id=" in js.text
        assert "loadContractVersions" in js.text
        assert 'data-contract-versions="' in js.text
        assert "/api/audit?company_id=" in js.text
        assert "/items?company_id=" in js.text
        assert '/items`,{method:"POST"' in js.text
        assert "/purchase-orders/" in js.text
        assert "refresh-receipts" in js.text
        assert "loadReceiptAllocations" in js.text
        assert "loadReturnAllocations" in js.text
        assert "selectedAllocations" in js.text
        assert "allocationAmountMilli" in js.text
        assert "loadReceipts" in js.text
        assert "Bearer "+'"+sessionToken' in js.text
