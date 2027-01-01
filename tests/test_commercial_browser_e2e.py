"""Authenticated real-browser procurement lifecycle regression (Playwright).

The suite exercises the rendered supplier/RFQ/quotation/purchase-order/receipt/
quality/return screens. API calls are used only for the authentication preflight;
all commercial business operations are performed through Chromium UI controls.
"""
from __future__ import annotations

import base64
import io
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from openpyxl import Workbook


pytestmark = pytest.mark.skipif(
    os.getenv("HOLDING_SMART_BROWSER_E2E") != "1",
    reason="Run only in the dedicated Playwright browser-e2e job.",
)


def test_authenticated_rfq_to_receipt_quality_and_return_in_browser(tmp_path, monkeypatch):
    database_path = tmp_path / "commercial-browser-e2e.sqlite3"
    document_root = tmp_path / "encrypted-commercial-documents"
    document_root.mkdir(mode=0o700)

    environment = os.environ.copy()
    environment.update(
        {
            "DATABASE_URL": "",
            "DATABASE_ADMIN_URL": "",
            "MIGRATIONS_DATABASE_URL": "",
            "DATABASE_PROVISIONER_URL": "",
            "HOLDING_SMART_DB": str(database_path),
            "HOLDING_SMART_DOCUMENT_ROOT": str(document_root),
            "HOLDING_SMART_DOCUMENT_KEY": base64.urlsafe_b64encode(
                bytes(range(32))
            ).decode("ascii"),
            "HOLDING_SMART_AUTH_REQUIRED": "true",
            "HOLDING_SMART_ENV": "development",
            "HOLDING_RLS_SECRET": "browser-commercial-e2e-secret-0123456789abcdef0123456789abcdef",
        }
    )
    for name, value in environment.items():
        if name.startswith("HOLDING_"):
            monkeypatch.setenv(name, value)

    from fastapi.testclient import TestClient

    import app.database as database
    from app.auth import create_user_membership
    from app.main import app

    # Pin provisioning to the same temporary database as the isolated server.
    monkeypatch.setattr(database, "DB_PATH", database_path)

    company_id = "browser-commercial-e2e"
    accounts = {
        "specialist": (
            "commercial.specialist@holding-e2e.com",
            "Commercial Specialist 2026!",
            "specialist",
        ),
        "manager": (
            "commercial.manager@holding-e2e.com",
            "Commercial Manager 2026!",
            "manager",
        ),
    }

    with TestClient(app) as provisioner:
        for key, (email, password, role) in accounts.items():
            create_user_membership(
                email,
                "Commercial " + key.replace("_", " ").title(),
                password,
                company_id,
                role,
            )
            preflight = provisioner.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            assert preflight.status_code == 200, preflight.text
            assert any(
                membership["company_id"] == company_id
                and membership["role"] == role
                for membership in preflight.json()["user"]["memberships"]
            ), f"Missing browser E2E membership for {email}"

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    base_url = f"http://127.0.0.1:{port}"
    project_root = Path(__file__).resolve().parents[1]
    server_log_path = tmp_path / "uvicorn-commercial-browser-e2e.log"
    server_log = server_log_path.open("w+", encoding="utf-8")
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=project_root,
        env=environment,
        stdout=server_log,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        for _ in range(90):
            if server.poll() is not None:
                server_log.flush()
                raise AssertionError(
                    "Uvicorn exited before becoming healthy:\n"
                    + server_log_path.read_text(encoding="utf-8", errors="replace")
                )
            try:
                with urllib.request.urlopen(base_url + "/health", timeout=1) as response:
                    if response.status == 200 and json.load(response).get("auth_required"):
                        break
            except Exception:
                time.sleep(0.5)
        else:
            server_log.flush()
            raise AssertionError(
                "Uvicorn did not become healthy:\n"
                + server_log_path.read_text(encoding="utf-8", errors="replace")
            )

        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            page.set_default_timeout(20_000)
            browser_errors: list[str] = []
            browser_error_history: list[str] = []
            browser_failed_api_responses: list[tuple[int, str, str]] = []
            stock_unit_responses: list[tuple[int, str]] = []
            inventory_responses = []

            def record_console_error(message) -> None:
                if message.type != "error":
                    return
                # Token-less startup API 401s are classified by record_api_response;
                # Playwright also mirrors them as resource-load console errors.
                if "status of 401 (Unauthorized)" in message.text:
                    return
                browser_errors.append(message.text)
                browser_error_history.append(message.text)

            def record_page_error(error) -> None:
                message = str(error)
                browser_errors.append(message)
                browser_error_history.append(message)

            page.on("console", record_console_error)
            page.on("pageerror", record_page_error)
            browser_unauthenticated_api_challenges: list[tuple[int, str, str]] = []

            def record_api_response(response) -> None:
                if "/api/" not in response.url or response.status < 400:
                    return
                response_headers = response.request.all_headers()
                has_authorization = any(
                    key.lower() == "authorization" and bool(value.strip())
                    for key, value in response_headers.items()
                )
                item = (response.status, response.request.method, response.url)
                # Unauthenticated startup reads may receive 401 while the login
                # panel is active. Only authenticated/other API failures are fatal.
                if response.status == 401 and not has_authorization:
                    browser_unauthenticated_api_challenges.append(item)
                    return
                browser_failed_api_responses.append(item)

            page.on("response", record_api_response)
            page.on(
                "response",
                lambda response: stock_unit_responses.append(
                    (response.status, response.url)
                ) if "/api/commercial/stock-units" in response.url else None,
            )
            page.on(
                "response",
                lambda response: inventory_responses.append(response)
                if "/api/commercial/inventory?" in response.url else None,
            )

            def login_as(account_key: str) -> None:
                email, password, _role = accounts[account_key]
                browser_errors.clear()
                page.goto(base_url, wait_until="domcontentloaded")
                expect(page.locator("#login-panel")).to_be_visible()
                page.locator("#login-form [name=email]").fill(email)
                page.locator("#login-form [name=password]").fill(password)
                page.locator("#login-form button").click()
                try:
                    expect(page.locator("#login-panel")).to_be_hidden(timeout=15_000)
                    expect(page.locator("#logout-button")).to_be_visible()
                except AssertionError as error:
                    toast_message = page.locator("#toast").inner_text()
                    raise AssertionError(
                        f"Browser login failed for {email}; toast={toast_message!r}; "
                        f"browser_errors={browser_errors!r}; "
                        f"server_log={server_log_path.read_text(encoding='utf-8', errors='replace')!r}"
                    ) from error
                page.locator("#company-switcher").select_option(company_id)

            def open_view(name: str) -> None:
                button = page.locator(f'.nav-item[data-view="{name}"]')
                expect(button).to_be_enabled()
                button.click()
                try:
                    expect(page.locator(f"#view-{name}")).to_be_visible(timeout=5_000)
                except AssertionError as error:
                    view_state = page.locator(".view").evaluate_all(
                        "(views) => views.map(view => ({id: view.id, hidden: view.classList.contains('hidden')}))"
                    )
                    button_state = button.evaluate(
                        "(element) => ({disabled: element.disabled, active: element.classList.contains('active'), view: element.dataset.view})"
                    )
                    raise AssertionError(
                        f"Unable to open view {name}; nav={button_state!r}; "
                        f"views={view_state!r}; browser_errors={browser_errors!r}"
                    ) from error

            def expect_commercial_result(text: str) -> None:
                expect(page.locator("#order-result")).to_contain_text(text)

            login_as("specialist")

            # Candidate 125: create a contract dossier in the UI for RFQ linkage.
            open_view("contracts")
            contract_number = "BROWSER-COM-CONTRACT-001"
            contract_form = page.locator("#contract-form")
            contract_form.locator('[name="company_id"]').fill(company_id)
            contract_form.locator('[name="contract_number"]').fill(contract_number)
            contract_form.locator('[name="title"]').fill("قرارداد مرجع تأمین آزمایشی")
            contract_form.locator('[name="contract_type"]').select_option("goods_purchase")
            contract_form.locator('[name="counterparty_name"]').fill("تأمین‌کننده آزمایشی مرورگر")
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith("/api/contracts")
            ) as contract_created_info:
                page.locator("#contract-form-submit").click()
            contract_created = contract_created_info.value
            assert contract_created.status == 201, contract_created.text()
            contract_id = int(contract_created.json()["id"])
            contract_row = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(contract_row).to_be_visible()

            # 1. Specialist registers an active supplier in the company directory.
            open_view("suppliers")
            supplier_name = "تأمین‌کننده آزمایشی مرورگر"
            page.locator("#supplier-form [name=company_id]").fill(company_id)
            page.locator("#supplier-form [name=supplier_code]").fill(
                "BROWSER-COM-SUP-001"
            )
            page.locator("#supplier-form [name=name]").fill(supplier_name)
            page.locator("#supplier-form [name=contact_name]").fill("رابط آزمایشی")
            page.locator("#supplier-form [name=email]").fill(
                "supplier.contact@holding-e2e.com"
            )
            page.locator("#supplier-form button.primary").click()
            expect(page.locator("#suppliers-list")).to_contain_text(supplier_name)

            # Candidate142: preview an exact supplier-code duplicate and a new row.
            csv_content = (
                "supplier_code,name,national_id,email,phone\n"
                "BROWSER-COM-SUP-001,Duplicate from CSV,,,\n"
                "BROWSER-COM-SUP-002,Preview only from CSV,70000000002,preview@example.com,02100000002\n"
            ).encode("utf-8-sig")
            import_form = page.locator("#supplier-csv-import-form")
            import_form.locator('[name="file"]').set_input_files(
                {
                    "name": "supplier-preview.csv",
                    "mimeType": "text/csv",
                    "buffer": csv_content,
                }
            )
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/api/imports/supplier-csv" in response.url
            ) as import_preview_info:
                import_form.locator('button[type="submit"]').click()
            import_preview = import_preview_info.value
            assert import_preview.status == 201, import_preview.text()
            preview_payload = import_preview.json()
            expect(page.locator("#supplier-import-preview")).to_contain_text(
                "کد تأمین‌کننده تکراری"
            )
            expect(page.locator("#supplier-import-preview")).to_contain_text(
                "BROWSER-COM-SUP-002"
            )
            assert preview_payload["summary"]["total_rows"] == 2
            assert preview_payload["summary"]["duplicate_rows"] == 1
            assert preview_payload["summary"]["ready_without_decision"] == 1

            page.locator(
                '#supplier-import-preview select[data-import-decision][data-row-number="2"]'
            ).select_option("skip")
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/decisions" in response.url
            ) as decision_info:
                page.locator("#supplier-import-save-decisions").click()
            decisions_saved = decision_info.value
            assert decisions_saved.status == 200, decisions_saved.text()
            expect(
                page.locator(
                    '#supplier-import-preview select[data-import-decision][data-row-number="2"]'
                )
            ).to_have_value("skip")

            with page.expect_download() as source_download_info:
                page.locator("#supplier-import-download-source").click()
            source_download = source_download_info.value
            assert source_download.suggested_filename == "supplier-import-source.csv"

            page.once("dialog", lambda dialog: dialog.accept())
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/cancel" in response.url
            ) as cancel_info:
                page.locator("#supplier-import-cancel").click()
            cancelled_import = cancel_info.value
            assert cancelled_import.status == 200, cancelled_import.text()
            expect(page.locator("#supplier-import-preview")).to_contain_text(
                "وضعیت بسته: لغوشده"
            )
            page.locator("#refresh-suppliers").click()
            expect(page.locator("#suppliers-list .supplier-card")).to_have_count(1)
            expect(page.locator("#suppliers-list")).not_to_contain_text(
                "Preview only from CSV"
            )


            # Candidate176: exercise XLSX preview and preserve the original workbook filename.
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.append(["supplier_code", "name", "national_id", "email", "phone"])
            worksheet.append(
                [
                    "BROWSER-COM-XLSX-003",
                    "پیش‌نمایش فقط از Excel",
                    "70000000003",
                    "xlsx-preview@example.com",
                    "02100000003",
                ]
            )
            workbook_buffer = io.BytesIO()
            workbook.save(workbook_buffer)
            workbook.close()
            import_form.locator('[name="file"]').set_input_files(
                {
                    "name": "supplier-preview.xlsx",
                    "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "buffer": workbook_buffer.getvalue(),
                }
            )
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/api/imports/supplier-xlsx" in response.url
            ) as xlsx_preview_info:
                import_form.locator('button[type="submit"]').click()
            xlsx_preview = xlsx_preview_info.value
            assert xlsx_preview.status == 201, xlsx_preview.text()
            expect(page.locator("#supplier-import-preview")).to_contain_text(
                "پیش‌نمایش فقط از Excel"
            )
            with page.expect_download() as xlsx_download_info:
                page.locator("#supplier-import-download-source").click()
            xlsx_download = xlsx_download_info.value
            assert xlsx_download.suggested_filename == "supplier-preview.xlsx"

            page.once("dialog", lambda dialog: dialog.accept())
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/cancel" in response.url
            ) as xlsx_cancel_info:
                page.locator("#supplier-import-cancel").click()
            xlsx_cancelled = xlsx_cancel_info.value
            assert xlsx_cancelled.status == 200, xlsx_cancelled.text()

            # 2. Specialist creates an RFQ, links the same-company contract and invites the supplier.
            open_view("rfqs")
            page.locator("#rfq-form [name=company_id]").fill(company_id)
            rfq_contract = page.locator("#rfq-form [name=contract_id]")
            page.wait_for_function(
                "(id) => Array.from(document.querySelector('#rfq-form [name=contract_id]').options)"
                ".some(option => option.value === String(id))",
                arg=contract_id,
            )
            rfq_contract.select_option(str(contract_id))
            supplier_checkbox = page.locator(
                "#rfq-supplier-options input[data-rfq-supplier]"
            )
            expect(supplier_checkbox).to_have_count(1)
            supplier_id = supplier_checkbox.first.get_attribute("value")
            assert supplier_id and supplier_id.isdigit()
            supplier_checkbox.first.check()
            rfq_number = "BROWSER-COM-RFQ-001"
            page.locator("#rfq-form [name=rfq_number]").fill(rfq_number)
            page.locator("#rfq-form [name=title]").fill(
                "استعلام تأمین کالای آزمون مرورگر"
            )
            page.locator("#rfq-form [name=description]").fill(
                "تأمین یک قلم کالای آزمایشی با بررسی کیفیت هنگام تحویل."
            )
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith("/api/commercial/rfqs")
            ) as rfq_created_info:
                page.locator("#rfq-form button.primary").click()
            rfq_created = rfq_created_info.value
            assert rfq_created.status == 201, rfq_created.text()
            rfq_payload = rfq_created.json()
            assert rfq_payload["contract_id"] == contract_id, rfq_payload
            assert rfq_payload["contract_number"] == contract_number, rfq_payload
            expect(page.locator("#rfq-result")).to_contain_text(
                "استعلام با شناسه"
            )
            rfq_row = page.locator("#rfqs-table tr").filter(has_text=rfq_number)
            expect(rfq_row).to_be_visible()
            quote_button = rfq_row.locator('[data-rfq-action="quote"]')
            expect(quote_button).to_be_visible()
            rfq_id = int(quote_button.get_attribute("data-rfq-id"))

            # 3. Use the RFQ row's intended "submit quotation" action. The
            # application loads and preselects only this RFQ's invited suppliers.
            quote_button.click()
            expect(page.locator("#view-orders")).to_be_visible()
            quotation_form = page.locator("#quotation-form")
            expect(
                quotation_form.locator('[name="rfq_id"]')
            ).to_have_value(str(rfq_id))
            page.wait_for_function(
                "(id) => Array.from(document.querySelector('#quotation-form [name=supplier_id]').options)"
                ".some(option => option.value === String(id))",
                arg=int(supplier_id),
            )
            quotation_form.locator('[name="supplier_id"]').select_option(
                str(supplier_id)
            )
            quotation_form.locator('[name="amount_minor"]').fill("12000")
            quotation_form.locator('[name="currency"]').fill("IRR")
            quotation_form.locator('[name="delivery_days"]').fill("7")
            quotation_form.locator('[name="notes"]').fill(
                "تحویل کامل با تضمین کنترل کیفیت"
            )
            quotation_form.locator("button.primary").click()
            expect_commercial_result("پیشنهاد ثبت شد")

            # 4. A manager reviews the comparison and awards the quotation.
            login_as("manager")
            open_view("rfqs")
            rfq_row = page.locator("#rfqs-table tr").filter(has_text=rfq_number)
            expect(rfq_row).to_be_visible()
            rfq_row.locator('[data-rfq-action="compare"]').click()
            expect(page.locator("#rfq-comparison-panel")).to_be_visible()
            comparison = page.locator(
                '#rfq-comparison-table [data-quotation-award]'
            )
            expect(comparison).to_be_visible()
            expect(page.locator("#rfq-comparison-table")).to_contain_text(
                supplier_name
            )
            quotation_id = int(comparison.get_attribute("data-quotation-award"))
            comparison.click()

            purchase_order_form = page.locator("#purchase-order-form")
            expect(purchase_order_form).to_be_visible()
            po_number = "BROWSER-COM-PO-001"
            purchase_order_form.locator('[name="company_id"]').fill(company_id)
            purchase_order_form.locator('[name="po_number"]').fill(po_number)
            purchase_order_form.locator('[name="quotation_id"]').fill(
                str(quotation_id)
            )
            purchase_order_form.locator('[name="award_reason"]').fill(
                "تطبیق مشخصات فنی، کیفیت تعهدشده و زمان تحویل مناسب"
            )
            purchase_order_form.locator("button.primary").click()
            expect_commercial_result("سفارش خرید ایجاد شد")
            order_id = int(
                page.locator(
                    '#purchase-order-item-form [name="order_id"]'
                ).input_value()
            )
            assert order_id > 0

            # Candidate 125: use the contract dossier to inspect the RFQ and inherited PO.
            open_view("contracts")
            page.locator("#contract-form [name=company_id]").fill(company_id)
            page.locator("#refresh-contracts").click()
            contract_row = page.locator("#contracts-table tr").filter(has_text=contract_number)
            expect(contract_row).to_be_visible()
            trace_button = contract_row.locator("[data-contract-procurement]")
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and f"/api/commercial/contracts/{contract_id}/procurement-trace?" in response.url
            ) as trace_response_info:
                trace_button.click()
            trace_response = trace_response_info.value
            assert trace_response.status == 200, trace_response.text()
            trace_payload = trace_response.json()
            assert trace_payload["contract_id"] == contract_id, trace_payload
            assert trace_payload["rfq_count"] == 1, trace_payload
            assert trace_payload["purchase_order_count"] == 1, trace_payload
            assert trace_payload["rfqs"][0]["rfq_number"] == rfq_number, trace_payload
            assert trace_payload["purchase_orders"][0]["po_number"] == po_number, trace_payload
            assert trace_payload["purchase_orders"][0]["supplier_name"] == supplier_name, trace_payload
            expect(page.locator("#contract-procurement-trace-panel")).to_be_visible()
            expect(page.locator("#contract-procurement-rfqs")).to_contain_text(rfq_number)
            expect(page.locator("#contract-procurement-orders")).to_contain_text(po_number)
            expect(page.locator("#contract-procurement-orders")).to_contain_text(supplier_name)

            # 5. Manager creates the stock unit, catalog SKU and destination warehouse.
            open_view("inventory")
            stock_unit_form = page.locator("#stock-unit-form")
            stock_unit_form.locator('[name="company_id"]').fill(company_id)
            stock_unit_form.locator('[name="code"]').fill("BROWSER-COM-PCS")
            stock_unit_form.locator('[name="name"]').fill("عدد آزمایشی")
            stock_unit_form.locator('[name="dimension"]').select_option("count")
            stock_unit_form.locator("button.primary").click()
            unit_table = page.locator("#stock-units-table")
            try:
                # The UI refreshes its catalog asynchronously after the 201 write.
                expect(unit_table).to_contain_text(
                    "BROWSER-COM-PCS", timeout=15_000
                )
            except AssertionError as error:
                form_state = stock_unit_form.evaluate(
                    "(form) => ({valid: form.checkValidity(), fields: Array.from(form.elements).map(el => ({name: el.name, value: el.value, valid: el.checkValidity(), message: el.validationMessage}))})"
                )
                raise AssertionError(
                    "Stock unit missing after async catalog refresh; toast="
                    + page.locator("#toast").inner_text()
                    + "; form_state="
                    + repr(form_state)
                    + "; unit_responses="
                    + repr(stock_unit_responses)
                    + "; browser_errors="
                    + repr(browser_errors)
                ) from error

            unit_options = page.locator(
                '#stock-item-form [name="base_unit_id"] option'
            ).evaluate_all(
                "(options) => options.map(option => ({value: option.value, text: option.textContent}))"
            )
            base_unit_option = next(
                option for option in unit_options
                if "BROWSER-COM-PCS" in option["text"]
            )
            stock_item_form = page.locator("#stock-item-form")
            stock_item_form.locator('[name="company_id"]').fill(company_id)
            stock_item_form.locator('[name="sku"]').fill("BROWSER-COM-ITEM-001")
            stock_item_form.locator('[name="name"]').fill(
                "کالای قابل تحویل آزمایشی"
            )
            stock_item_form.locator('[name="category"]').fill("آزمون مرورگر")
            stock_item_form.locator('[name="base_unit_id"]').select_option(
                base_unit_option["value"]
            )
            stock_item_form.locator("button.primary").click()
            stock_row = page.locator("#stock-items-table tr").filter(
                has_text="BROWSER-COM-ITEM-001"
            )
            expect(stock_row).to_be_visible()
            stock_item_id = int(stock_row.locator("td").nth(5).inner_text())
            assert stock_item_id > 0

            warehouse_form = page.locator("#warehouse-form")
            warehouse_form.locator('[name="company_id"]').fill(company_id)
            warehouse_form.locator('[name="warehouse_code"]').fill(
                "BROWSER-COM-MAIN"
            )
            warehouse_form.locator('[name="name"]').fill(
                "انبار اصلی آزمون مرورگر"
            )
            warehouse_form.locator('[name="location"]').fill("محدوده آزمایشی")
            warehouse_form.locator('[name="is_default"]').check()
            warehouse_form.locator("button.primary").click()
            expect(page.locator("#warehouse-result")).to_contain_text("ثبت شد")
            expect(page.locator("#warehouses-table")).to_contain_text(
                "BROWSER-COM-MAIN"
            )

            # 6. Manager adds a balanced PO line linked to the catalog SKU and
            # issues the order; the selected catalog base unit is used.
            open_view("orders")
            order_item_form = page.locator("#purchase-order-item-form")
            order_item_form.locator('[name="company_id"]').fill(company_id)
            order_item_form.locator('[name="order_id"]').fill(str(order_id))
            order_item_form.locator('[name="item_number"]').fill(
                "BROWSER-COM-ITEM-001"
            )
            order_item_form.locator('[name="stock_item_id"]').select_option(
                str(stock_item_id)
            )
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('#purchase-order-item-form [name=stock_item_unit_id] option')).some(option => String(option.value || '').trim() !== '')"
            )
            unit_select = order_item_form.locator('[name="stock_item_unit_id"]')
            unit_options = unit_select.locator("option").evaluate_all(
                "(options) => options.map(option => ({value: option.value, text: option.textContent}))"
            )
            unit_option = next(
                (option for option in unit_options if str(option["value"]).strip()),
                None,
            )
            assert unit_option, f"No selectable catalog unit was loaded: {unit_options!r}"
            unit_select.select_option(unit_option["value"])
            expect(
                order_item_form.locator('[name="description"]')
            ).to_have_value("کالای قابل تحویل آزمایشی")
            expect(order_item_form.locator('[name="unit"]')).to_have_value(
                "BROWSER-COM-PCS"
            )
            order_item_form.locator('[name="quantity"]').fill("1")
            order_item_form.locator('[name="unit_price_minor"]').fill("12000")
            order_item_form.locator("button.primary").click()
            expect_commercial_result("قلم سفارش ثبت شد")
            expect(page.locator("#order-items-table")).to_contain_text(
                "BROWSER-COM-ITEM-001"
            )

            issue_form = page.locator("#issue-order-form")
            issue_form.locator('[name="company_id"]').fill(company_id)
            issue_form.locator('[name="order_id"]').fill(str(order_id))
            issue_form.locator("button.primary").click()
            expect_commercial_result("سفارش صادر شد")
            order_row = page.locator("#orders-table tr").filter(has_text=po_number)
            expect(order_row).to_be_visible()
            expect(order_row).to_contain_text("issued")

            # 7. Specialist records a receipt. A pending-quality receipt must
            # remain unavailable as usable inventory.
            login_as("specialist")
            open_view("orders")
            receipt_form = page.locator("#receipt-form")
            receipt_form.locator('[name="company_id"]').fill(company_id)
            receipt_form.locator('[name="order_id"]').fill(str(order_id))
            receipt_form.locator('[name="receipt_number"]').fill(
                "BROWSER-COM-GRN-001"
            )
            page.wait_for_function(
                "() => Array.from(document.querySelector('#receipt-form [name=warehouse_id]').options)"
                ".some(option => option.textContent.includes('BROWSER-COM-MAIN'))"
            )
            warehouse_options = receipt_form.locator(
                '[name="warehouse_id"] option'
            ).evaluate_all(
                "(options) => options.map(option => ({value: option.value, text: option.textContent}))"
            )
            warehouse_option = next(
                option for option in warehouse_options
                if "BROWSER-COM-MAIN" in option["text"]
            )
            receipt_form.locator('[name="warehouse_id"]').select_option(
                warehouse_option["value"]
            )
            page.locator("#load-receipt-items").click()
            allocation = page.locator("#receipt-allocation-list .allocation-qty")
            expect(allocation).to_be_visible()
            allocation.fill("1")
            expect(
                receipt_form.locator('[name="amount_minor"]')
            ).to_have_value("12000")
            receipt_form.locator("button.primary").click()
            expect_commercial_result("رسید ثبت شد")
            receipt_id = int(
                page.locator('#return-form [name="receipt_id"]').input_value()
            )
            assert receipt_id > 0

            # Pending inspection cannot be consumed as inventory.
            open_view("inventory")
            pending_inventory = page.locator("#inventory-table tr").filter(
                has_text="BROWSER-COM-ITEM-001"
            )
            expect(pending_inventory).to_be_visible()
            expect(pending_inventory.locator("td").nth(5)).to_have_text("۰")
            expect(pending_inventory.locator("td").nth(6)).to_have_text("۱")
            expect(pending_inventory.locator("td").nth(12)).to_have_text("۰")

            # 8. Specialist accepts the inspected receipt item.
            open_view("orders")
            receipt_form = page.locator("#receipt-form")
            receipt_form.locator('[name="company_id"]').fill(company_id)
            receipt_form.locator('[name="order_id"]').fill(str(order_id))
            # Receipt creation already awaited loadReceipts(); wait for that
            # committed row instead of launching a second overlapping refresh.
            expect(page.locator("#receipts-table")).to_contain_text(
                "BROWSER-COM-GRN-001"
            )
            quality_button = page.locator(
                "#receipts-table [data-quality-save]"
            )
            expect(quality_button).to_be_visible()
            receipt_item_id = int(
                quality_button.get_attribute("data-quality-save")
            )
            assert int(quality_button.get_attribute("data-receipt-id")) == receipt_id
            page.locator(
                f'#receipts-table [data-quality-note="{receipt_item_id}"]'
            ).fill("تطبیق تعداد و مشخصات ظاهری انجام شد.")
            quality_select = page.locator(
                f'#receipts-table [data-quality-select="{receipt_item_id}"]'
            )
            quality_select.select_option("accepted")
            assert quality_select.input_value() == "accepted"
            row_quality_state = quality_button.evaluate(
                "(button) => { const row = button.closest('.receipt-quality-item'); "
                "const control = row?.querySelector('[data-quality-select]'); "
                "return {rowFound: Boolean(row), value: control?.value, "
                "itemId: control?.dataset.qualitySelect, outer: row?.outerHTML}; }"
            )
            assert row_quality_state["value"] == "accepted", (
                f"Quality selector in the button's own row did not retain accepted: "
                f"{row_quality_state!r}"
            )
            with page.expect_response(
                lambda response: response.request.method == "PATCH"
                and "/quality" in response.url
            ) as quality_response_info:
                quality_button.click()
            quality_response = quality_response_info.value
            assert quality_response.status == 200, (
                f"Quality disposition API returned {quality_response.status}: "
                f"{quality_response.text()}; "
                f"request_body={quality_response.request.post_data_json!r}; "
                f"clicked_button={quality_button.evaluate('(button) => ({status: button.dataset.qualityStatusAtSubmit, item: button.dataset.qualityItemAtSubmit, rowFound: button.dataset.qualityRowFound})')!r}"
            )
            quality_payload = quality_response.json()
            assert quality_payload["quality_status"] == "accepted", quality_payload
            expect(page.locator("#receipts-table")).to_contain_text(
                "تأییدشده"
            )

            # Accepted goods are now visible as usable inventory.
            open_view("inventory")
            accepted_inventory = page.locator("#inventory-table tr").filter(
                has_text="BROWSER-COM-ITEM-001"
            )
            expect(accepted_inventory).to_be_visible()
            try:
                expect(accepted_inventory.locator("td").nth(5)).to_have_text("۱")
                expect(accepted_inventory.locator("td").nth(6)).to_have_text("۰")
                expect(accepted_inventory.locator("td").nth(12)).to_have_text("۱")
            except AssertionError as error:
                latest_inventory = (
                    inventory_responses[-1].json() if inventory_responses else []
                )
                raise AssertionError(
                    f"Inventory table did not reflect accepted receipt; "
                    f"latest_inventory_api={latest_inventory!r}"
                ) from error

            # 9. Return is recorded only after the quality disposition is final.
            open_view("orders")
            return_form = page.locator("#return-form")
            return_form.locator('[name="company_id"]').fill(company_id)
            return_form.locator('[name="order_id"]').fill(str(order_id))
            return_form.locator('[name="receipt_id"]').fill(str(receipt_id))
            # Receipt creation already awaits loadReturnAllocations(); wait
            # for that committed rendering instead of launching a duplicate GET.
            expect(page.locator("#return-allocation-list")).to_contain_text(
                "BROWSER-COM-ITEM-001"
            )
            return_allocation = page.locator(
                "#return-allocation-list .allocation-qty"
            )
            expect(return_allocation).to_be_visible()
            return_allocation.fill("1")
            expect(
                return_form.locator('[name="amount_minor"]')
            ).to_have_value("12000")
            return_form.locator('[name="return_number"]').fill(
                "BROWSER-COM-RET-001"
            )
            return_form.locator('[name="reason"]').fill(
                "مرجوعی آزمایشی پس از تحویل و کنترل کیفیت"
            )
            return_form_state = return_form.evaluate(
                "(form) => ({valid: form.checkValidity(), "
                "invalid: Array.from(form.elements).filter(element => !element.checkValidity())"
                ".map(element => ({name: element.name, value: element.value, type: element.type, "
                "validation: element.validationMessage})), "
                "fields: Array.from(form.elements).map(element => ({name: element.name, "
                "value: element.value, type: element.type, disabled: element.disabled})), "
                "allocationHtml: document.querySelector('#return-allocation-list')?.innerHTML})"
            )
            assert return_form_state["valid"], (
                f"Return form failed native validation: {return_form_state!r}"
            )
            try:
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and "/returns" in response.url,
                    timeout=8_000,
                ) as return_response_info:
                    return_form.locator("button.primary").click()
                return_response = return_response_info.value
            except Exception as error:
                raise AssertionError(
                    f"Return form did not POST; "
                    f"form_state={return_form_state!r}; "
                    f"toast={page.locator('#toast').inner_text()!r}; "
                    f"browser_errors={browser_errors!r}"
                ) from error
            assert return_response.status == 201, (
                f"Return registration failed ({return_response.status}): "
                f"{return_response.text()}; "
                f"request_body={return_response.request.post_data_json!r}; "
                f"toast={page.locator('#toast').inner_text()!r}"
            )
            return_body = return_response.json()
            assert return_body.get("items"), return_body
            try:
                expect_commercial_result("مرجوعی ثبت شد")
            except AssertionError as error:
                raise AssertionError(
                    f"Return API committed but UI success state was not shown; "
                    f"return_body={return_body!r}; "
                    f"toast={page.locator('#toast').inner_text()!r}; "
                    f"browser_errors={browser_errors!r}; "
                    f"order_result={page.locator('#order-result').inner_text()!r}"
                ) from error

            # The accepted quantity is reversed from usable stock after return.
            open_view("inventory")
            returned_inventory = page.locator("#inventory-table tr").filter(
                has_text="BROWSER-COM-ITEM-001"
            )
            expect(returned_inventory).to_be_visible()
            expect(returned_inventory.locator("td").nth(9)).to_have_text("۱")
            expect(returned_inventory.locator("td").nth(12)).to_have_text("۰")

            assert not browser_failed_api_responses, (
                f"Browser API requests returned errors: {browser_failed_api_responses!r}"
            )
            assert not browser_error_history, (
                f"Browser emitted console/page errors during procurement lifecycle: "
                f"{browser_error_history!r}"
            )

            browser.close()
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        server_log.close()
