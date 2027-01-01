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
        assert 'name="file" type="file" accept=".pdf,.docx,.xlsx,.png,.jpg,.jpeg,.zip" multiple required' in page.text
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
        assert page.text.count('<link rel="stylesheet" href="/static/supplier-lifecycle.css">') == 1
        assert page.text.count('<script src="/static/supplier-lifecycle.js" defer></script>') == 1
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
        assert 'id="supplier-import-panel"' in supplier_js.text
        assert 'id="supplier-csv-import-form"' in supplier_js.text
        assert 'const endpoint=extension==="xlsx"?"supplier-xlsx":"supplier-csv"' in supplier_js.text
        assert 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in supplier_js.text
        assert '/api/imports/batches/' in supplier_js.text
        assert 'supplier-import-save-decisions' in supplier_js.text
        assert 'supplier-import-commit' in supplier_js.text
        assert 'supplier-import-cancel' in supplier_js.text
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
        assert "async function uploadContractDocumentBatch" in js.text
        assert "preflight_only=true" in js.text
        assert 'payload.append("files",file,file.name)' in js.text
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
    assert 'const scope="admin-session-revoke:"+company+":"+targetUserId;' in script
    assert 'contractWorkflowIdempotencyKey(scope,' in script
    assert 'headers:{"Idempotency-Key":key}' in script
    assert 'clearContractWorkflowIdempotencyKey(scope)' in script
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


def test_contract_version_creation_refreshes_version_bound_archive_panels():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the contract-version UI regression test.")

    app_js = Path(__file__).parents[1] / "app" / "static" / "app.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf('$("#contract-version-form").addEventListener("submit",async e=>{');
const end = source.indexOf("\nasync function loadSuppliers()", start);
assert.ok(start >= 0 && end > start, "contract version submit handler was not found");
const code = source.slice(start, end);

const submitButton = {disabled:false};
const form = {querySelector:()=>submitButton};
const fields = new Map([
  ["#contract-workflow-form [name=contract_id]", {value:""}],
  ["#contract-document-form [name=company_id]", {value:"old-company"}],
  ["#contract-document-form [name=contract_id]", {value:"1"}],
  ["#contract-signature-form [name=company_id]", {value:"old-company"}],
  ["#contract-signature-form [name=contract_id]", {value:"1"}],
  ["#contract-workflow-result", {textContent:"old status"}]
]);
const calls = [];
const context = {
  $:selector=>selector==="#contract-version-form"?form:fields.get(selector),
  formData:()=>({company_id:"co-version-2",contract_id:"42",title:"نسخه دوم",body:"متن جدید",created_by:"manager"}),
  contractVersionIdempotencyKey:async()=>"contract-version-test-key-0001",
  request:async(url,options)=>{
    calls.push({name:"request",url,options});
    return {version_number:2};
  },
  clearContractVersionIdempotencyKey:()=>calls.push({name:"clear-idempotency"}),
  toast:message=>calls.push({name:"toast",message}),
  loadContracts:async()=>calls.push({name:"contracts"}),
  loadContractVersions:async()=>calls.push({name:"versions"}),
  loadContractDocuments:async()=>calls.push({name:"documents"}),
  loadContractSignatures:async()=>calls.push({name:"signatures"}),
  loadContractArchiveReadiness:async()=>calls.push({name:"archive-readiness"})
};
form.addEventListener=(event,callback)=>{
  assert.equal(event,"submit");
  context.__listener=callback;
};
vm.runInNewContext(code,context);
(async()=>{
  await context.__listener({preventDefault(){},currentTarget:form});
  assert.equal(fields.get("#contract-workflow-form [name=contract_id]").value,"42");
  assert.equal(fields.get("#contract-document-form [name=company_id]").value,"co-version-2");
  assert.equal(fields.get("#contract-document-form [name=contract_id]").value,"42");
  assert.equal(fields.get("#contract-signature-form [name=company_id]").value,"co-version-2");
  assert.equal(fields.get("#contract-signature-form [name=contract_id]").value,"42");
  for(const name of ["contracts","versions","documents","signatures","archive-readiness"]) {
    assert.ok(calls.some(call=>call.name===name), `missing refresh: ${name}`);
  }
  assert.equal(submitButton.disabled,false);
})().catch(error=>{console.error(error);process.exitCode=1});
"""
    subprocess.run(
        [node, "-e", script, str(app_js)],
        check=True,
        capture_output=True,
        text=True,
    )

def test_draft_contract_metadata_editor_is_versioned_scoped_and_idempotent():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app" / "static"
    html = (root / "index.html").read_text(encoding="utf-8")
    source = (root / "app.js").read_text(encoding="utf-8")
    assert 'name="metadata_edit_contract_id"' in html
    assert 'name="metadata_edit_expected_version"' in html
    assert 'id="cancel-contract-metadata-edit"' in html
    assert 'data-contract-metadata-edit=' in source
    assert 'x.status==="draft"&&x.archive_status!=="archived"' in source
    assert 'method:"PATCH"' in source
    assert '"/api/contracts/"+editId+"/metadata"' in source
    assert 'payload.expected_current_version=expectedVersion' in source
    assert 'headers:{"Idempotency-Key":key}' in source
    assert 'clearContractWorkflowIdempotencyKey(scope)' in source
    assert 'resetContractMetadataEditor(companyId)' in source
    assert 'if(canManageSignatureEvidence(companyId))' in source
    assert 'refreshes.push(loadContractArchiveReadiness())' in source
    assert "بررسی آمادگی بایگانی فقط برای نقش مدیر یا مدیر ارشد در دسترس است." in source

def test_direct_contract_creation_ui_uses_persistent_idempotency_key():
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    handler_start = source.index('$("#contract-form").addEventListener')
    handler_end = source.index('$("#refresh-contracts").addEventListener', handler_start)
    handler = source[handler_start:handler_end]
    assert 'const scope="create:"+companyId' in handler
    assert "contractWorkflowIdempotencyKey(scope,idemPayload)" in handler
    assert 'headers:{"Idempotency-Key":key}' in handler
    assert "clearContractWorkflowIdempotencyKey(scope)" in handler
