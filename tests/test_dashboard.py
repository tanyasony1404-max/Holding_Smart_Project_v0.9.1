from fastapi.testclient import TestClient
from pathlib import Path
import shutil
import subprocess
import pytest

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
        assert 'id="contract-obligation-register"' in page.text
        assert 'id="contract-obligation-form"' in page.text
        assert 'id="contract-obligation-edit-form"' in page.text
        assert 'id="contract-obligations-table"' in page.text
        assert 'id="refresh-contract-obligations"' in page.text
        assert 'id="refresh-contract-documents"' in page.text
        assert 'id="contract-documents-table"' in page.text
        assert 'id="contract-signature-form"' in page.text
        assert 'id="contract-signatures-table"' in page.text
        assert 'id="refresh-contract-signatures"' in page.text
        assert 'id="contract-signature-access-note"' in page.text
        assert 'id="template-choice"' in page.text
        assert 'id="view-inventory"' in page.text
        assert 'data-view="inventory"' in page.text
        assert 'id="stock-unit-form"' in page.text
        assert 'id="stock-item-form"' in page.text
        assert 'id="stock-item-unit-form"' in page.text
        assert 'id="stock-transfer-form"' in page.text
        assert 'id="stock-transfer-lines"' in page.text
        assert 'id="stock-transfers-table"' in page.text
        assert 'id="add-stock-transfer-line"' in page.text
        assert 'name="stock_item_id"' in page.text
        assert 'name="stock_item_unit_id"' in page.text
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
        assert 'id="rfq-supplier-options"' in page.text
        assert 'id="refresh-rfq-suppliers"' in page.text
        assert 'id="rfq-supplier-summary"' in page.text
        assert 'id="rfq-supplier-error"' in page.text
        assert "شناسه تأمین‌کنندگان دعوت‌شده" not in page.text
        assert 'id="rfq-comparison-panel"' in page.text
        assert 'id="rfq-comparison-table"' in page.text
        assert '<select name="rfq_id" required>' in page.text
        assert '<select name="supplier_id" required disabled>' in page.text
        assert 'id="quotation-option-status"' in page.text
        assert 'id="quotation-form"' in page.text
        assert 'id="orders-export-search"' in page.text
        assert 'id="orders-export-status"' in page.text
        assert "این فیلترها فقط بر خروجی CSV اعمال می‌شوند" in page.text
        assert '<link rel="stylesheet" href="/static/supplier-lifecycle.css">' in page.text
        assert '<script src="/static/supplier-lifecycle.js" defer></script>' in page.text
        css = client.get("/static/styles.css")
        supplier_css = client.get("/static/supplier-lifecycle.css")
        js = client.get("/static/app.js")
        supplier_js = client.get("/static/supplier-lifecycle.js")
        assert css.status_code == 200
        assert "grid-template-columns" in css.text
        assert supplier_css.status_code == 200
        assert ".supplier-card" in supplier_css.text
        assert js.status_code == 200
        assert supplier_js.status_code == 200
        assert "window.requestAllCommercial" in supplier_js.text
        assert "function buildCsvReportUrl" in js.text
        assert 'q:$("#contracts-search")?.value||""' in js.text
        assert 'q:$("#contract-obligation-search")?.value||""' in js.text
        assert 'overdue_only:$("#contract-obligation-overdue-only")?.checked||false' in js.text
        assert 'q:$("#orders-export-search")?.value||""' in js.text
        assert 'status:$("#orders-export-status")?.value||""' in js.text
        assert "/api/commercial/suppliers" in js.text
        assert "/api/commercial/purchase-orders" in js.text
        assert 'requestAllCommercial("/api/commercial/purchase-orders",company)' in js.text
        assert 'requestAllCommercial("/api/commercial/rfqs",company)' in js.text
        assert 'company_id:String(companyId)' in js.text
        assert 'data-rfq-action="close"' in js.text
        assert "/comparison?company_id=" in js.text
        assert "loadRfqComparison" in js.text
        assert "/invitees?company_id=" in js.text
        assert "function loadQuotationOptions" in js.text
        assert "function loadQuotationInvitees" in js.text
        assert "quotationOptionsRequestId" in js.text
        assert "data-quotation-award" in js.text
        assert "rfq.awarded" not in js.text
        assert "#receipt-form" in js.text
        assert "/api/commercial/stock-transfers" in js.text
        assert 'requestAllCommercial("/api/commercial/inventory",company)' in js.text
        assert "loadStockTransfers" in js.text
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
        assert 'async function loadContractSignatures()' in js.text
        assert '/signatures?company_id=' in js.text
        assert 'function canManageSignatureEvidence(companyId=activeCompanyId)' in js.text
        assert 'if(!canManageSignatureEvidence(company))' in js.text
        assert 'updateSignatureEvidenceAccess()' in js.text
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
        assert "loadContractObligationRegister" in js.text
        assert 'method:"PATCH"' in js.text
        assert "data-obligation-edit" in js.text
        assert "reminder_due_only:" in js.text
        assert 'data-contract-obligations="' in js.text
        assert 'data-contract-versions="' in js.text
        assert 'contractVersionIdempotencyKey(data.company_id,contractId,payload)' in js.text
        assert 'headers:{"Idempotency-Key":idempotencyKey}' in js.text
        assert 'clearContractVersionIdempotencyKey()' in js.text
        assert 'sessionStorage.setItem(CONTRACT_VERSION_PENDING_KEY' in js.text
        assert "/api/audit?company_id=" in js.text
        assert "/items?company_id=" in js.text
        assert 'supplierCreateIdempotencyKey(payload)' in js.text
        assert 'clearSupplierCreateIdempotencyKey()' in js.text
        assert 'sessionStorage.setItem(SUPPLIER_CREATE_PENDING_KEY' in js.text
        assert 'purchaseOrderItemIdempotencyKey(id,payload)' in js.text
        assert 'await purchaseOrderItemIdempotencyKey(id,payload)' in js.text
        assert 'PURCHASE_ORDER_ITEM_PENDING_KEY' in js.text
        assert 'sessionStorage.setItem(storageKey,JSON.stringify(pending))' in js.text
        assert 'clearPurchaseOrderItemIdempotencyKey(id)' in js.text
        assert 'headers:{"Idempotency-Key":idempotencyKey}' in js.text
        assert "/purchase-orders/" in js.text
        assert "refresh-receipts" in js.text
        assert "loadReceiptAllocations" in js.text
        assert "loadReturnAllocations" in js.text
        assert "selectedAllocations" in js.text
        assert "allocationAmountMilli" in js.text
        assert "loadReceipts" in js.text
        assert "Bearer "+'"+sessionToken' in js.text



def test_contract_document_write_idempotency_helper_reuses_and_rotates_scoped_keys():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the document idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const CONTRACT_DOCUMENT_PENDING_KEYS=");
const end = source.indexOf('$("#contract-request-decision-form").addEventListener', start);
assert.ok(start >= 0 && end > start, "document write idempotency helpers were not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const context = {crypto,sessionStorage,TextEncoder,Uint8Array};
const api = vm.runInNewContext(
  helperSource + ";({contractDocumentWriteIdempotencyKey,clearContractDocumentWriteIdempotencyKey})",
  context
);

(async()=>{
  const scope = "generate-docx:company-a:41";
  const payload = {company_id:"company-a",contract_id:41,operation:"generate_docx"};
  const first = await api.contractDocumentWriteIdempotencyKey(scope,payload);
  assert.match(first,/^contract-document-ui-[0-9a-f]{48}$/);
  const replay = await api.contractDocumentWriteIdempotencyKey(scope,payload);
  assert.equal(replay,first,"same logical request must preserve its key");

  const otherScope = "generate-pdf:company-a:41";
  const other = await api.contractDocumentWriteIdempotencyKey(
    otherScope,{...payload,operation:"generate_pdf"}
  );
  assert.notEqual(other,first,"separate document operations must be isolated");

  const changed = await api.contractDocumentWriteIdempotencyKey(
    scope,{...payload,operation:"generate_docx",contract_version:2}
  );
  assert.notEqual(changed,first,"changed logical input must receive a fresh key");

  const restoredContext = {crypto,sessionStorage,TextEncoder,Uint8Array};
  const restoredApi = vm.runInNewContext(
    helperSource + ";({contractDocumentWriteIdempotencyKey,clearContractDocumentWriteIdempotencyKey})",
    restoredContext
  );
  const afterReload = await restoredApi.contractDocumentWriteIdempotencyKey(
    scope,{...payload,operation:"generate_docx",contract_version:2}
  );
  assert.equal(afterReload,changed,"pending keys must survive a page reload in sessionStorage");

  restoredApi.clearContractDocumentWriteIdempotencyKey(scope);
  const newAttempt = await restoredApi.contractDocumentWriteIdempotencyKey(
    scope,{...payload,operation:"generate_docx",contract_version:2}
  );
  assert.notEqual(newAttempt,changed,"successful completion must allow a new future operation");
  const otherStillPending = await restoredApi.contractDocumentWriteIdempotencyKey(
    otherScope,{...payload,operation:"generate_pdf"}
  );
  assert.equal(otherStillPending,other,"clearing one scope must not erase another operation");
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )


def test_contract_workflow_idempotency_helper_reuses_and_rotates_scoped_keys():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the workflow idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const CONTRACT_WORKFLOW_PENDING_KEYS=");
const end = source.indexOf('$("#contract-workflow-form").addEventListener', start);
assert.ok(start >= 0 && end > start, "workflow idempotency helpers were not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const api = vm.runInNewContext(
  helperSource + ";({contractWorkflowIdempotencyKey,clearContractWorkflowIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);

(async()=>{
  const submitScope="submit:company-a:17";
  const submitPayload={company_id:"company-a",contract_id:17,action:"submit"};
  const first=await api.contractWorkflowIdempotencyKey(submitScope,submitPayload);
  assert.match(first,/^contract-workflow-ui-[a-f0-9]{48}$/);
  assert.equal(await api.contractWorkflowIdempotencyKey(submitScope,submitPayload),first);

  const approvalScope="approval:company-a:17:legal";
  const approvalPayload={
    company_id:"company-a",contract_id:17,stage:"legal",
    approver_id:"reviewer@example.com",decision:"approved",comment:"Reviewed"
  };
  const approvalKey=await api.contractWorkflowIdempotencyKey(approvalScope,approvalPayload);
  assert.notEqual(approvalKey,first,"separate workflow stages must have independent keys");

  const changed=await api.contractWorkflowIdempotencyKey(
    submitScope,{...submitPayload,current_version:2}
  );
  assert.notEqual(changed,first,"a changed request fingerprint must rotate the key");

  const reloadedApi=vm.runInNewContext(
    helperSource + ";({contractWorkflowIdempotencyKey,clearContractWorkflowIdempotencyKey})",
    {crypto,sessionStorage,TextEncoder,Uint8Array}
  );
  assert.equal(
    await reloadedApi.contractWorkflowIdempotencyKey(
      submitScope,{...submitPayload,current_version:2}
    ),
    changed,
    "uncertain pending keys must survive a page reload"
  );

  reloadedApi.clearContractWorkflowIdempotencyKey(submitScope);
  const retry=await reloadedApi.contractWorkflowIdempotencyKey(
    submitScope,{...submitPayload,current_version:2}
  );
  assert.notEqual(retry,changed,"a definitive conflict reset permits a fresh operation key");
  assert.equal(
    await reloadedApi.contractWorkflowIdempotencyKey(approvalScope,approvalPayload),
    approvalKey,
    "clearing one workflow must not clear other pending stages"
  );
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )


def test_commercial_receipt_return_idempotency_helper_reuses_and_rotates_scoped_keys():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the commercial write idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const COMMERCIAL_RECEIPT_WRITE_PENDING_KEYS=");
const end = source.indexOf('$("#receipt-form").addEventListener("submit"', start);
assert.ok(start >= 0 && end > start, "commercial receipt/return key helpers were not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const api = vm.runInNewContext(
  helperSource + ";({commercialReceiptWriteIdempotencyKey,clearCommercialReceiptWriteIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);

(async()=>{
  const receiptScope="receipt:company-a:17";
  const receiptPayload={
    company_id:"company-a",warehouse_id:3,receipt_number:"GRN-1",
    amount_minor:12500,notes:"delivered",items:[{order_item_id:7,quantity_milli:1000}]
  };
  const receiptKey=await api.commercialReceiptWriteIdempotencyKey(receiptScope,receiptPayload);
  assert.match(receiptKey,/^commercial-receipt-ui-[a-f0-9]{48}$/);
  assert.equal(
    await api.commercialReceiptWriteIdempotencyKey(receiptScope,receiptPayload),
    receiptKey
  );

  const returnScope="return:company-a:17:21";
  const returnPayload={
    company_id:"company-a",return_number:"RET-1",amount_minor:250,
    reason:"quality rejection",items:[{receipt_item_id:8,quantity_milli:200}]
  };
  const returnKey=await api.commercialReceiptWriteIdempotencyKey(returnScope,returnPayload);
  assert.notEqual(returnKey,receiptKey);

  const changed=await api.commercialReceiptWriteIdempotencyKey(
    receiptScope,{...receiptPayload,notes:"changed"}
  );
  assert.notEqual(changed,receiptKey);

  const reloaded=vm.runInNewContext(
    helperSource + ";({commercialReceiptWriteIdempotencyKey,clearCommercialReceiptWriteIdempotencyKey})",
    {crypto,sessionStorage,TextEncoder,Uint8Array}
  );
  assert.equal(
    await reloaded.commercialReceiptWriteIdempotencyKey(
      receiptScope,{...receiptPayload,notes:"changed"}
    ),
    changed,
    "pending writes must survive reload"
  );
  reloaded.clearCommercialReceiptWriteIdempotencyKey(receiptScope);
  assert.notEqual(
    await reloaded.commercialReceiptWriteIdempotencyKey(
      receiptScope,{...receiptPayload,notes:"changed"}
    ),
    changed
  );
  assert.equal(
    await reloaded.commercialReceiptWriteIdempotencyKey(returnScope,returnPayload),
    returnKey
  );
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_dashboard_navigation_runs_against_multiple_view_elements():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the dashboard navigation behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const match = source.match(/function navigate\(view\)\{([\s\S]*?)\}\$\$\("\.nav-item"\)\.forEach/);
assert.ok(match, "navigate() function was not found or its collection wiring changed");

function makeElement(id, dataset = {}) {
  const values = new Set();
  return {
    id,
    dataset,
    classList: {
      toggle(name, enabled) {
        if (enabled) values.add(name);
        else values.delete(name);
      },
      contains(name) { return values.has(name); }
    }
  };
}
const viewNames = ["overview", "contracts", "templates", "suppliers", "orders", "inventory", "rfqs", "audit"];
const views = viewNames.map(name => makeElement("view-" + name));
const navItems = viewNames.map(name => makeElement("", {view:name}));
const calls = [];
const document = {
  querySelectorAll(selector) {
    if (selector === ".view") return views;
    if (selector === ".nav-item") return navItems;
    throw new Error("Unexpected selector: " + selector);
  }
};
const context = {
  document,
  loadContracts: () => calls.push("contracts"),
  loadContractObligationRegister: () => calls.push("obligations"),
  loadContractSignatures: () => calls.push("signatures"),
  loadContractExpiryWatch: () => calls.push("expiry-watch"),
  loadTemplates: () => calls.push("templates"),
  loadSuppliers: () => calls.push("suppliers"),
  loadMetrics: () => calls.push("metrics"),
  loadOrders: () => calls.push("orders"),
  loadWarehouseOptions: () => calls.push("warehouse-options"),
  loadWarehouses: () => calls.push("warehouses"),
  loadStockCatalog: () => calls.push("stock-catalog"),
  loadPurchaseStockItems: () => calls.push("purchase-stock-items"),
  loadRfqs: () => calls.push("rfqs"),
  loadAudit: () => calls.push("audit")
};
const navigate = vm.runInNewContext("(function navigate(view){" + match[1] + "})", context);
navigate("contracts");
assert.equal(views.find(view => view.id === "view-contracts").classList.contains("hidden"), false);
assert.equal(views.filter(view => view.classList.contains("hidden")).length, viewNames.length - 1);
assert.equal(navItems.find(item => item.dataset.view === "contracts").classList.contains("active"), true);
assert.equal(calls.includes("contracts"), true);
assert.equal(calls.includes("obligations"), true);
assert.equal(calls.includes("signatures"), true);
assert.equal(calls.includes("expiry-watch"), true);
navigate("overview");
assert.equal(views.find(view => view.id === "view-overview").classList.contains("hidden"), false);
assert.equal(navItems.find(item => item.dataset.view === "overview").classList.contains("active"), true);
assert.equal(calls.filter(call => call === "metrics").length, 1);
navigate("inventory");
assert.equal(calls.includes("warehouses"), true);
assert.equal(calls.includes("stock-catalog"), true);
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_signature_register_ui_access_matches_company_roles_and_versions():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the signature register access test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const guardStart = source.indexOf("function canManageSignatureEvidence(companyId=activeCompanyId)");
const guardEnd = source.indexOf("function updateSignatureEvidenceAccess()", guardStart);
const actionsStart = source.indexOf("function signatureEvidenceReviewActions(row,companyId=activeCompanyId)");
const actionsEnd = source.indexOf("function updateSignatureEvidenceAccess()", actionsStart);
assert.ok(guardStart >= 0 && guardEnd > guardStart, "signature evidence role guards were not found");
assert.ok(actionsStart >= 0 && actionsEnd > actionsStart, "version-aware review renderer was not found");

const roleOrder = {user:0,specialist:1,manager:2,senior_manager:3};
const activeCompanyRoles = new Map([
  ["co-user","user"],["co-specialist","specialist"],
  ["co-manager","manager"],["co-senior","senior_manager"]
]);
const context = {
  roleOrder, activeCompanyRoles, authRequired:true,
  activeCompanyId:"co-user", sessionToken:null,
  escapeHtml:value=>String(value)
};
const sourceToEvaluate =
  source.slice(guardStart, guardEnd) + ";" +
  source.slice(actionsStart, actionsEnd) +
  ";({canManageSignatureEvidence,canReviewSignatureEvidence,signatureEvidenceReviewActions})";
const api = vm.runInNewContext(sourceToEvaluate, context);

assert.equal(api.canManageSignatureEvidence("co-user"), false);
assert.equal(api.canManageSignatureEvidence("co-specialist"), false);
assert.equal(api.canManageSignatureEvidence("co-manager"), false, "an unverified role map without a session must not grant access");
assert.equal(api.canReviewSignatureEvidence("co-manager"), false, "review requires an authenticated session");
assert.equal(api.signatureEvidenceReviewActions(
  {id:"old",version_number:1,current_version_number:2,review_status:"pending_review"},"co-manager"
).includes("data-signature-review"), false, "historical evidence must never expose review actions");

context.sessionToken = "authenticated-manager-session";
assert.equal(api.canManageSignatureEvidence("co-manager"), true);
assert.equal(api.canReviewSignatureEvidence("co-manager"), true);
assert.equal(api.canReviewSignatureEvidence("co-user"), false);
assert.equal(api.signatureEvidenceReviewActions(
  {id:"current",version_number:2,current_version_number:2,review_status:"pending_review"},"co-manager"
).includes("data-signature-review='accepted'"), true);

context.authRequired = false;
context.sessionToken = null;
assert.equal(api.canManageSignatureEvidence("co-user"), true, "local development may register evidence");
assert.equal(api.canReviewSignatureEvidence("co-user"), false, "local development must still require a signed-in reviewer");
assert.equal(api.signatureEvidenceReviewActions(
  {id:"current",version_number:2,current_version_number:2,review_status:"pending_review"},"co-user"
).includes("data-signature-login"), true, "unauthenticated development users need a visible login path");

context.sessionToken = "authenticated-user-session";
assert.equal(api.canManageSignatureEvidence("co-user"), false, "an authenticated lower role must not inherit development manager access");
assert.equal(api.canReviewSignatureEvidence("co-user"), false);
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )


def test_contract_amendment_workbench_is_present_and_calls_parent_linked_api():
    root = Path(__file__).parents[1]
    html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")

    assert 'id="contract-amendment-panel"' in html
    assert 'id="contract-amendment-form"' in html
    assert 'name="parent_contract_id"' in html
    assert 'name="before_text"' in html
    assert 'name="after_text"' in html
    assert 'name="amendment_type"' in html
    assert 'id="contract-amendment-diff"' in html
    assert 'id="contract-amendment-child-lineage"' in html
    assert 'data-contract-amendments' in script
    assert 'data-amendment-view' in script
    assert 'parent_version_sha256' in script
    assert 'template.published_body' in script
    assert '"/api/contracts/"+parentId+"/amendments?company_id="' in script
    assert 'data-amendment-open-child' in script
    assert 'amendment_contract_id' in script


def test_expiry_watch_hides_duplicate_renewal_action_and_refreshes_after_changes():
    root = Path(__file__).parents[1]
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    markup = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")

    assert 'id="contract-expiry-watch"' in markup
    assert 'id="contract-expiry-watch-table"' in markup
    render_start = script.index("async function loadContractExpiryWatch()")
    render_end = script.index("async function loadSelectedContractObligations()", render_start)
    renderer = script[render_start:render_end]
    assert "const renewalAction=row.renewal_action_required" in renderer
    assert "پیگیری تمدید باز ثبت شده" in renderer
    assert "data-expiry-renewal=" in renderer

    submit_start = script.index('$("#contract-obligation-form").addEventListener("submit"')
    submit_end = script.index('$("#contract-obligations-table").addEventListener("click"', submit_start)
    submit_handler = script[submit_start:submit_end]
    assert "await loadContractExpiryWatch();" in submit_handler

    transition_start = script.index('$("#contract-obligations-table").addEventListener("click"')
    transition_end = script.index("async function loadContractVersions()", transition_start)
    transition_handler = script[transition_start:transition_end]
    assert "await loadContractExpiryWatch();" in transition_handler


def test_contract_workflow_refreshes_expiry_watch():
    root = Path(__file__).parents[1]
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    start = script.index('#contract-workflow-form").addEventListener("submit"')
    end = script.index('#supplier-form").addEventListener("submit"', start)
    handler = script[start:end]
    assert "loadContracts();loadContractExpiryWatch();" in handler



def test_rfq_supplier_picker_only_submits_active_suppliers_for_the_selected_company():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the RFQ supplier picker behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("let rfqSupplierLoadToken=0;");
const end = source.indexOf("async function loadRfqs()", start);
assert.ok(start >= 0 && end > start, "RFQ supplier picker functions were not found");

let company = "co-a";
let checkedInputs = [];
let deferOneRequest = false;
let releaseOldResponse = null;
const container = {
  innerHTML: "",
  querySelectorAll(selector) {
    assert.equal(selector, 'input[data-rfq-supplier]:checked');
    return checkedInputs.filter(input => input.checked);
  },
  addEventListener() {}
};
const summary = {textContent:""};
const error = {textContent:""};
const companyField = {get value(){return company;},addEventListener(){}};
const refreshButton = {addEventListener(){}};
const responses = {
  "co-a":[
    {id:11,name:"تأمین‌کننده فعال",supplier_code:"A-11",contact_name:"رابط الف",status:"active"},
    {id:12,name:"تأمین‌کننده غیرفعال",supplier_code:"A-12",status:"inactive"},
    {id:13,name:"<script>alert(1)</script>",supplier_code:"A-13",status:"active"}
  ],
  "co-b":[
    {id:11,name:"تأمین‌کننده شرکت دوم",supplier_code:"B-11",status:"active"}
  ]
};
const calls=[];
const context = {
  $(selector) {
    if(selector==="#rfq-form [name=company_id]")return companyField;
    if(selector==="#rfq-supplier-options")return container;
    if(selector==="#refresh-rfq-suppliers")return refreshButton;
    if(selector==="#rfq-supplier-summary")return summary;
    if(selector==="#rfq-supplier-error")return error;
    throw new Error("Unexpected selector: "+selector);
  },
  async requestAllCommercial(path,companyId) {
    calls.push(path+"?company_id="+encodeURIComponent(companyId));
    const key=companyId;
    if(deferOneRequest){
      deferOneRequest=false;
      return new Promise(resolve=>{releaseOldResponse=()=>resolve(responses[key]||[]);});
    }
    return responses[key]||[];
  },
  escapeHtml(value) {
    return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  },
  toast(message) { throw new Error("Unexpected toast: "+message); }
};
const api=vm.runInNewContext(source.slice(start,end)+
  ";({loadRfqSupplierOptions,selectedRfqSupplierIds,updateRfqSupplierSummary})",context);

(async()=>{
  await api.loadRfqSupplierOptions();
  assert.ok(container.innerHTML.includes("تأمین‌کننده فعال"));
  assert.ok(!container.innerHTML.includes("تأمین‌کننده غیرفعال"));
  assert.ok(container.innerHTML.includes("&lt;script&gt;alert(1)&lt;/script&gt;"),"supplier names must be HTML-escaped");
  assert.equal(summary.textContent,"۰ تأمین‌کننده انتخاب شده");

  checkedInputs=[
    {value:"11",checked:true},
    {value:"bad",checked:true},
    {value:"12",checked:false},
    {value:"-4",checked:true}
  ];
  assert.deepEqual(Array.from(api.selectedRfqSupplierIds()),[11]);
  api.updateRfqSupplierSummary();
  assert.equal(summary.textContent,"۱ تأمین‌کننده انتخاب شده");

  await api.loadRfqSupplierOptions();
  assert.ok(container.innerHTML.includes('value="11" checked'),"same-company refresh should retain the user's selection");

  deferOneRequest=true;
  const olderRefresh=api.loadRfqSupplierOptions();
  assert.ok(container.innerHTML.includes("در حال بارگذاری"));
  const newerRefresh=api.loadRfqSupplierOptions();
  await newerRefresh;
  assert.ok(container.innerHTML.includes('value="11" checked'),"overlapping refresh must preserve the selected supplier");
  releaseOldResponse();
  await olderRefresh;
  assert.ok(container.innerHTML.includes('value="11" checked'),"stale response must not erase the winning selection");

  company="co-b";
  checkedInputs=[];
  await api.loadRfqSupplierOptions();
  assert.ok(container.innerHTML.includes("تأمین‌کننده شرکت دوم"));
  assert.ok(!container.innerHTML.includes("checked"),"selection from a different company must not carry over");
  assert.equal(calls.length,5);
  assert.ok(calls.every(path=>path.startsWith("/api/commercial/suppliers?company_id=")));
  console.log("RFQ supplier picker behavior passed");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )


def test_company_switch_reloads_company_scoped_quotation_options():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the company-switch behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("function setActiveCompanyContext(companyId){");
const end = source.indexOf("\nfunction applyCompanyContext", start);
assert.ok(start >= 0 && end > start, "company context function was not found");
const selector = {value:"co-new"};
const roleLabel = {textContent:""};
const calls = [];
const context = {
  activeCompanyId:"co-old",
  activeCompanyRoles:new Map([["co-new","manager"]]),
  roleOrder:{user:0,specialist:1,manager:2,senior_manager:3},
  roleNames:{manager:"مدیر"},
  syncCompanyFields:company=>calls.push("sync:"+company),
  updateSignatureEvidenceAccess:()=>calls.push("permissions"),
  loadQuotationOptions:company=>calls.push("quotation:"+company),
  $:name=>name==="#company-switcher"?selector:roleLabel
};
const fn = vm.runInNewContext("(function(){"+source.slice(start,end)+"; return setActiveCompanyContext;})()", context);
fn("co-new");
assert.equal(context.activeCompanyId,"co-new");
assert.equal(selector.value,"co-new");
assert.equal(roleLabel.textContent,"نقش دسترسی: مدیر");
assert.ok(calls.includes("quotation:co-new"), "changing company must refresh quotation options");
const count = calls.filter(value=>value==="quotation:co-new").length;
fn("co-new");
assert.equal(calls.filter(value=>value==="quotation:co-new").length,count,
  "selecting the already active company must not trigger an unnecessary reload");
""";
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )


def test_csv_report_url_builds_company_scoped_filtered_query():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the CSV report URL behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("function buildCsvReportUrl(");
const end = source.indexOf("\nasync function downloadCsvReport", start);
assert.ok(start >= 0 && end > start, "CSV report URL builder was not found");
const code = source.slice(start, end);
const build = vm.runInNewContext("(function(){"+code+"; return buildCsvReportUrl;})()", {
  URLSearchParams
});
const url = new URL(build("/api/reports/contracts.csv", "co-a", {
  q:"  ACME & Sons  ",status:"approved",contract_type:"service",empty:"  ",disabled:false
}), "https://example.test");
assert.equal(url.searchParams.get("company_id"), "co-a");
assert.equal(url.searchParams.get("q"), "ACME & Sons");
assert.equal(url.searchParams.get("status"), "approved");
assert.equal(url.searchParams.get("contract_type"), "service");
assert.equal(url.searchParams.has("empty"), false);
assert.equal(url.searchParams.has("disabled"), false);
const obligations = new URL(build("/api/reports/contract-obligations.csv","co-a",{overdue_only:true}), "https://example.test");
assert.equal(obligations.searchParams.get("overdue_only"), "true");
""";
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_company_session_management_ui_is_gated_to_senior_managers():
    root = Path(__file__).parents[1]
    html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'id="company-sessions-panel"' in html
    assert 'id="company-sessions-table"' in html
    assert 'id="refresh-company-sessions"' in html
    assert "/api/auth/company-members?company_id=" in script
    assert "/revoke-sessions?company_id=" in script
    assert 'activeCompanyRoles.get(String(companyId||"").trim())==="senior_manager"' in script
    assert "window.confirm(" in script
    assert "companySessionsRequestVersion" in script
    assert script.index("const version=++companySessionsRequestVersion;") < script.index("if(!allowed){")
    assert "member.is_multi_company" not in script
    assert "تعداد شرکت‌ها" not in html
    assert "active_session_count===null" in script
    assert 'در حال دریافت فهرست اعضا…' in script
    assert 'برای مشاهده وارد شوید.' in script
    assert "companySessionsRequestVersion++;" in script

def test_contract_archive_readiness_ignores_out_of_order_selection_responses():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the archive-readiness UI behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("async function fetchContractArchiveReadiness(contractId,companyId){");
const end = source.indexOf("\nconst signatureReviewLabels", start);
assert.ok(start >= 0 && end > start, "archive readiness loader was not found");
const code = source.slice(start, end);

const form = {elements:{company_id:{value:"co-a"},contract_id:{value:"101"}}};
const summary = {textContent:""};
const blockers = {innerHTML:""};
const classes = new Set();
const button = {
  disabled:false,
  dataset:{},
  classList:{
    add:name=>classes.add(name),
    toggle:(name,force)=>force?classes.add(name):classes.delete(name)
  }
};
const pending = [];
const context = {
  activeCompanyId:"co-a",
  $:selector=>({
    "#contract-signature-form":form,
    "#contract-archive-readiness-summary":summary,
    "#contract-archive-readiness-blockers":blockers,
    "#archive-contract-from-readiness":button
  })[selector],
  request:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),
  escapeHtml:value=>String(value)
};
const api = vm.runInNewContext(
  "(function(){" + code + ";return {loadContractArchiveReadiness};})()",
  context
);
const payload = (company, contract) => ({
  company_id:company, contract_id:contract, ready:true, current_version:3,
  signature_count:1, accepted_count:1, pending_count:0, rejected_count:0,
  blockers:[]
});

(async()=>{
  const olderContractRequest = api.loadContractArchiveReadiness();
  form.elements.contract_id.value = "202";
  const currentContractRequest = api.loadContractArchiveReadiness();

  pending[1].resolve(payload("co-a",202));
  const currentContractResult = await currentContractRequest;
  assert.equal(currentContractResult.contract_id,202);
  assert.equal(button.dataset.contractId,"202");
  assert.ok(summary.textContent.includes("نسخه 3 آماده"));

  pending[0].resolve(payload("co-a",101));
  assert.equal(await olderContractRequest,null);
  assert.equal(button.dataset.contractId,"202",
    "late response for the old contract must not replace the current contract");
  assert.equal(summary.textContent,"نسخه 3 آماده بایگانی است. ۱ مدرک امضا · ۱ پذیرفته · ۰ در انتظار · ۰ ردشده");

  form.elements.company_id.value = "co-b";
  form.elements.contract_id.value = "303";
  const olderCompanyRequest = api.loadContractArchiveReadiness();
  form.elements.company_id.value = "co-c";
  form.elements.contract_id.value = "404";
  const currentCompanyRequest = api.loadContractArchiveReadiness();

  pending[3].resolve(payload("co-c",404));
  await currentCompanyRequest;
  assert.equal(button.dataset.companyId,"co-c");
  assert.equal(button.dataset.contractId,"404");

  pending[2].resolve(payload("co-b",303));
  assert.equal(await olderCompanyRequest,null);
  assert.equal(button.dataset.companyId,"co-c",
    "late response for the previous company must not overwrite the current company");
  assert.equal(button.dataset.contractId,"404");
  console.log("Contract archive readiness stale-response behavior passed");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_template_catalog_ui_loader_follows_server_pagination_headers():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the template catalog pagination behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("async function requestWithMetadata(path,options={}){");
const end = source.indexOf("\nfunction formData", start);
assert.ok(start >= 0 && end > start, "shared request helper was not found");
const code = source.slice(start, end);

const responses = [
  {
    body:[{id:1},{id:2}],
    headers:{"X-Has-More":"true"}
  },
  {
    body:[{id:3}],
    headers:{"X-Has-More":"false"}
  }
];
const urls = [];
const authHeaders = [];
const context = {
  API:"",
  sessionToken:"test-session-token",
  FormData:class FormDataStub {},
  URLSearchParams,
  fetch:async(url,options)=>{
    urls.push(url);
    authHeaders.push(options.headers.Authorization);
    const page=responses.shift();
    assert.ok(page, "the UI requested an unexpected extra page");
    return {
      ok:true,
      json:async()=>page.body,
      headers:{get:name=>page.headers[name]??null}
    };
  }
};
const api = vm.runInNewContext(
  "(function(){" + code + ";return {requestAllTemplates};})()",
  context
);

(async()=>{
  const rows=await api.requestAllTemplates("co-template-ui","خدمات");
  assert.equal(JSON.stringify(rows.map(row=>row.id)),"[1,2,3]");
  assert.equal(urls.length,2);
  assert.ok(urls[0].includes("company_id=co-template-ui"));
  assert.ok(urls[0].includes("category="));
  assert.ok(urls[0].includes("limit=250"));
  assert.ok(urls[0].includes("offset=0"));
  assert.ok(urls[1].includes("offset=2"));
  assert.deepEqual(authHeaders,["Bearer test-session-token","Bearer test-session-token"]);
  console.log("Template catalog UI pagination behavior passed");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_contract_catalog_ui_loader_follows_server_pagination_headers():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the contract catalog pagination behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("async function requestWithMetadata(path,options={}){");
const end = source.indexOf("\nfunction formData", start);
assert.ok(start >= 0 && end > start, "shared request helper was not found");
const code = source.slice(start, end);
const responses = [
  {body:[{id:7},{id:6}],headers:{"X-Has-More":"true"}},
  {body:[{id:5}],headers:{"X-Has-More":"false"}}
];
const urls=[];
const authHeaders=[];
const context={
  API:"",sessionToken:"test-contract-session-token",
  FormData:class FormDataStub {},URLSearchParams,
  fetch:async(url,options)=>{
    urls.push(url);authHeaders.push(options.headers.Authorization);
    const page=responses.shift();assert.ok(page,"unexpected extra page");
    return {ok:true,json:async()=>page.body,headers:{get:name=>page.headers[name]??null}};
  }
};
const api=vm.runInNewContext(
  "(function(){"+code+";return {requestAllContracts};})()",context
);
(async()=>{
  const rows=await api.requestAllContracts("co-contract-ui",{q:"annual",status:"approved",contract_type:"service"});
  assert.equal(JSON.stringify(rows.map(row=>row.id)),"[7,6,5]");
  assert.equal(urls.length,2);
  for(const key of ["company_id=co-contract-ui","q=annual","status=approved","contract_type=service","limit=250","offset=0"])assert.ok(urls[0].includes(key),key);
  assert.ok(urls[1].includes("offset=2"));
  assert.deepEqual(authHeaders,["Bearer test-contract-session-token","Bearer test-contract-session-token"]);
  console.log("Contract catalog UI pagination behavior passed");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_commercial_catalog_ui_loader_follows_server_pagination_headers():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the commercial pagination behavior test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("async function requestWithMetadata(path,options={}){");
const end = source.indexOf("\nfunction formData", start);
assert.ok(start >= 0 && end > start, "shared request helper was not found");
const code = source.slice(start, end);
const responses = [
  {body:[{id:12},{id:11}],headers:{"X-Has-More":"true"}},
  {body:[{id:10}],headers:{"X-Has-More":"false"}}
];
const urls=[];
const authHeaders=[];
const context={
  API:"",sessionToken:"test-commercial-session-token",
  FormData:class FormDataStub {},URLSearchParams,
  fetch:async(url,options)=>{
    urls.push(url);authHeaders.push(options.headers.Authorization);
    const page=responses.shift();assert.ok(page,"unexpected extra page");
    return {ok:true,json:async()=>page.body,headers:{get:name=>page.headers[name]??null}};
  }
};
const api=vm.runInNewContext(
  "(function(){"+code+";return {requestAllCommercial};})()",context
);
(async()=>{
  const rows=await api.requestAllCommercial("/api/commercial/stock-items","co-stock-ui",{active_only:false});
  assert.equal(JSON.stringify(rows.map(row=>row.id)),"[12,11,10]");
  assert.equal(urls.length,2);
  for(const key of ["/api/commercial/stock-items?","company_id=co-stock-ui","active_only=false","limit=250","offset=0"])assert.ok(urls[0].includes(key),key);
  assert.ok(urls[1].includes("offset=2"));
  assert.deepEqual(authHeaders,["Bearer test-commercial-session-token","Bearer test-commercial-session-token"]);
  console.log("Commercial catalog UI pagination behavior passed");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_receipt_and_return_forms_send_scoped_idempotency_keys_and_retain_uncertain_retries():
    script = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )
    receipt_start = script.index('$("#receipt-form").addEventListener("submit"')
    return_start = script.index('$("#return-form").addEventListener("submit"', receipt_start)
    refresh_start = script.index('$("#refresh-orders").addEventListener', return_start)
    receipt_handler = script[receipt_start:return_start]
    return_handler = script[return_start:refresh_start]
    for handler in (receipt_handler, return_handler):
        assert 'headers:{"Idempotency-Key":key}' in handler
        assert "if(err.status===409&&pendingScope)" in handler
        assert "clearCommercialReceiptWriteIdempotencyKey(pendingScope)" in handler
        assert "finally{if(submit)submit.disabled=false}" in handler
    assert 'const scope="receipt:"+String(d.company_id)+":"+orderId;' in receipt_handler
    assert 'const scope="return:"+String(d.company_id)+":"+orderId+":"+receiptId;' in return_handler




def test_purchase_order_issue_idempotency_helper_reuses_and_clears_company_order_scopes():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the purchase-order issue idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const PURCHASE_ORDER_ISSUE_PENDING_KEY=");
const end = source.indexOf('$("#issue-order-form").addEventListener("submit"', start);
assert.ok(start >= 0 && end > start, "purchase-order issue idempotency helper was not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = () => vm.runInNewContext(
  helperSource + ";({purchaseOrderIssueIdempotencyKey,clearPurchaseOrderIssueIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);

(async()=>{
  const api = makeApi();
  const first = await api.purchaseOrderIssueIdempotencyKey("company-a",41);
  assert.match(first,/^po-issue-ui-[0-9a-f]{48}$/);
  const replay = await api.purchaseOrderIssueIdempotencyKey("company-a",41);
  assert.equal(replay,first,"same company/order issue must preserve its key");

  const otherOrder = await api.purchaseOrderIssueIdempotencyKey("company-a",42);
  const otherCompany = await api.purchaseOrderIssueIdempotencyKey("company-b",41);
  assert.notEqual(otherOrder,first,"different orders must use independent keys");
  assert.notEqual(otherCompany,first,"different companies must use independent keys");

  const afterReload = await makeApi().purchaseOrderIssueIdempotencyKey("company-a",41);
  assert.equal(afterReload,first,"pending issue key must survive page reload");

  api.clearPurchaseOrderIssueIdempotencyKey("company-a",41);
  const nextAttempt = await api.purchaseOrderIssueIdempotencyKey("company-a",41);
  assert.notEqual(nextAttempt,first,"successful or definitive-conflict completion must allow a new key");
  assert.equal(
    await api.purchaseOrderIssueIdempotencyKey("company-a",42),otherOrder,
    "clearing one purchase order must not clear a different order"
  );
  assert.equal(
    await api.purchaseOrderIssueIdempotencyKey("company-b",41),otherCompany,
    "clearing one company must not clear another company's pending key"
  );
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_purchase_order_issue_form_sends_idempotency_key_and_preserves_uncertain_retries():
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    issue_form_start = index_html.index('id="issue-order-form"')
    issue_form = index_html[issue_form_start:index_html.index("</form>", issue_form_start)]
    assert '<button type="submit" class="primary wide">صدور سفارش</button>' in issue_form
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    start = script.index('$("#issue-order-form").addEventListener("submit"')
    handler = script[start:]
    assert "if(submit?.disabled)return" in handler
    assert "submit.disabled=true" in handler
    assert "purchaseOrderIssueIdempotencyKey(company,orderId)" in handler
    assert 'headers:{"Idempotency-Key":key}' in handler
    assert "clearPurchaseOrderIssueIdempotencyKey(company,orderId)" in handler
    assert "if(err.status===409&&pendingScope)" in handler
    assert "finally{\n    if(submit)submit.disabled=false;\n  }" in handler
    assert 'method:"POST"' in handler



def test_rfq_quotation_idempotency_helper_reuses_scopes_and_rotates_changed_payload():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the RFQ quotation idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const RFQ_QUOTATION_PENDING_KEY=");
const end = source.indexOf('$("#quotation-form").addEventListener("submit"', start);
assert.ok(start >= 0 && end > start, "RFQ quotation idempotency helper was not found");
const helperSource = source.slice(start, end);
const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = () => vm.runInNewContext(
  helperSource + ";({rfqQuotationIdempotencyKey,clearRfqQuotationIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);
(async()=>{
  const api = makeApi();
  const payload = {supplier_id:7,amount_minor:10000,currency:"IRR",delivery_days:3,notes:"پیشنهاد پایه"};
  const first = await api.rfqQuotationIdempotencyKey("company-a",12,7,payload);
  assert.match(first,/^rfq-quotation-ui-[0-9a-f]{48}$/);
  assert.equal(await api.rfqQuotationIdempotencyKey("company-a",12,7,payload),first,
    "same company/RFQ/supplier/payload must preserve the key");
  assert.notEqual(await api.rfqQuotationIdempotencyKey("company-a",12,8,{...payload,supplier_id:8}),first,
    "different suppliers must be isolated");
  assert.notEqual(await api.rfqQuotationIdempotencyKey("company-b",12,7,payload),first,
    "different companies must be isolated");
  assert.notEqual(await api.rfqQuotationIdempotencyKey("company-a",13,7,payload),first,
    "different RFQs must be isolated");
  const reloaded = await makeApi().rfqQuotationIdempotencyKey("company-a",12,7,payload);
  assert.equal(reloaded,first,"pending key must survive page reload");
  const storageKey = "holdingSmart.rfqQuotation.pending.v1:company-a:12:7";
  const stored = JSON.parse(storage.get(storageKey));
  storage.set(storageKey,JSON.stringify({...stored,key:""}));
  const repaired = await api.rfqQuotationIdempotencyKey("company-a",12,7,payload);
  assert.notEqual(repaired,first,"an invalid stored key must be replaced before sending a write");
  const changed = await api.rfqQuotationIdempotencyKey("company-a",12,7,{...payload,amount_minor:20000});
  assert.notEqual(changed,first,"changed quotation payload must rotate the key");
  api.clearRfqQuotationIdempotencyKey("company-a",12,7);
  const retry = await api.rfqQuotationIdempotencyKey("company-a",12,7,{...payload,amount_minor:20000});
  assert.notEqual(retry,changed,"clearing a definitive completion/conflict must permit a new attempt");
  assert.notEqual(await api.rfqQuotationIdempotencyKey("company-a",12,8,{...payload,supplier_id:8}),first,
    "clearing one supplier's quote must not clear another supplier's scope");
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_rfq_quotation_form_sends_idempotency_key_and_preserves_uncertain_retries():
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    form_start = index_html.index('id="quotation-form"')
    form = index_html[form_start:index_html.index("</form>", form_start)]
    assert '<button type="submit" class="primary wide">ثبت پیشنهاد</button>' in form
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    start = script.index('$("#quotation-form").addEventListener("submit"')
    handler = script[start:]
    assert "if(submit?.disabled)return" in handler
    assert "submit.disabled=true" in handler
    assert "rfqQuotationIdempotencyKey(company,rfqId,supplierId,payload)" in handler
    assert 'headers:{"Idempotency-Key":key}' in handler
    assert "clearRfqQuotationIdempotencyKey(company,rfqId,supplierId)" in handler
    assert "if(err.status===409&&pendingScope)" in handler
    assert "finally{\n    if(submit)submit.disabled=false;\n  }" in handler
    assert 'method:"POST"' in handler



def test_rfq_create_idempotency_helper_reuses_company_number_scope_and_canonical_invitation_set():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the RFQ create idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const RFQ_CREATE_PENDING_KEY=");
const end = source.indexOf('$("#rfq-form").addEventListener("submit"', start);
assert.ok(start >= 0 && end > start, "RFQ create idempotency helper was not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = () => vm.runInNewContext(
  helperSource + ";({rfqCreateIdempotencyKey,clearRfqCreateIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);
const payload = {
  company_id:"company-a",rfq_number:"RFQ-2026-001",title:"مواد اولیه",
  description:"شرح استعلام",contract_id:null,response_due_date:"2026-12-31",
  supplier_ids:[9,3,7]
};

(async()=>{
  const api = makeApi();
  const first = await api.rfqCreateIdempotencyKey(payload);
  assert.match(first,/^rfq-create-ui-[0-9a-f]{48}$/);
  assert.equal(
    await api.rfqCreateIdempotencyKey({...payload,supplier_ids:[7,9,3]}),
    first,
    "supplier invitation ordering must not change the logical create-request key"
  );
  assert.notEqual(
    await api.rfqCreateIdempotencyKey({...payload,company_id:"company-b"}),
    first,
    "different companies must use different RFQ keys"
  );
  assert.notEqual(
    await api.rfqCreateIdempotencyKey({...payload,rfq_number:"RFQ-2026-002"}),
    first,
    "different RFQ numbers must use different keys"
  );

  const afterReload = await makeApi().rfqCreateIdempotencyKey(payload);
  assert.equal(afterReload,first,"pending RFQ create key must survive page reload");

  const changed = await api.rfqCreateIdempotencyKey({...payload,title:"عنوان اصلاح شده"});
  assert.notEqual(changed,first,"changed RFQ content must rotate the key");

  const storageKey = "holdingSmart.rfqCreate.pending.v1:company-a:RFQ-2026-001";
  const stored = JSON.parse(storage.get(storageKey));
  storage.set(storageKey,JSON.stringify({...stored,key:""}));
  const repaired = await api.rfqCreateIdempotencyKey({...payload,title:"عنوان اصلاح شده"});
  assert.notEqual(repaired,changed,"invalid persisted keys must be regenerated");

  api.clearRfqCreateIdempotencyKey("company-a","RFQ-2026-001");
  const next = await api.rfqCreateIdempotencyKey({...payload,title:"عنوان اصلاح شده"});
  assert.notEqual(next,repaired,"success or definitive conflict must permit a fresh command");
  assert.equal(
    await api.rfqCreateIdempotencyKey({...payload,company_id:"company-b"}),
    await makeApi().rfqCreateIdempotencyKey({...payload,company_id:"company-b"}),
    "clearing one company's RFQ must not disturb the other company's pending key"
  );
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_rfq_create_form_sends_idempotency_key_and_preserves_uncertain_retries():
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    form_start = index_html.index('id="rfq-form"')
    form = index_html[form_start:index_html.index("</form>", form_start)]
    assert '<button type="submit" class="primary wide">ایجاد استعلام</button>' in form

    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    start = script.index('const RFQ_CREATE_PENDING_KEY=')
    handler_start = script.index('$("#rfq-form").addEventListener("submit"', start)
    handler_end = script.index("const roleOrder=", handler_start)
    helper_and_handler = script[start:handler_end]
    handler = script[handler_start:handler_end]
    assert "supplier_ids:Array.isArray(payload?.supplier_ids)" in helper_and_handler
    assert 'method:"POST",headers:{"Idempotency-Key":key}' in handler
    assert "rfqCreateIdempotencyKey(data)" in handler
    assert "if(submit?.disabled)return" in handler
    assert "submit.disabled=true" in handler
    assert "clearRfqCreateIdempotencyKey(data.company_id,data.rfq_number)" in handler
    assert "if(err.status===409&&pendingScope)" in handler
    assert "finally{\n    if(submit)submit.disabled=false;\n  }" in handler
    assert 'method:"POST"' in handler



def test_purchase_order_create_idempotency_helper_reuses_scoped_payload_and_recovers_invalid_storage():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the purchase-order create idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const PURCHASE_ORDER_CREATE_PENDING_KEY=");
const end = source.indexOf('$("#purchase-order-form").addEventListener("submit"', start);
assert.ok(start >= 0 && end > start, "purchase-order create idempotency helper was not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key, value) { storage.set(key, String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = () => vm.runInNewContext(
  helperSource + ";({purchaseOrderCreateIdempotencyKey,clearPurchaseOrderCreateIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);
const payload = {
  company_id:"company-a",po_number:"PO-2026-001",quotation_id:57,
  award_reason:"تطبیق فنی و اقتصادی مناسب و زمان تحویل قابل قبول"
};

(async()=>{
  const api = makeApi();
  const first = await api.purchaseOrderCreateIdempotencyKey(payload);
  assert.match(first,/^po-create-ui-[0-9a-f]{48}$/);
  assert.equal(
    await api.purchaseOrderCreateIdempotencyKey({...payload,company_id:" company-a ",po_number:" PO-2026-001 "}),
    first,
    "trimmed company and PO identity must remain stable"
  );
  const afterReload = await makeApi().purchaseOrderCreateIdempotencyKey(payload);
  assert.equal(afterReload,first,"pending PO create key must survive reload");

  const otherCompany = await api.purchaseOrderCreateIdempotencyKey({...payload,company_id:"company-b"});
  const otherPo = await api.purchaseOrderCreateIdempotencyKey({...payload,po_number:"PO-2026-002"});
  assert.notEqual(otherCompany,first,"companies must be isolated");
  assert.notEqual(otherPo,first,"purchase-order numbers must be isolated");

  const changedQuotation = await api.purchaseOrderCreateIdempotencyKey({...payload,quotation_id:58});
  assert.notEqual(changedQuotation,first,"changed winner quotation must rotate the key");
  const changedReason = await api.purchaseOrderCreateIdempotencyKey({...payload,award_reason:"دلیل انتخاب متفاوت با جزئیات کافی برای ثبت"});
  assert.notEqual(changedReason,first,"changed award rationale must rotate the key");

  const storageKey = "holdingSmart.purchaseOrderCreate.pending.v1:company-a:PO-2026-001";
  const stored = JSON.parse(storage.get(storageKey));
  storage.set(storageKey,JSON.stringify({...stored,key:""}));
  const repaired = await api.purchaseOrderCreateIdempotencyKey(payload);
  assert.notEqual(repaired,first,"invalid persisted key must be regenerated");

  api.clearPurchaseOrderCreateIdempotencyKey("company-a","PO-2026-001");
  const fresh = await api.purchaseOrderCreateIdempotencyKey(payload);
  assert.notEqual(fresh,repaired,"success or definitive conflict must allow a fresh command");
  assert.equal(
    await api.purchaseOrderCreateIdempotencyKey({...payload,company_id:"company-b"}),otherCompany,
    "clearing one company must not clear another company's pending order key"
  );
  assert.equal(
    await api.purchaseOrderCreateIdempotencyKey({...payload,po_number:"PO-2026-002"}),otherPo,
    "clearing one PO must not clear a different PO's pending key"
  );
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_purchase_order_create_form_sends_idempotency_key_and_preserves_uncertain_retries():
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    form_start = index_html.index('id="purchase-order-form"')
    form = index_html[form_start:index_html.index("</form>", form_start)]
    assert '<button type="submit" class="primary wide">ایجاد سفارش خرید</button>' in form

    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    helper_start = script.index("const PURCHASE_ORDER_CREATE_PENDING_KEY=")
    handler_start = script.index('$("#purchase-order-form").addEventListener("submit"', helper_start)
    handler_end = script.index('const PURCHASE_ORDER_ISSUE_PENDING_KEY=', handler_start)
    helper_and_handler = script[helper_start:handler_end]
    handler = script[handler_start:handler_end]
    assert "purchaseOrderCreateIdempotencyKey(payload)" in handler
    assert 'headers:{"Idempotency-Key":key}' in handler
    assert "if(submit?.disabled)return" in handler
    assert "submit.disabled=true" in handler
    assert "clearPurchaseOrderCreateIdempotencyKey(payload.company_id,payload.po_number)" in handler
    assert "if(err.status===409&&pendingScope)" in handler
    assert "finally{\n    if(submit)submit.disabled=false;\n  }" in handler
    assert "award_reason:String(d.award_reason||\"\").trim()" in handler
    assert "const PURCHASE_ORDER_CREATE_PENDING_KEY=" in helper_and_handler



def test_rfq_transition_idempotency_helper_survives_unavailable_storage_and_clears_one_scope():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the RFQ transition idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf('const RFQ_TRANSITION_PENDING_KEYS=');
const end = source.indexOf("async function loadRfqs()", start);
assert.ok(start >= 0 && end > start, "RFQ transition idempotency helpers were not found");
const helperSource = source.slice(start, end);

let nonce = 0;
const unavailableStorage = {
  getItem() { throw new Error("Storage is disabled"); },
  setItem() { throw new Error("Storage is disabled"); },
  removeItem() { throw new Error("Storage is disabled"); }
};
const crypto = {
  subtle: {
    async digest(algorithm, data) {
      assert.equal(algorithm, "SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = storage => vm.runInNewContext(
  helperSource + ";({rfqTransitionIdempotencyKey,clearRfqTransitionIdempotencyKey})",
  {crypto,sessionStorage:storage,TextEncoder,Uint8Array}
);

(async()=>{
  const fallbackApi = makeApi(unavailableStorage);
  const closeScope = "close:company-a:21";
  const cancelScope = "cancel:company-a:21";
  const otherCompanyScope = "close:company-b:21";
  const payload = {company_id:"company-a",rfq_id:21};

  const closeFirst = await fallbackApi.rfqTransitionIdempotencyKey(closeScope,payload);
  assert.match(closeFirst,/^rfq-transition-ui-[0-9a-f]{48}$/);
  assert.equal(
    await fallbackApi.rfqTransitionIdempotencyKey(closeScope,payload),
    closeFirst,
    "the in-memory fallback must preserve a key when browser storage is unavailable"
  );
  const cancelFirst = await fallbackApi.rfqTransitionIdempotencyKey(cancelScope,payload);
  const otherCompanyFirst = await fallbackApi.rfqTransitionIdempotencyKey(
    otherCompanyScope,{company_id:"company-b",rfq_id:21}
  );
  assert.notEqual(cancelFirst,closeFirst,"close and cancel are separate commands");
  assert.notEqual(otherCompanyFirst,closeFirst,"company scopes must be independent");

  fallbackApi.clearRfqTransitionIdempotencyKey(closeScope);
  const newClose = await fallbackApi.rfqTransitionIdempotencyKey(closeScope,payload);
  assert.notEqual(newClose,closeFirst,"clearing one scope must permit a new command");
  assert.equal(
    await fallbackApi.rfqTransitionIdempotencyKey(cancelScope,payload),
    cancelFirst,
    "clearing close must preserve cancel pending key"
  );
  assert.equal(
    await fallbackApi.rfqTransitionIdempotencyKey(otherCompanyScope,{company_id:"company-b",rfq_id:21}),
    otherCompanyFirst,
    "clearing one company must preserve another company's pending key"
  );

  const stored = new Map();
  const storage = {
    getItem(key) { return stored.has(key) ? stored.get(key) : null; },
    setItem(key,value) { stored.set(key,String(value)); },
    removeItem(key) { stored.delete(key); }
  };
  const storedApi = makeApi(storage);
  const storedScope = "close:company-c:31";
  const storedPayload = {company_id:"company-c",rfq_id:31};
  const storedKey = await storedApi.rfqTransitionIdempotencyKey(storedScope,storedPayload);
  const storageKey = "holdingSmart.rfqTransition.pending.v1";
  const pending = JSON.parse(stored.get(storageKey));
  pending[storedScope].key = "";
  stored.set(storageKey,JSON.stringify(pending));
  const repaired = await storedApi.rfqTransitionIdempotencyKey(storedScope,storedPayload);
  assert.notEqual(repaired,storedKey,"invalid persisted keys must be regenerated");
  assert.equal(
    await makeApi(storage).rfqTransitionIdempotencyKey(storedScope,storedPayload),
    repaired,
    "repaired key must persist through page reload"
  );
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_rfq_transition_ui_clears_definitive_conflict_and_preserves_uncertain_retry():
    script = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )
    start = script.index('$("#rfqs-table").addEventListener("click"')
    end = script.index('$("#rfq-comparison-table").addEventListener("click"', start)
    handler = script[start:end]
    assert "rfqTransitionIdempotencyKey(scope,transitionPayload)" in handler
    assert 'headers:{"Idempotency-Key":idempotencyKey}' in handler
    assert "clearRfqTransitionIdempotencyKey(scope)" in handler
    assert "if(err.status===409)clearRfqTransitionIdempotencyKey(scope)" in handler
    assert "finally{button.disabled=false}" in handler
    assert 'method:"POST"' in handler



def test_stock_transfer_create_idempotency_helper_fingerprints_company_transfer_and_inventory_lines():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the stock transfer idempotency helper test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const nodeCrypto = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const STOCK_TRANSFER_CREATE_PENDING_KEY=");
const end = source.indexOf('$("#stock-transfer-form")?.addEventListener', start);
assert.ok(start >= 0 && end > start, "stock transfer idempotency helper was not found");
const helperSource = source.slice(start, end);

const storage = new Map();
let nonce = 0;
const sessionStorage = {
  getItem(key) { return storage.has(key) ? storage.get(key) : null; },
  setItem(key,value) { storage.set(key,String(value)); },
  removeItem(key) { storage.delete(key); }
};
const crypto = {
  subtle: {
    async digest(algorithm,data) {
      assert.equal(algorithm,"SHA-256");
      return nodeCrypto.createHash("sha256").update(Buffer.from(data)).digest();
    }
  },
  getRandomValues(bytes) {
    nonce += 1;
    bytes.fill(nonce);
    return bytes;
  }
};
const makeApi = () => vm.runInNewContext(
  helperSource+";({stockTransferCreateIdempotencyKey,clearStockTransferCreateIdempotencyKey})",
  {crypto,sessionStorage,TextEncoder,Uint8Array}
);
const payload = {
  company_id:"company-a",transfer_number:"TR-2026-001",
  source_warehouse_id:4,destination_warehouse_id:8,notes:"انتقال بین انبارها",
  items:[{stock_item_id:17,quantity_milli:2500},{stock_item_id:18,quantity_milli:1000}]
};

(async()=>{
  const api=makeApi();
  const first=await api.stockTransferCreateIdempotencyKey(payload);
  assert.match(first,/^stock-transfer-ui-[0-9a-f]{48}$/);
  assert.equal(
    await api.stockTransferCreateIdempotencyKey({...payload,company_id:" company-a ",transfer_number:" TR-2026-001 "}),
    first,"trimmed company/transfer identity must preserve the logical key"
  );
  assert.equal(
    await makeApi().stockTransferCreateIdempotencyKey(payload),
    first,"pending transfer key must survive page reload"
  );

  const otherCompany=await api.stockTransferCreateIdempotencyKey({...payload,company_id:"company-b"});
  const otherTransfer=await api.stockTransferCreateIdempotencyKey({...payload,transfer_number:"TR-2026-002"});
  const otherDestination=await api.stockTransferCreateIdempotencyKey({...payload,destination_warehouse_id:9});
  const changedItems=await api.stockTransferCreateIdempotencyKey({
    ...payload,items:[{stock_item_id:17,quantity_milli:3500},{stock_item_id:18,quantity_milli:1000}]
  });
  const reorderedItems=await api.stockTransferCreateIdempotencyKey({...payload,items:[...payload.items].reverse()});
  assert.notEqual(otherCompany,first,"company scopes must be isolated");
  assert.notEqual(otherTransfer,first,"transfer numbers must be isolated");
  assert.notEqual(otherDestination,first,"warehouse destination must be fingerprinted");
  assert.notEqual(changedItems,first,"line quantity changes must rotate the request key");
  assert.notEqual(reorderedItems,first,"the exact submitted line order is included in the request fingerprint");

  const storageKey="holdingSmart.stockTransferCreate.pending.v1:company-a:TR-2026-001";
  const pending=JSON.parse(storage.get(storageKey));
  storage.set(storageKey,JSON.stringify({...pending,key:""}));
  const repaired=await api.stockTransferCreateIdempotencyKey(payload);
  assert.notEqual(repaired,first,"invalid persisted key must be regenerated");
  api.clearStockTransferCreateIdempotencyKey("company-a","TR-2026-001");
  const next=await api.stockTransferCreateIdempotencyKey(payload);
  assert.notEqual(next,repaired,"a completed/definitively conflicted scope may start a fresh command");
  assert.equal(
    await api.stockTransferCreateIdempotencyKey({...payload,company_id:"company-b"}),otherCompany,
    "clearing one company must preserve another company's pending key"
  );
  assert.equal(
    await api.stockTransferCreateIdempotencyKey({...payload,transfer_number:"TR-2026-002"}),otherTransfer,
    "clearing one transfer must preserve another transfer's pending key"
  );
})().catch(error=>{console.error(error);process.exit(1);});
"""
    subprocess.run([node, "-e", script, str(app_js)], check=True, capture_output=True, text=True)


def test_stock_transfer_form_sends_idempotency_key_and_preserves_uncertain_retries():
    script=(Path(__file__).resolve().parents[1]/"app"/"static"/"app.js").read_text(encoding="utf-8")
    start=script.index('$("#stock-transfer-form")?.addEventListener')
    end=script.index('$("#stock-transfer-form [name=company_id]")?.addEventListener',start)
    handler=script[start:end]
    assert "stockTransferCreateIdempotencyKey(payload)" in handler
    assert "headers:{'Idempotency-Key':key}" in handler
    assert "if(submit?.disabled)return" in handler
    assert "submit.disabled=true" in handler
    assert "clearStockTransferCreateIdempotencyKey(payload.company_id,payload.transfer_number)" in handler
    assert "if(err.status===409&&pendingScope)" in handler
    assert "finally{\n    if(submit)submit.disabled=false;\n  }" in handler
    assert "method:'POST'" in handler
