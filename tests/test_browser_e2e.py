"""Real-browser contract lifecycle regression (Playwright).

The suite is opt-in so ordinary unit/API test runs do not require a browser.
CI runs this file in a dedicated Chromium job with authentication required.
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
import zipfile
from datetime import datetime
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("HOLDING_SMART_BROWSER_E2E") != "1",
    reason="Run only in the dedicated Playwright browser-e2e job.",
)


def test_company_contract_lifecycle_through_real_browser(tmp_path, monkeypatch):
    """Drive template governance, contract approvals, evidence review and archive in Chromium."""
    database_path = tmp_path / "browser-e2e.sqlite3"
    document_root = tmp_path / "encrypted-documents"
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
            "HOLDING_RLS_SECRET": "browser-e2e-only-secret-0123456789abcdef0123456789abcdef",
        }
    )
    for name, value in environment.items():
        if name.startswith("HOLDING_"):
            monkeypatch.setenv(name, value)

    # Import after setting the isolated database and security configuration.
    from fastapi.testclient import TestClient

    import app.database as database
    from app.auth import create_user_membership
    from app.main import app

    # database.DB_PATH is resolved when app.database is first imported; pytest
    # may have imported it during collection before this test sets environment.
    # Pin the in-process provisioner to the same temporary file used by Uvicorn.
    monkeypatch.setattr(database, "DB_PATH", database_path)

    company_id = "browser-e2e-holding"
    accounts = {
        "author": ("author.browser@holding-e2e.com", "Browser Author 2026!", "specialist"),
        "template_manager": (
            "template.manager.browser@holding-e2e.com",
            "Template Manager 2026!",
            "manager",
        ),
        "finance": ("finance.browser@holding-e2e.com", "Finance Reviewer 2026!", "manager"),
        "publisher": (
            "publisher.browser@holding-e2e.com",
            "Senior Publisher 2026!",
            "senior_manager",
        ),
        "independent_reviewer": (
            "independent.reviewer.browser@holding-e2e.com",
            "Independent Reviewer 2026!",
            "senior_manager",
        ),
    }

    # Use the application's own startup lifecycle to create the isolated schema,
    # then provision test memberships directly; all business operations below
    # are performed through the rendered browser UI.
    with TestClient(app) as provisioner:
        for email, full_name, password, role in (
            (email, key.replace("_", " ").title(), password, role)
            for key, (email, password, role) in accounts.items()
        ):
            create_user_membership(email, full_name, password, company_id, role)

        # Verify the test identity and password against the same temporary DB
        # before diagnosing the independent browser HTTP session.
        probe = provisioner.post(
            "/api/auth/login",
            json={
                "email": accounts["author"][0],
                "password": accounts["author"][1],
            },
        )
        assert probe.status_code == 200, (
            "Provisioned browser identity could not authenticate through the API: "
            f"{probe.status_code} {probe.text}"
        )
        assert any(
            row["company_id"] == company_id and row["role"] == "specialist"
            for row in probe.json()["user"]["memberships"]
        ), "Browser author membership was not persisted in the isolated database"

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    base_url = f"http://127.0.0.1:{port}"
    project_root = Path(__file__).resolve().parents[1]
    server_log_path = tmp_path / "uvicorn-browser-e2e.log"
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
        # Wait for the real ASGI server and fail with its logs if startup breaks.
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
            chromium_executable = os.getenv("HOLDING_SMART_CHROMIUM_EXECUTABLE")
            launch_options = {"headless": True}
            if chromium_executable:
                launch_options["executable_path"] = chromium_executable
            browser = playwright.chromium.launch(**launch_options)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            page.set_default_timeout(20_000)

            browser_console_errors: list[str] = []
            browser_console_error_history: list[str] = []
            browser_login_responses: list[tuple[int, str]] = []
            browser_login_status_history: list[tuple[int, str]] = []
            browser_failed_api_responses: list[tuple[int, str, str]] = []

            def record_console_error(message) -> None:
                if message.type != "error":
                    return
                # Token-less startup API 401s are classified by record_api_response;
                # Playwright also mirrors them as resource-load console errors.
                if "status of 401 (Unauthorized)" in message.text:
                    return
                browser_console_errors.append(message.text)
                browser_console_error_history.append(message.text)

            def record_page_error(error) -> None:
                message = str(error)
                browser_console_errors.append(message)
                browser_console_error_history.append(message)

            page.on("console", record_console_error)
            page.on("pageerror", record_page_error)
            page.on(
                "response",
                lambda response: browser_login_responses.append(
                    (response.status, response.url)
                ) if "/api/auth/login" in response.url else None,
            )
            page.on(
                "response",
                lambda response: browser_login_status_history.append(
                    (response.status, response.url)
                ) if "/api/auth/login" in response.url else None,
            )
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
                # The login screen currently performs some initial dashboard reads
                # before a bearer token exists. Those expected 401 challenges are
                # tracked separately; a 401 after authentication must fail the test.
                if response.status == 401 and not has_authorization:
                    browser_unauthenticated_api_challenges.append(item)
                    return
                browser_failed_api_responses.append(item)

            page.on("response", record_api_response)

            def login_as(account_key: str) -> None:
                email, password, _role = accounts[account_key]
                # Reload to discard the previous in-memory bearer token. Sessions
                # are isolated to this temporary database and expire after the test.
                browser_login_responses.clear()
                browser_console_errors.clear()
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
                        f"login_responses={browser_login_responses!r}; "
                        f"browser_errors={browser_console_errors!r}; "
                        f"server_log={server_log_path.read_text(encoding='utf-8', errors='replace')!r}"
                    ) from error
                page.locator("#company-switcher").select_option(company_id)

            def open_view(name: str) -> None:
                page.locator(f'.nav-item[data-view="{name}"]').click()
                expect(page.locator(f"#view-{name}")).to_be_visible()

            def manage_template(template_id: str) -> None:
                button = page.locator(
                    f'#templates-list [data-template-manage="{template_id}"]'
                )
                expect(button).to_be_visible()
                button.click()
                expect(page.locator("#template-governance-panel")).to_be_visible()

            def set_contract_context(contract_id: int) -> None:
                page.locator("#contract-form [name=company_id]").fill(company_id)
                page.locator("#contract-workflow-form [name=contract_id]").fill(
                    str(contract_id)
                )

            def run_approval(stage: str, target_contract_id: int | None = None) -> None:
                form = page.locator("#contract-workflow-form")
                selected_contract_id = contract_id if target_contract_id is None else target_contract_id
                form.locator('[name="contract_id"]').fill(str(selected_contract_id))
                form.locator('[name="action"]').select_option("approve")
                form.locator('[name="stage"]').select_option(stage)
                form.locator("button").click()
                expect(page.locator("#contract-workflow-result")).to_contain_text(
                    "همه مراحل تأیید شدند" if stage == "executive" else "مرحله نسخه"
                )

            def fetch_archive_readiness(target_contract_id: int) -> dict:
                form = page.locator("#contract-signature-form")
                form.locator('[name="company_id"]').fill(company_id)
                form.locator('[name="contract_id"]').fill(str(target_contract_id))
                with page.expect_response(
                    lambda response: response.request.method == "GET"
                    and response.url.endswith(
                        f"/api/contracts/{target_contract_id}/archive-readiness?company_id={company_id}"
                    )
                ) as readiness_info:
                    page.locator("#check-contract-archive-readiness").click()
                readiness_response = readiness_info.value
                assert readiness_response.status == 200, readiness_response.text()
                return readiness_response.json()

            def check_readiness(target_contract_id: int):
                fetch_archive_readiness(target_contract_id)
                return page.locator("#contract-archive-readiness-summary")

            # 1. Author creates a company template and submits version 1 for review.
            login_as("author")
            open_view("templates")
            page.locator("#template-form [name=company_id]").fill(company_id)
            page.locator("#template-form [name=code]").fill("BROWSER-E2E-SERVICE")
            page.locator("#template-form [name=name]").fill("الگوی خدمات آزمون مرورگر")
            page.locator("#template-form [name=category]").fill("خدمات")
            page.locator("#template-form [name=scope]").select_option("company")
            page.locator("#template-form [name=body]").fill(
                "متن پایه قرارداد خدمات برای آزمون کامل مرورگر؛ "
                "شماره {{contract_number}}، طرف {{counterparty_name}}، "
                "تاریخ شروع {{start_date}} و یادداشت‌ها {{notes}}. "
                "دامنه خدمات، مبلغ، مدت و تعهدات طرفین."
            )
            page.locator("#template-form button").click()
            manage_button = page.locator("#templates-list [data-template-manage]")
            expect(manage_button).to_be_visible()
            template_id = manage_button.first.get_attribute("data-template-manage")
            assert template_id and template_id.isdigit()

            manage_template(template_id)
            page.locator(
                '#template-governance-actions [data-template-action="submit"]'
            ).click()
            expect(
                page.locator(
                    '#template-governance-actions [data-template-action="approve"]'
                )
            ).to_be_visible()

            # 2. A different manager approves the submitted template version.
            login_as("template_manager")
            open_view("templates")
            page.locator("#template-form [name=company_id]").fill(company_id)
            manage_template(template_id)
            page.locator(
                '#template-governance-actions [data-template-action="approve"]'
            ).click()
            expect(
                page.locator(
                    '#template-governance-actions [data-template-action="publish"]'
                )
            ).to_be_visible()

            # 3. An independent senior manager publishes the company template.
            login_as("publisher")
            open_view("templates")
            page.locator("#template-form [name=company_id]").fill(company_id)
            manage_template(template_id)
            page.locator(
                '#template-governance-actions [data-template-action="publish"]'
            ).click()
            page.wait_for_function(
                "(id) => Array.from(document.querySelector('#template-choice').options)"
                ".some(option => option.value === String(id))",
                arg=int(template_id),
            )

            # 4. The author creates a contract from the actually published template.
            login_as("author")
            open_view("templates")
            page.locator("#template-form [name=company_id]").fill(company_id)
            page.locator("#template-contract-form [name=company_id]").fill(company_id)
            page.locator("#template-contract-form [name=template_id]").select_option(
                value=template_id
            )
            contract_number = "BROWSER-E2E-CONTRACT-0001"
            page.locator("#template-contract-form [name=contract_number]").fill(
                contract_number
            )
            page.locator("#template-contract-form [name=title]").fill(
                "قرارداد خدمات — آزمون انتهابه‌انتهای مرورگر"
            )
            page.locator("#template-contract-form [name=contract_type]").select_option(
                "service"
            )
            page.locator(
                "#template-contract-form [name=counterparty_name]"
            ).fill("طرف قرارداد آزمایشی")
            page.locator("#template-contract-form [name=created_by]").fill(
                accounts["author"][0]
            )
            page.locator("#template-contract-form button").click()
            expect(page.locator("#template-result")).to_contain_text(
                "پرونده قرارداد از الگو ایجاد شد"
            )
            open_view("contracts")
            contract_row = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(contract_row).to_be_visible()
            contract_id = int(contract_row.locator("td").first.inner_text())

            # Correct the draft metadata before the contract enters approval.
            edit_button = contract_row.locator("[data-contract-metadata-edit]")
            expect(edit_button).to_be_visible()
            edit_button.click()
            expect(page.locator("#contract-form-heading")).to_contain_text(
                "اصلاح اطلاعات فراداده‌ای پیش‌نویس"
            )
            revised_number = contract_number + "-REV"
            page.locator("#contract-form [name=contract_number]").fill(revised_number)
            page.locator("#contract-form [name=title]").fill("عنوان اصلاح‌شده در نسخه دوم")
            with page.expect_response(
                lambda response: response.request.method == "PATCH"
                and response.url.endswith("/api/contracts/" + str(contract_id) + "/metadata")
            ) as response_info:
                page.locator("#contract-form-submit").click()
            response = response_info.value
            assert response.status == 200
            payload = response.json()
            assert payload["current_version"] == 2
            assert payload["contract_number"] == revised_number
            contract_number = revised_number
            contract_row = page.locator("#contracts-table tr").filter(has_text=contract_number)
            expect(contract_row).to_be_visible()
            expect(contract_row.locator("td").nth(8)).to_contain_text("2")

            # Candidate 126: open the shared assignment module directly from this contract obligation.
            contract_row.locator("[data-contract-obligations]").click()
            expect(page.locator("#contract-obligation-selected-panel")).to_be_visible()
            obligation_form = page.locator("#contract-obligation-form")
            obligation_form.locator('[name="title"]').fill("تحویل مرحله اول خدمات")
            obligation_form.locator('[name="obligation_type"]').select_option("delivery")
            obligation_form.locator('[name="responsible_person"]').fill("واحد پیگیری قرارداد")
            obligation_form.locator('[name="due_date"]').fill("2027-01-15")
            obligation_form.locator('[name="reminder_date"]').fill("2027-01-10")
            obligation_form.locator('[name="description"]').fill("تحویل و صورت‌جلسه مرحله نخست")
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith(f"/api/contracts/{contract_id}/obligations?company_id={company_id}")
            ) as obligation_created_info:
                obligation_form.locator("button.primary").click()
            obligation_created = obligation_created_info.value
            assert obligation_created.status == 201, obligation_created.text()
            obligation = obligation_created.json()
            assert obligation["contract_id"] == contract_id, obligation
            assert obligation["title"] == "تحویل مرحله اول خدمات", obligation
            assert obligation_created.request.headers.get("idempotency-key"), "Obligation creation must send its persistent retry key."
            obligation_row = page.locator("#contract-obligation-selected-table tr").filter(
                has_text="تحویل مرحله اول خدمات"
            )
            expect(obligation_row).to_be_visible()
            expect(obligation_row).to_contain_text("تخصیص نیافته")

            assignment_panel = page.locator("#contract-obligation-assignment-panel")
            assignment_form = page.locator("#obligation-assignment-form")
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/api/contract-obligations/assignees?" in response.url
            ) as members_info:
                with page.expect_response(
                    lambda response: response.request.method == "GET"
                    and "/api/contract-obligations?" in response.url
                ) as obligations_info:
                    obligation_row.locator("[data-obligation-assign]").click()
            members_response = members_info.value
            obligations_response = obligations_info.value
            assert members_response.status == 200, members_response.text()
            assert obligations_response.status == 200, obligations_response.text()
            expect(assignment_panel).to_be_visible()
            expect(assignment_form.locator('[name="obligation_id"]')).to_have_value(str(obligation["id"]))
            manager_member = next(
                member for member in members_response.json()
                if "Template Manager" in member["full_name"]
            )
            assignment_form.locator('[name="assigned_user_id"]').select_option(str(manager_member["user_id"]))
            with page.expect_response(
                lambda response: response.request.method == "PUT"
                and response.url.endswith(
                    f"/api/contracts/{contract_id}/obligations/{obligation['id']}/assignee?company_id={company_id}"
                )
            ) as assignment_info:
                assignment_form.locator('button[type="submit"]').click()
            assignment_response = assignment_info.value
            assert assignment_response.status == 200, assignment_response.text()
            assigned_obligation = assignment_response.json()
            assert assigned_obligation["assigned_user_id"] == manager_member["user_id"], assigned_obligation
            assert assignment_response.request.headers.get("idempotency-key")
            expect(obligation_row).to_contain_text("تخصیص دارد")

            # The assigned manager sees the work in the personal obligations inbox.
            login_as("template_manager")
            open_view("contracts")
            page.locator("#contract-form [name=company_id]").fill(company_id)
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/api/contract-obligations/mine?" in response.url
            ) as mine_info:
                page.locator("#refresh-obligation-assignment").click()
            mine_response = mine_info.value
            assert mine_response.status == 200, mine_response.text()
            expect(page.locator("#my-contract-obligations-table")).to_contain_text(
                "تحویل مرحله اول خدمات"
            )

            # The specialist returns to the contract and explicitly clears its assignment.
            login_as("author")
            open_view("contracts")
            page.locator("#contract-form [name=company_id]").fill(company_id)
            contract_row = page.locator("#contracts-table tr").filter(has_text=contract_number)
            expect(contract_row).to_be_visible()
            contract_row.locator("[data-contract-obligations]").click()
            expect(page.locator("#contract-obligation-selected-panel")).to_be_visible()
            obligation_row = page.locator("#contract-obligation-selected-table tr").filter(
                has_text="تحویل مرحله اول خدمات"
            )
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/api/contract-obligations/assignees?" in response.url
            ) as refresh_members_info:
                with page.expect_response(
                    lambda response: response.request.method == "GET"
                    and "/api/contract-obligations?" in response.url
                ) as refresh_obligations_info:
                    obligation_row.locator("[data-obligation-assign]").click()
            assert refresh_members_info.value.status == 200
            assert refresh_obligations_info.value.status == 200
            assignment_form.locator('[name="obligation_id"]').select_option(str(obligation["id"]))
            assignment_form.locator('[name="assigned_user_id"]').select_option("")
            with page.expect_response(
                lambda response: response.request.method == "PUT"
                and response.url.endswith(
                    f"/api/contracts/{contract_id}/obligations/{obligation['id']}/assignee?company_id={company_id}"
                )
            ) as unassignment_info:
                assignment_form.locator('button[type="submit"]').click()
            unassignment_response = unassignment_info.value
            assert unassignment_response.status == 200, unassignment_response.text()
            assert unassignment_response.json()["assigned_user_id"] is None
            assert unassignment_response.request.headers.get("idempotency-key")
            expect(obligation_row).to_contain_text("تخصیص نیافته")

            # Candidate 129: waiver is a manager-controlled disposition, not a
            # specialist action. The reason is mandatory and visible in the register.
            specialist_register_row = page.locator("#contract-obligations-table tr").filter(
                has_text="تحویل مرحله اول خدمات"
            )
            expect(specialist_register_row).to_be_visible()
            expect(
                specialist_register_row.locator('[data-obligation-transition="waived"]')
            ).to_have_count(0)

            login_as("template_manager")
            open_view("contracts")
            page.locator("#contract-form [name=company_id]").fill(company_id)
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/api/contract-obligations?" in response.url
                and "status=open" in response.url
            ) as manager_register_info:
                page.locator("#contract-obligation-status").select_option("open")
            assert manager_register_info.value.status == 200, manager_register_info.value.text()
            manager_register_row = page.locator("#contract-obligations-table tr").filter(
                has_text="تحویل مرحله اول خدمات"
            )
            expect(manager_register_row).to_be_visible()
            waiver_button = manager_register_row.locator(
                '[data-obligation-transition="waived"]'
            )
            expect(waiver_button).to_be_visible()
            waiver_reason = (
                "به استناد تصمیم ثبت‌شده مالک فرایند، دامنه تعهد از قرارداد خارج شد."
            )
            page.once("dialog", lambda dialog: dialog.accept(waiver_reason))
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith(
                    f"/api/contracts/{contract_id}/obligations/{obligation['id']}/transition"
                    f"?company_id={company_id}&target=waived"
                )
            ) as waiver_info:
                waiver_button.click()
            waiver_response = waiver_info.value
            assert waiver_response.status == 200, waiver_response.text()
            waived_obligation = waiver_response.json()
            assert waived_obligation["status"] == "waived", waived_obligation
            assert waived_obligation["due_state"] == "resolved", waived_obligation
            assert waived_obligation["resolution_note"] == waiver_reason, waived_obligation
            assert waiver_response.request.headers.get("idempotency-key")

            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/api/contract-obligations?" in response.url
                and "status=waived" in response.url
            ) as waived_register_info:
                page.locator("#contract-obligation-status").select_option("waived")
            assert waived_register_info.value.status == 200
            waived_register_row = page.locator("#contract-obligations-table tr").filter(
                has_text="تحویل مرحله اول خدمات"
            )
            expect(waived_register_row).to_be_visible()
            expect(waived_register_row).to_contain_text("صرف‌نظرشده")
            expect(waived_register_row).to_contain_text("مختومه")
            expect(
                waived_register_row.locator("[data-obligation-transition]")
            ).to_have_count(0)

            # Candidate 123: exercise template preflight and its version pin in Chromium.
            document_form = page.locator("#contract-document-form")
            document_form.locator('[name="company_id"]').fill(company_id)
            document_form.locator('[name="contract_id"]').fill(str(contract_id))
            preflight_dialogs: list[str] = []

            def acknowledge_empty_template_fields(dialog) -> None:
                preflight_dialogs.append(dialog.message)
                dialog.accept()

            page.once("dialog", acknowledge_empty_template_fields)
            with page.expect_response(
                lambda candidate: candidate.request.method == "POST"
                and "/documents/generate-docx" in candidate.url
            ) as generated_docx_info:
                page.locator("#generate-contract-docx").click()
            generated_docx = generated_docx_info.value
            assert generated_docx.status == 201, generated_docx.text()
            assert "expected_current_version=2" in generated_docx.url
            assert len(preflight_dialogs) == 1
            assert "تاریخ شروع" in preflight_dialogs[0]
            assert "یادداشت‌ها" in preflight_dialogs[0]
            assert "سیاست مصوب اجباری/اختیاری" in preflight_dialogs[0]
            expect(page.locator("#contract-document-result")).to_contain_text("سند Word")

            # Candidate 124: PDF generation has the same advisory preflight and version pin.
            pdf_dialogs: list[str] = []
            pdf_requests: list[str] = []

            def record_pdf_request(request) -> None:
                if "/documents/generate-pdf" in request.url:
                    pdf_requests.append(request.url)

            def cancel_pdf_after_warning(dialog) -> None:
                pdf_dialogs.append(dialog.message)
                dialog.dismiss()

            page.on("request", record_pdf_request)
            page.once("dialog", cancel_pdf_after_warning)
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and "/documents/template-preflight?" in response.url
            ) as pdf_preflight_info:
                page.locator("#generate-contract-pdf").click()
            pdf_preflight = pdf_preflight_info.value
            assert pdf_preflight.status == 200, pdf_preflight.text()
            pdf_preflight_report = pdf_preflight.json()
            assert "start_date" in pdf_preflight_report["empty_fields"], pdf_preflight_report
            assert "notes" in pdf_preflight_report["empty_fields"], pdf_preflight_report
            expect(page.locator("#contract-document-result")).to_contain_text(
                "هشدار پیش‌بررسی"
            )
            assert len(pdf_dialogs) == 1
            assert "تاریخ شروع" in pdf_dialogs[0]
            assert "یادداشت‌ها" in pdf_dialogs[0]
            assert "سیاست مصوب اجباری/اختیاری" in pdf_dialogs[0]
            assert not pdf_requests  # Dismissing the warning must not write a PDF.

            def acknowledge_pdf_warning(dialog) -> None:
                pdf_dialogs.append(dialog.message)
                dialog.accept()

            page.once("dialog", acknowledge_pdf_warning)
            with page.expect_response(
                lambda candidate: candidate.request.method == "POST"
                and "/documents/generate-pdf" in candidate.url
            ) as generated_pdf_info:
                with page.expect_response(
                    lambda response: response.request.method == "GET"
                    and "/documents/template-preflight?" in response.url
                ) as accepted_pdf_preflight_info:
                    page.locator("#generate-contract-pdf").click()
            accepted_pdf_preflight = accepted_pdf_preflight_info.value
            assert accepted_pdf_preflight.status == 200, accepted_pdf_preflight.text()
            assert {
                "start_date",
                "notes",
            }.issubset(set(accepted_pdf_preflight.json()["empty_fields"]))
            generated_pdf = generated_pdf_info.value
            assert generated_pdf.status == 201, generated_pdf.text()
            assert "expected_current_version=2" in generated_pdf.url
            assert len(pdf_dialogs) == 2
            assert "سیاست مصوب اجباری/اختیاری" in pdf_dialogs[1]
            expect(page.locator("#contract-document-result")).to_contain_text("سند PDF")
            page.remove_listener("request", record_pdf_request)

            # 5. The author submits the contract. Archive readiness must fail closed.
            set_contract_context(contract_id)
            workflow_form = page.locator("#contract-workflow-form")
            workflow_form.locator('[name="action"]').select_option("submit")
            workflow_form.locator("button").click()
            expect(page.locator("#contract-workflow-result")).to_contain_text(
                "برای بررسی ارسال شد"
            )

            # 6. Legal, finance and executive approvals are performed by three
            # distinct authenticated people in the required stage order.
            login_as("template_manager")
            open_view("contracts")
            set_contract_context(contract_id)
            early_summary = check_readiness(contract_id)
            expect(early_summary).to_contain_text("هنوز آماده بایگانی نیست")
            early_archive = page.locator("#archive-contract-from-readiness")
            expect(early_archive).to_be_hidden()
            expect(early_archive).to_be_disabled()
            run_approval("legal")

            login_as("finance")
            open_view("contracts")
            set_contract_context(contract_id)
            run_approval("finance")

            login_as("publisher")
            open_view("contracts")
            set_contract_context(contract_id)
            run_approval("executive")
            expect(page.locator("#contract-workflow-result")).to_contain_text(
                "همه مراحل تأیید شدند"
            )
            approved_summary = check_readiness(contract_id)
            expect(approved_summary).to_contain_text("هنوز آماده بایگانی نیست")
            expect(page.locator("#archive-contract-from-readiness")).to_be_hidden()
            expect(page.locator("#archive-contract-from-readiness")).to_be_disabled()

            # Candidate 127: create an amendment from the exact approved parent version
            # through the rendered workbench; prove the parent snapshot stays untouched.
            login_as("author")
            open_view("contracts")
            parent_row = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(parent_row).to_contain_text("تأییدشده")
            expect(parent_row.locator("td").nth(8)).to_have_text("2")
            amendment_action = parent_row.locator("[data-contract-amendments]")
            expect(amendment_action).to_be_visible()
            amendment_action.click()

            amendment_panel = page.locator("#contract-amendment-panel")
            expect(amendment_panel).to_be_visible()
            amendment_form = page.locator("#contract-amendment-form")
            amendment_form.locator('[name="template_id"]').select_option(template_id)
            page.wait_for_function(
                "() => document.querySelector('#contract-amendment-form [name=before_text]').value.includes('متن پایه قرارداد خدمات برای آزمون کامل مرورگر')"
            )
            before_text = amendment_form.locator('[name="before_text"]').input_value()
            assert "متن پایه قرارداد خدمات برای آزمون کامل مرورگر" in before_text
            amendment_after_text = (
                "متن اصلاح‌شده الحاقیه آزمون مرورگر: دامنه خدمات با برنامه پیوست "
                "و زمان‌بندی مورد توافق طرفین اجرا می‌شود."
            )
            amendment_form.locator('[name="contract_number"]').fill(
                "BROWSER-E2E-CONTRACT-0001-AMD-01"
            )
            amendment_form.locator('[name="title"]').fill(
                "الحاقیه اول قرارداد خدمات — آزمون مرورگر"
            )
            amendment_form.locator('[name="amendment_type"]').select_option("modifying")
            amendment_form.locator('[name="reason"]').fill(
                "تغییر مصوب در دامنه خدمات برای آزمون مسیر واقعی کاربر"
            )
            amendment_form.locator('[name="change_summary"]').fill(
                "افزودن برنامه پیوست و شفاف‌سازی زمان‌بندی اجرا"
            )
            amendment_form.locator('[name="after_text"]').fill(amendment_after_text)
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith(
                    f"/api/contracts/{contract_id}/amendments?company_id={company_id}"
                )
            ) as amendment_info:
                amendment_form.locator("button:not([type])").click()
            amendment_response = amendment_info.value
            assert amendment_response.status == 201, amendment_response.text()
            assert amendment_response.request.headers.get("idempotency-key")
            amendment = amendment_response.json()
            amendment_contract_id = int(amendment["amendment_contract_id"])
            assert amendment["parent_contract_id"] == contract_id
            assert amendment["parent_version_number"] == 2
            assert amendment["amendment_number"] == 1
            assert amendment["amendment_contract_number"] == "BROWSER-E2E-CONTRACT-0001-AMD-01"
            assert amendment["amendment_status"] == "draft"
            assert amendment["amendment_archive_status"] == "active"
            assert len(amendment["parent_version_sha256"]) == 64
            assert amendment["before_text"] == before_text
            assert amendment["after_text"] == amendment_after_text

            expect(page.locator("#contract-amendment-result")).to_contain_text(
                "پرونده الحاقیه شماره 1"
            )
            expect(page.locator("#contract-amendment-child-lineage")).to_be_visible()
            expect(page.locator("#contract-amendment-child-lineage-text")).to_contain_text(
                contract_number
            )
            expect(page.locator("#contract-amendment-child-lineage-text")).to_contain_text(
                "نسخه 2"
            )
            expect(page.locator("#contract-workflow-form [name=contract_id]")).to_have_value(
                str(amendment_contract_id)
            )
            amendment_row = page.locator("#contract-amendments-table tr").filter(
                has_text="BROWSER-E2E-CONTRACT-0001-AMD-01"
            )
            expect(amendment_row).to_be_visible()
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and response.url.endswith(
                    f"/api/contracts/{amendment_contract_id}/amendment?company_id={company_id}"
                )
            ) as amendment_detail_info:
                page.locator(
                    f'#contract-amendments-table [data-amendment-view="{amendment_contract_id}"]'
                ).click()
            assert amendment_detail_info.value.status == 200
            amendment_diff = page.locator("#contract-amendment-diff")
            expect(amendment_diff).to_be_visible()
            expect(amendment_diff).to_contain_text(
                "متن پایه قرارداد خدمات برای آزمون کامل مرورگر"
            )
            expect(amendment_diff).to_contain_text(amendment_after_text)

            # The parent remains approved on v2; the amendment is a separate v1 draft.
            parent_row = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(parent_row).to_contain_text("تأییدشده")
            expect(parent_row.locator("td").nth(8)).to_have_text("2")
            amendment_child_row = page.locator("#contracts-table tr").filter(
                has_text="BROWSER-E2E-CONTRACT-0001-AMD-01"
            )
            expect(amendment_child_row).to_contain_text("پیش‌نویس")
            expect(amendment_child_row.locator("td").nth(8)).to_have_text("1")

            # Candidate 128: exercise the independent amendment child through its
            # complete approval, signed-evidence, independent-review and archive gates.
            # The child is a separate contract record; its lifecycle must not mutate
            # or archive the approved parent contract. Readiness is manager-only, so
            # inspect the initial draft as a manager rather than the specialist author.
            login_as("template_manager")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            child_draft_readiness = fetch_archive_readiness(amendment_contract_id)
            assert child_draft_readiness["ready"] is False
            child_draft_blocker_codes = {
                item["code"] for item in child_draft_readiness["blockers"]
            }
            assert "contract_not_approved" in child_draft_blocker_codes
            assert "signature_evidence_missing" in child_draft_blocker_codes
            child_archive_button = page.locator("#archive-contract-from-readiness")
            expect(child_archive_button).to_be_hidden()
            expect(child_archive_button).to_be_disabled()

            # The amendment author submits the child; the parent remains untouched.
            login_as("author")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            child_workflow_form = page.locator("#contract-workflow-form")
            child_workflow_form.locator('[name="action"]').select_option("submit")
            child_workflow_form.locator("button").click()
            expect(page.locator("#contract-workflow-result")).to_contain_text(
                "برای بررسی ارسال شد"
            )

            # The same ordered, distinct legal/finance/executive authorities approve
            # the amendment child version; approval of the parent is not inherited.
            login_as("template_manager")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            run_approval("legal", amendment_contract_id)

            login_as("finance")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            run_approval("finance", amendment_contract_id)

            login_as("publisher")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            run_approval("executive", amendment_contract_id)
            child_approved_readiness = fetch_archive_readiness(amendment_contract_id)
            assert child_approved_readiness["ready"] is False
            assert "signature_evidence_missing" in {
                item["code"] for item in child_approved_readiness["blockers"]
            }
            expect(page.locator("#archive-contract-from-readiness")).to_be_hidden()
            expect(page.locator("#archive-contract-from-readiness")).to_be_disabled()

            # A manager attaches the signed copy to the child record and records
            # the signature evidence against the exact approved child version.
            login_as("finance")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            child_document_form = page.locator("#contract-document-form")
            child_document_form.locator('[name="company_id"]').fill(company_id)
            child_document_form.locator('[name="contract_id"]').fill(str(amendment_contract_id))
            png_bytes = base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC6sAAAAASUVORK5CYII="
            )
            child_document_form.locator('[name="file"]').set_input_files(
                {
                    "name": "signed-amendment-e2e.png",
                    "mimeType": "image/png",
                    "buffer": png_bytes,
                }
            )
            child_document_form.locator("button.primary").click()
            child_signature_document = page.locator(
                '#contract-documents-table [data-signature-filename="signed-amendment-e2e.png"]'
            )
            expect(child_signature_document).to_be_visible()

            # Candidate141: the Persian document form preflights and submits a multi-file batch.
            child_batch_files = [
                {
                    "name": "batch-attachment-one.pdf",
                    "mimeType": "application/pdf",
                    "buffer": b"%PDF-1.7\\nCandidate141 browser batch one\\n",
                },
                {
                    "name": "batch-attachment-two.pdf",
                    "mimeType": "application/pdf",
                    "buffer": b"%PDF-1.7\\nCandidate141 browser batch one\\n",
                },
            ]
            child_document_form.locator('[name="file"]').set_input_files(child_batch_files)
            batch_duplicate_dialogs: list[str] = []

            def accept_batch_duplicate(dialog) -> None:
                batch_duplicate_dialogs.append(dialog.message)
                dialog.accept()

            page.once("dialog", accept_batch_duplicate)
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/documents/batch" in response.url
                and "preflight_only=true" in response.url
            ) as batch_preflight_info:
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and "/documents/batch" in response.url
                    and "preflight_only=true" not in response.url
                ) as batch_upload_info:
                    child_document_form.locator("button.primary").click()
            batch_preflight = batch_preflight_info.value
            assert batch_preflight.status == 200, batch_preflight.text()
            assert batch_preflight.json()["stored"] == 0
            assert batch_preflight.json()["results"][1]["batch_duplicate_of"] == 0
            batch_upload = batch_upload_info.value
            assert batch_upload.status == 201, batch_upload.text()
            assert batch_upload.json()["created"] == 2
            assert batch_preflight.request.headers.get("idempotency-key")
            assert batch_preflight.request.headers.get("idempotency-key") == batch_upload.request.headers.get("idempotency-key")
            assert len(batch_duplicate_dialogs) == 1
            assert "تکرار دقیق در همین بسته" in batch_duplicate_dialogs[0]
            expect(page.locator("#contract-document-result")).to_contain_text("۲ فایل جدید ثبت شد")
            expect(page.locator("#contract-documents-table")).to_contain_text("batch-attachment-one.pdf")
            expect(page.locator("#contract-documents-table")).to_contain_text("batch-attachment-two.pdf")

            rejected_batch_requests: list[str] = []

            def record_rejected_batch_request(request) -> None:
                if request.method == "POST" and "/documents/batch" in request.url:
                    rejected_batch_requests.append(request.url)

            page.on("request", record_rejected_batch_request)
            too_many_browser_files = [
                {
                    "name": f"too-many-{index}.pdf",
                    "mimeType": "application/pdf",
                    "buffer": b"%PDF-1.7",
                }
                for index in range(21)
            ]
            child_document_form.locator('[name="file"]').set_input_files(
                too_many_browser_files
            )
            child_document_form.locator("button.primary").click()
            expect(page.locator("#contract-document-result")).to_contain_text(
                "حداکثر ۲۰ فایل"
            )
            assert not rejected_batch_requests, (
                "The UI must reject more than 20 files before issuing a batch API request"
            )
            page.remove_listener("request", record_rejected_batch_request)

            # Candidate142: ZIP archive preview must be read-only, require explicit confirmation,
            # and preserve the same idempotency key between preview and committed import.
            zip_pdf_bytes = b"%PDF-1.7\\nCandidate141 browser batch one\\n"
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("attachments/zip-first.pdf", zip_pdf_bytes)
                archive.writestr("attachments/zip-second.pdf", zip_pdf_bytes)
            zip_payload = {
                "name": "candidate142-contract-documents.zip",
                "mimeType": "application/zip",
                "buffer": zip_buffer.getvalue(),
            }
            child_document_form.locator('[name="file"]').set_input_files(zip_payload)

            archive_confirm_requests: list[str] = []

            def record_archive_confirm_request(request) -> None:
                if (
                    request.method == "POST"
                    and "/documents/archive-import" in request.url
                    and "confirm=true" in request.url
                ):
                    archive_confirm_requests.append(request.url)

            page.on("request", record_archive_confirm_request)
            page.once("dialog", lambda dialog: dialog.dismiss())
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/documents/archive-import" in response.url
                and "confirm=true" not in response.url
            ) as cancelled_archive_preview:
                child_document_form.locator("button.primary").click()
            cancelled_preview_response = cancelled_archive_preview.value
            assert cancelled_preview_response.status == 200, cancelled_preview_response.text()
            assert cancelled_preview_response.json()["preflight_only"] is True
            assert cancelled_preview_response.json()["stored"] == 0
            expect(page.locator("#contract-document-result")).to_contain_text(
                "واردسازی ZIP لغو شد"
            )
            assert not archive_confirm_requests
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "batch-attachment-one.pdf"
            )

            child_document_form.locator('[name="file"]').set_input_files(zip_payload)
            archive_duplicate_dialogs: list[str] = []

            def accept_archive_duplicate(dialog) -> None:
                archive_duplicate_dialogs.append(dialog.message)
                dialog.accept()

            page.once("dialog", accept_archive_duplicate)
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/documents/archive-import" in response.url
                and "confirm=true" not in response.url
            ) as archive_preview_info:
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and "/documents/archive-import" in response.url
                    and "confirm=true" in response.url
                ) as archive_import_info:
                    child_document_form.locator("button.primary").click()
            archive_preview_response = archive_preview_info.value
            assert archive_preview_response.status == 200, archive_preview_response.text()
            assert archive_preview_response.json()["stored"] == 0
            assert archive_preview_response.json()["ready_files"] == 2
            assert archive_preview_response.json()["results"][0]["duplicate_check"]["match_count"] == 2
            assert archive_preview_response.request.headers.get("idempotency-key")
            archive_import_response = archive_import_info.value
            assert archive_import_response.status == 201, archive_import_response.text()
            assert archive_import_response.json()["created"] == 2
            assert archive_import_response.json()["failed"] == 0
            assert archive_preview_response.request.headers.get("idempotency-key") == archive_import_response.request.headers.get("idempotency-key")
            assert len(archive_duplicate_dialogs) == 1
            assert "تکرار دقیق داخل ZIP" in archive_duplicate_dialogs[0]
            expect(page.locator("#contract-document-result")).to_contain_text(
                "واردسازی ZIP: ۲ فایل جدید"
            )
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "zip-first.pdf"
            )
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "zip-second.pdf"
            )
            page.remove_listener("request", record_archive_confirm_request)

            # Candidate142: ZIP preview is read-only; cancellation must not submit confirm=true.
            zip_pdf_bytes = b"%PDF-1.7\\nCandidate141 browser batch one\\n"
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("attachments/zip-first.pdf", zip_pdf_bytes)
                archive.writestr("attachments/zip-second.pdf", zip_pdf_bytes)
            zip_payload = {
                "name": "candidate142-contract-documents.zip",
                "mimeType": "application/zip",
                "buffer": zip_buffer.getvalue(),
            }
            archive_confirm_requests: list[str] = []

            def record_archive_confirm_request(request) -> None:
                if (
                    request.method == "POST"
                    and "/documents/archive-import" in request.url
                    and "confirm=true" in request.url
                ):
                    archive_confirm_requests.append(request.url)

            page.on("request", record_archive_confirm_request)
            child_document_form.locator('[name="file"]').set_input_files(zip_payload)
            page.once("dialog", lambda dialog: dialog.dismiss())
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/documents/archive-import" in response.url
                and "confirm=true" not in response.url
            ) as cancelled_archive_preview:
                child_document_form.locator("button.primary").click()
            cancelled_preview_response = cancelled_archive_preview.value
            assert cancelled_preview_response.status == 200, cancelled_preview_response.text()
            assert cancelled_preview_response.json()["preflight_only"] is True
            assert cancelled_preview_response.json()["stored"] == 0
            expect(page.locator("#contract-document-result")).to_contain_text(
                "واردسازی ZIP لغو شد"
            )
            assert not archive_confirm_requests
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "batch-attachment-one.pdf"
            )
            expect(page.locator("#contract-documents-table")).not_to_contain_text(
                "zip-first.pdf"
            )

            # Confirm the same byte-identical archive. Existing identical documents
            # are reported but never merged or deleted.
            child_document_form.locator('[name="file"]').set_input_files(zip_payload)
            archive_duplicate_dialogs: list[str] = []

            def accept_archive_duplicate(dialog) -> None:
                archive_duplicate_dialogs.append(dialog.message)
                dialog.accept()

            page.once("dialog", accept_archive_duplicate)
            with page.expect_response(
                lambda response: response.request.method == "POST"
                and "/documents/archive-import" in response.url
                and "confirm=true" not in response.url
            ) as archive_preview_info:
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and "/documents/archive-import" in response.url
                    and "confirm=true" in response.url
                ) as archive_import_info:
                    child_document_form.locator("button.primary").click()
            archive_preview_response = archive_preview_info.value
            assert archive_preview_response.status == 200, archive_preview_response.text()
            assert archive_preview_response.json()["stored"] == 0
            assert archive_preview_response.json()["ready_files"] == 2
            assert archive_preview_response.json()["results"][0]["duplicate_check"]["match_count"] == 2
            archive_import_response = archive_import_info.value
            assert archive_import_response.status == 201, archive_import_response.text()
            assert archive_import_response.json()["created"] == 2
            assert archive_import_response.json()["failed"] == 0
            assert archive_preview_response.request.headers.get("idempotency-key")
            assert archive_preview_response.request.headers.get("idempotency-key") == archive_import_response.request.headers.get("idempotency-key")
            assert len(archive_duplicate_dialogs) == 1
            assert "مورد مشابه در شرکت" in archive_duplicate_dialogs[0]
            expect(page.locator("#contract-document-result")).to_contain_text(
                "واردسازی ZIP: ۲ فایل جدید"
            )
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "zip-first.pdf"
            )
            expect(page.locator("#contract-documents-table")).to_contain_text(
                "zip-second.pdf"
            )
            page.remove_listener("request", record_archive_confirm_request)

            child_signature_document = page.locator(
                '#contract-documents-table [data-signature-filename="signed-amendment-e2e.png"]'
            )
            child_signature_document.click()

            child_signature_form = page.locator("#contract-signature-form")
            child_signature_form.locator('[name="signer_name"]').fill("امضاکننده الحاقیه آزمایشی")
            child_signature_form.locator('[name="signer_capacity"]').fill("نماینده مجاز")
            child_signature_form.locator('[name="authority_reference"]').fill(
                "مصوبه آزمایشی الحاقیه"
            )
            child_signature_form.locator('[name="signing_method"]').select_option("manual")
            child_signature_form.locator('[name="signed_at"]').fill(
                datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M")
            )
            child_signature_form.locator("button.primary").click()
            expect(page.locator("#contract-signatures-table")).to_contain_text(
                "امضاکننده الحاقیه آزمایشی"
            )
            expect(page.locator("#contract-signatures-table")).to_contain_text(
                "در انتظار بررسی مستقل"
            )
            child_pending_readiness = fetch_archive_readiness(amendment_contract_id)
            assert child_pending_readiness["ready"] is False
            assert child_pending_readiness["pending_count"] == 1
            assert "signature_review_pending" in {
                item["code"] for item in child_pending_readiness["blockers"]
            }
            expect(page.locator("#archive-contract-from-readiness")).to_be_hidden()
            expect(page.locator("#archive-contract-from-readiness")).to_be_disabled()

            # A different senior manager reviews the amendment's evidence. Only
            # after this independent acceptance may the child be archived.
            login_as("independent_reviewer")
            open_view("contracts")
            set_contract_context(amendment_contract_id)
            child_reviewer_signature_form = page.locator("#contract-signature-form")
            child_reviewer_signature_form.locator('[name="company_id"]').fill(company_id)
            child_reviewer_signature_form.locator('[name="contract_id"]').fill(
                str(amendment_contract_id)
            )
            page.locator("#refresh-contract-signatures").click()
            child_review_button = page.locator(
                '#contract-signatures-table [data-signature-review="accepted"]'
            )
            expect(child_review_button).to_be_visible()
            page.once(
                "dialog",
                lambda dialog: dialog.accept(
                    "مدرک امضای الحاقیه با نسخه جاری و مشخصات ثبت‌شده تطبیق داده شد."
                ),
            )
            child_review_button.click()
            expect(page.locator("#contract-signatures-table")).to_contain_text(
                "بررسی پذیرفته شد"
            )
            child_final_readiness = fetch_archive_readiness(amendment_contract_id)
            assert child_final_readiness["ready"] is True
            assert child_final_readiness["accepted_count"] == 1
            child_archive_button = page.locator("#archive-contract-from-readiness")
            expect(child_archive_button).to_be_visible()
            expect(child_archive_button).to_be_enabled()
            page.once("dialog", lambda dialog: dialog.accept())
            child_archive_button.click()
            expect(page.locator("#contract-workflow-result")).to_contain_text(
                "بایگانی شد"
            )
            expect(child_archive_button).to_be_hidden()
            expect(child_archive_button).to_be_disabled()
            archived_child_row = page.locator("#contracts-table tr").filter(
                has_text="BROWSER-E2E-CONTRACT-0001-AMD-01"
            )
            expect(archived_child_row).to_contain_text("بایگانی‌شده")

            # Archiving the amendment child must not archive or rewrite its parent.
            parent_after_child_archive = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(parent_after_child_archive).to_contain_text("تأییدشده")
            expect(parent_after_child_archive).not_to_contain_text("بایگانی‌شده")
            expect(parent_after_child_archive.locator("td").nth(8)).to_have_text("2")
            parent_after_child_readiness = fetch_archive_readiness(contract_id)
            assert parent_after_child_readiness["lifecycle_status"] == "approved"
            assert parent_after_child_readiness["archive_status"] == "active"
            assert parent_after_child_readiness["current_version"] == 2
            assert parent_after_child_readiness["ready"] is False

            # 7. A manager uploads the signed-copy evidence for the still-active parent.
            login_as("finance")
            open_view("contracts")
            set_contract_context(contract_id)
            document_form = page.locator("#contract-document-form")
            document_form.locator('[name="company_id"]').fill(company_id)
            document_form.locator('[name="contract_id"]').fill(str(contract_id))
            png_bytes = base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC6sAAAAASUVORK5CYII="
            )
            document_form.locator('[name="file"]').set_input_files(
                {
                    "name": "signed-contract-e2e.png",
                    "mimeType": "image/png",
                    "buffer": png_bytes,
                }
            )
            document_form.locator("button.primary").click()
            signature_document = page.locator(
                '#contract-documents-table [data-signature-filename="signed-contract-e2e.png"]'
            )
            expect(signature_document).to_be_visible()
            signature_document.click()

            signature_form = page.locator("#contract-signature-form")
            signature_form.locator('[name="signer_name"]').fill("امضاکننده آزمایشی")
            signature_form.locator('[name="signer_capacity"]').fill("نماینده مجاز")
            signature_form.locator('[name="authority_reference"]').fill(
                "مصوبه آزمایشی هیئت‌مدیره"
            )
            signature_form.locator('[name="signing_method"]').select_option("manual")
            signature_form.locator('[name="signed_at"]').fill(
                datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M")
            )
            signature_form.locator("button.primary").click()
            signature_rows = page.locator("#contract-signatures-table")
            expect(signature_rows).to_contain_text("امضاکننده آزمایشی")
            expect(signature_rows).to_contain_text("در انتظار بررسی مستقل")

            pending_summary = check_readiness(contract_id)
            expect(pending_summary).to_contain_text("هنوز آماده بایگانی نیست")
            expect(page.locator("#archive-contract-from-readiness")).to_be_hidden()
            expect(page.locator("#archive-contract-from-readiness")).to_be_disabled()

            # 8. A separate senior manager accepts the evidence, then archives.
            login_as("independent_reviewer")
            open_view("contracts")
            set_contract_context(contract_id)
            signature_form = page.locator("#contract-signature-form")
            signature_form.locator('[name="company_id"]').fill(company_id)
            signature_form.locator('[name="contract_id"]').fill(str(contract_id))
            page.locator("#refresh-contract-signatures").click()
            review_button = page.locator(
                '#contract-signatures-table [data-signature-review="accepted"]'
            )
            expect(review_button).to_be_visible()
            page.once("dialog", lambda dialog: dialog.accept("مدرک با نسخه جاری و مشخصات ثبت‌شده تطبیق داده شد."))
            review_button.click()
            expect(page.locator("#contract-signatures-table")).to_contain_text(
                "بررسی پذیرفته شد"
            )

            final_summary = check_readiness(contract_id)
            expect(final_summary).to_contain_text("آماده بایگانی است")
            archive_button = page.locator("#archive-contract-from-readiness")
            expect(archive_button).to_be_visible()
            expect(archive_button).to_be_enabled()
            page.once("dialog", lambda dialog: dialog.accept())
            archive_button.click()
            expect(page.locator("#contract-workflow-result")).to_contain_text(
                "بایگانی شد"
            )
            expect(archive_button).to_be_hidden()
            expect(archive_button).to_be_disabled()
            archived_row = page.locator("#contracts-table tr").filter(
                has_text=contract_number
            )
            expect(archived_row).to_contain_text("بایگانی‌شده")

            assert browser_login_status_history, "No authenticated browser login was observed"
            assert all(status == 200 for status, _url in browser_login_status_history), (
                f"Browser login endpoint returned unexpected statuses: "
                f"{browser_login_status_history!r}"
            )
            assert not browser_failed_api_responses, (
                f"Browser API requests returned errors: {browser_failed_api_responses!r}"
            )
            assert not browser_console_error_history, (
                f"Browser emitted console/page errors during the contract lifecycle: "
                f"{browser_console_error_history!r}"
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
