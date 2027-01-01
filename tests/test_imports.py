from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import sqlite3
import zipfile
import warnings

from openpyxl import Workbook
import pytest
from fastapi.testclient import TestClient

import app.database as database_module
from app.auth import create_user_membership
from app.database import connect
from app.main import app


def _prepare_client(monkeypatch, tmp_path, company_id="import-company"):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("HOLDING_SMART_ENV", raising=False)
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv(
        "HOLDING_SMART_DOCUMENT_KEY",
        base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii"),
    )
    monkeypatch.setattr(database_module, "DB_PATH", tmp_path / "imports.sqlite3")
    password = "Import-Test-Password-2026!"
    email = "supplier-import@example.com"
    client = TestClient(app)
    client.__enter__()
    create_user_membership(email, "Supplier Import Specialist", password, company_id, "specialist")
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client, {"Authorization": "Bearer " + login.json()["access_token"]}, company_id


def _close_client(client):
    client.__exit__(None, None, None)


def _csv_bytes(rows, headers=None):
    columns = headers or [
        "supplier_code", "name", "national_id", "contact_name", "email", "phone"
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def _preview(client, headers, company_id, content):
    return client.post(
        f"/api/imports/supplier-csv?company_id={company_id}",
        headers=headers,
        files={"file": ("suppliers.csv", content, "text/csv")},
    )



def _xlsx_bytes(rows, *, headers=None, number_formats=None, extra_sheets=0):
    columns = headers or [
        "supplier_code", "name", "national_id", "contact_name", "email", "phone"
    ]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Suppliers"
    sheet.append(columns)
    for row in rows:
        values = [row.get(column, "") for column in columns]
        sheet.append(values)
        if number_formats:
            row_number = sheet.max_row
            for column, number_format in number_formats.items():
                index = columns.index(column) + 1
                sheet.cell(row_number, index).number_format = number_format
    for index in range(extra_sheets):
        workbook.create_sheet(f"Extra-{index + 1}")
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()


def _preview_xlsx(client, headers, company_id, content):
    return client.post(
        f"/api/imports/supplier-xlsx?company_id={company_id}",
        headers=headers,
        files={
            "file": (
                "suppliers.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )


def _commit(client, headers, company_id, preview):
    return client.post(
        f"/api/imports/batches/{preview['batch_id']}/commit?company_id={company_id}",
        headers=headers,
        json={
            "expected_source_sha256": preview["source_sha256"],
            "expected_row_count": preview["row_count"],
        },
    )


def test_supplier_csv_preview_is_read_only_encrypts_rows_and_requires_explicit_duplicate_decisions(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path)
    try:
        existing = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "EXIST-001",
                "name": "تأمین‌کننده موجود",
                "national_id": "14000000001",
            },
        )
        assert existing.status_code == 201, existing.text

        content = _csv_bytes(
            [
                {
                    "supplier_code": "EXIST-001",
                    "name": "کد تکراری",
                    "national_id": "14000000001",
                },
                {
                    "supplier_code": "POSSIBLE-002",
                    "name": "شناسه ملی مشابه",
                    "national_id": "14000000001",
                },
                {
                    "supplier_code": "NEW-003",
                    "name": "تأمین‌کننده جدید",
                    "national_id": "14000000003",
                },
            ]
        )
        before = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert before.status_code == 200
        assert len(before.json()) == 1

        preview_response = _preview(client, headers, company, content)
        assert preview_response.status_code == 201, preview_response.text
        preview = preview_response.json()
        assert preview["source_sha256"] == hashlib.sha256(content).hexdigest()
        assert preview["status"] == "previewed"
        assert preview["summary"] == {
            "total_rows": 3,
            "valid_rows": 3,
            "invalid_rows": 0,
            "duplicate_rows": 2,
            "ready_without_decision": 1,
        }
        assert preview["rows"][0]["duplicate_kind"] == "supplier_code"
        assert preview["rows"][1]["duplicate_kind"] == "national_id"
        assert preview["rows"][2]["duplicate_kind"] is None

        after_preview = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert len(after_preview.json()) == 1, "Preview must not create supplier rows"

        source_download = client.get(
            f"/api/imports/batches/{preview['batch_id']}/source.csv?company_id={company}",
            headers=headers,
        )
        assert source_download.status_code == 200, source_download.text
        assert source_download.content == content

        with connect() as db:
            stored = db.execute(
                """
                SELECT payload_ciphertext FROM import_batch_rows
                WHERE batch_id=? AND row_number=2
                """,
                (preview["batch_id"],),
            ).fetchone()
            encrypted_source = db.execute(
                "SELECT source_ciphertext FROM import_batches WHERE batch_id=?",
                (preview["batch_id"],),
            ).fetchone()["source_ciphertext"]
            assert "کد تکراری".encode("utf-8") not in bytes(stored["payload_ciphertext"])
            assert content not in bytes(encrypted_source)
            assert db.execute(
                "SELECT COUNT(*) AS count FROM import_batch_decisions WHERE batch_id=?",
                (preview["batch_id"],),
            ).fetchone()["count"] == 0
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                db.execute(
                    "UPDATE import_batch_rows SET row_sha256=? WHERE batch_id=? AND row_number=2",
                    ("0" * 64, preview["batch_id"]),
                )

        missing_decisions = _commit(client, headers, company, preview)
        assert missing_decisions.status_code == 409, missing_decisions.text

        invalid_exact_decision = client.post(
            f"/api/imports/batches/{preview['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={"decisions": [{"row_number": 2, "decision": "create"}]},
        )
        assert invalid_exact_decision.status_code == 422, invalid_exact_decision.text

        decisions = client.post(
            f"/api/imports/batches/{preview['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={
                "decisions": [
                    {"row_number": 2, "decision": "skip"},
                    {"row_number": 3, "decision": "create"},
                ]
            },
        )
        assert decisions.status_code == 200, decisions.text
        assert decisions.json()["rows"][0]["latest_decision"]["revision"] == 1

        committed = _commit(client, headers, company, preview)
        assert committed.status_code == 201, committed.text
        result = committed.json()
        assert result["status"] == "committed"
        assert result["terminal_event"]["details"] == {
            "created": 2,
            "failed": 0,
            "invalid": 0,
            "row_count": 3,
            "skipped": 1,
        }
        assert [row["outcome"] for row in result["results"]] == [
            "skipped", "created", "created"
        ]

        replay = _commit(client, headers, company, preview)
        assert replay.status_code == 200
        assert replay.headers.get("idempotency-replayed") == "true"
        assert len(
            client.get(
                f"/api/commercial/suppliers?company_id={company}", headers=headers
            ).json()
        ) == 3

        with connect() as db:
            decisions_count = db.execute(
                "SELECT COUNT(*) AS count FROM import_batch_decisions WHERE batch_id=?",
                (preview["batch_id"],),
            ).fetchone()["count"]
            results_count = db.execute(
                "SELECT COUNT(*) AS count FROM import_batch_results WHERE batch_id=?",
                (preview["batch_id"],),
            ).fetchone()["count"]
            assert decisions_count == 2
            assert results_count == 3
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.execute(
                    "DELETE FROM import_batch_events WHERE batch_id=?",
                    (preview["batch_id"],),
                )
            with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
                db.execute(
                    """
                    INSERT INTO import_batch_events(
                        batch_id,company_id,event_type,actor_id,details_json
                    ) VALUES(?,?,'cancelled','test-actor','{}')
                    """,
                    (preview["batch_id"], company),
                )
    finally:
        _close_client(client)


def test_supplier_csv_row_validation_duplicate_within_batch_and_append_only_decisions(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-validation")
    try:
        content = _csv_bytes(
            [
                {"supplier_code": "DUP-1", "name": "اول", "national_id": "20000000001"},
                {"supplier_code": "DUP-1", "name": "کد تکراری داخل بسته", "national_id": "20000000002"},
                {"supplier_code": "NAT-2", "name": "شناسه مشابه داخل بسته", "national_id": "20000000001"},
                {"supplier_code": "BAD-4", "name": "=IMPORT()", "national_id": "20000000004"},
                {"supplier_code": "", "name": "بدون کد", "national_id": "20000000005"},
            ]
        )
        response = _preview(client, headers, company, content)
        assert response.status_code == 201, response.text
        batch = response.json()
        assert batch["summary"]["total_rows"] == 5
        assert batch["summary"]["invalid_rows"] == 2
        assert batch["summary"]["duplicate_rows"] == 2
        assert batch["rows"][1]["duplicate_kind"] == "supplier_code"
        assert batch["rows"][1]["duplicate_source_row"] == 2
        assert batch["rows"][2]["duplicate_kind"] == "national_id"
        assert batch["rows"][2]["duplicate_source_row"] == 2
        assert batch["rows"][3]["validation_errors"]
        assert batch["rows"][4]["validation_errors"]

        skip_national_then_create = client.post(
            f"/api/imports/batches/{batch['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={
                "decisions": [
                    {"row_number": 3, "decision": "create"},
                    {"row_number": 4, "decision": "create"},
                ]
            },
        )
        assert skip_national_then_create.status_code == 422
        decisions = client.post(
            f"/api/imports/batches/{batch['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={
                "decisions": [
                    {"row_number": 3, "decision": "skip"},
                    {"row_number": 4, "decision": "skip"},
                ]
            },
        )
        assert decisions.status_code == 200, decisions.text
        revise = client.post(
            f"/api/imports/batches/{batch['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={"decisions": [{"row_number": 3, "decision": "create"}]},
        )
        assert revise.status_code == 422, "Exact duplicate supplier code can never be force-created"

        commit = _commit(client, headers, company, batch)
        assert commit.status_code == 201, commit.text
        assert commit.json()["terminal_event"]["details"] == {
            "created": 1,
            "failed": 0,
            "invalid": 2,
            "row_count": 5,
            "skipped": 2,
        }
        assert [r["outcome"] for r in commit.json()["results"]] == [
            "created", "skipped", "skipped", "invalid", "invalid"
        ]
    finally:
        _close_client(client)


def test_supplier_csv_race_on_unique_code_is_a_row_failure_not_a_partial_rollback(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-race")
    try:
        content = _csv_bytes(
            [{"supplier_code": "RACE-1", "name": "رکورد جدید", "national_id": "30000000001"}]
        )
        preview_response = _preview(client, headers, company, content)
        assert preview_response.status_code == 201, preview_response.text
        batch = preview_response.json()

        raced = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "RACE-1",
                "name": "ثبت هم‌زمان",
                "national_id": "30000000099",
            },
        )
        assert raced.status_code == 201, raced.text

        commit = _commit(client, headers, company, batch)
        assert commit.status_code == 207, commit.text
        assert commit.json()["terminal_event"]["details"]["failed"] == 1
        assert commit.json()["results"][0]["error_code"] == "supplier_code_conflict"
        suppliers = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert len(suppliers.json()) == 1
    finally:
        _close_client(client)


def test_supplier_csv_import_enforces_tenant_scope_cancel_and_source_type_limits(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-tenant-a")
    try:
        content = _csv_bytes(
            [{"supplier_code": "TENANT-A-1", "name": "محرمانه", "national_id": "40000000001"}]
        )
        preview_response = _preview(client, headers, company, content)
        assert preview_response.status_code == 201, preview_response.text
        batch = preview_response.json()

        foreign = client.get(
            f"/api/imports/batches/{batch['batch_id']}?company_id=import-tenant-b",
            headers=headers,
        )
        assert foreign.status_code == 403

        xlsx = client.post(
            f"/api/imports/supplier-csv?company_id={company}",
            headers=headers,
            files={"file": ("suppliers.xlsx", b"PK\\x03\\x04", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert xlsx.status_code == 415

        cancelled = client.post(
            f"/api/imports/batches/{batch['batch_id']}/cancel?company_id={company}",
            headers=headers,
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        after_cancel = _commit(client, headers, company, batch)
        assert after_cancel.status_code == 409
        replay_cancel = client.post(
            f"/api/imports/batches/{batch['batch_id']}/cancel?company_id={company}",
            headers=headers,
        )
        assert replay_cancel.status_code == 200
        assert replay_cancel.headers.get("idempotency-replayed") == "true"
    finally:
        _close_client(client)


def test_supplier_csv_import_requires_authentication_and_rejects_bad_headers(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-auth")
    try:
        content = b"wrong,columns\\n1,2\\n"
        no_auth = client.post(
            f"/api/imports/supplier-csv?company_id={company}",
            files={"file": ("bad.csv", content, "text/csv")},
        )
        assert no_auth.status_code == 401
        bad_headers = _preview(client, headers, company, content)
        assert bad_headers.status_code == 422
    finally:
        _close_client(client)


def test_supplier_csv_blocks_formula_like_phone_values_but_accepts_international_plus_prefix(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-phone-formula")
    try:
        content = _csv_bytes(
            [
                {
                    "supplier_code": "PHONE-PLUS-OK",
                    "name": "International phone",
                    "phone": "+989121234567",
                },
                {
                    "supplier_code": "PHONE-FORMULA-BLOCK",
                    "name": "Formula phone",
                    "phone": '=HYPERLINK("https://example.invalid")',
                },
            ]
        )
        preview = _preview(client, headers, company, content)
        assert preview.status_code == 201, preview.text()
        payload = preview.json()
        assert payload["summary"]["total_rows"] == 2
        assert payload["summary"]["invalid_rows"] == 1
        rows = payload["rows"]
        assert rows[0]["validation_errors"] == []
        assert any("phone" in error for error in rows[1]["validation_errors"])
        suppliers = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert suppliers.status_code == 200, suppliers.text
        assert suppliers.json() == []
    finally:
        _close_client(client)


def _raise_import_audit_outage(*args, **kwargs):
    raise OSError("simulated supplier import audit store outage")


def test_supplier_csv_preview_rolls_back_when_audit_fails(monkeypatch, tmp_path):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-preview-audit-outage")
    try:
        monkeypatch.setattr("app.audit.write_audit", _raise_import_audit_outage)
        response = _preview(
            client, headers, company,
            _csv_bytes([{
                "supplier_code": "PREVIEW-AUDIT-001",
                "name": "تأمین‌کننده آزمون",
                "national_id": "14000000991",
                "contact_name": "مسئول آزمون",
                "email": "preview-audit@example.com",
                "phone": "+989121234567",
            }]),
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated supplier import audit store outage" not in response.text
        with connect() as db:
            batches = db.execute(
                "SELECT COUNT(*) AS n FROM import_batches WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            rows = db.execute(
                "SELECT COUNT(*) AS n FROM import_batch_rows WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            audits = db.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
        assert batches == 0
        assert rows == 0
        assert audits == 0
    finally:
        _close_client(client)


def test_supplier_csv_commit_rolls_back_all_rows_when_batch_audit_fails(monkeypatch, tmp_path):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-commit-audit-outage")
    try:
        preview = _preview(
            client, headers, company,
            _csv_bytes([
                {
                    "supplier_code": "COMMIT-AUDIT-001",
                    "name": "تأمین‌کننده اول",
                    "national_id": "14000000881",
                    "contact_name": "مسئول اول",
                    "email": "commit-one@example.com",
                    "phone": "+989121111111",
                },
                {
                    "supplier_code": "COMMIT-AUDIT-002",
                    "name": "تأمین‌کننده دوم",
                    "national_id": "14000000882",
                    "contact_name": "مسئول دوم",
                    "email": "commit-two@example.com",
                    "phone": "+989122222222",
                },
            ]),
        )
        assert preview.status_code == 201, preview.text

        from app.audit import write_audit as real_write_audit

        def fail_batch_audit(db, **kwargs):
            if kwargs.get("action") == "import.batch.committed":
                raise OSError("simulated supplier import commit audit outage")
            return real_write_audit(db, **kwargs)

        monkeypatch.setattr("app.audit.write_audit", fail_batch_audit)
        response = _commit(client, headers, company, preview.json())
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated supplier import commit audit outage" not in response.text

        with connect() as db:
            suppliers = db.execute(
                "SELECT COUNT(*) AS n FROM suppliers WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            results = db.execute(
                "SELECT COUNT(*) AS n FROM import_batch_results WHERE batch_id=?",
                (preview.json()["batch_id"],),
            ).fetchone()["n"]
            committed_events = db.execute(
                """SELECT COUNT(*) AS n FROM import_batch_events
                   WHERE batch_id=? AND event_type='committed'""",
                (preview.json()["batch_id"],),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND action IN (
                     'supplier.created','import.batch.committed'
                   )""",
                (company,),
            ).fetchone()["n"]
        assert suppliers == 0
        assert results == 0
        assert committed_events == 0
        assert audits == 0
    finally:
        _close_client(client)


def test_supplier_xlsx_endpoint_rejects_csv_input_without_creating_batch(monkeypatch, tmp_path):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-xlsx-reject-csv")
    try:
        response = client.post(
            f"/api/imports/supplier-xlsx?company_id={company}",
            headers=headers,
            files={"file": ("suppliers.csv", _csv_bytes([{"supplier_code": "X1", "name": "CSV"}]), "text/csv")},
        )
        assert response.status_code == 415, response.text
        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS count FROM import_batches WHERE company_id=?",
                (company,),
            ).fetchone()["count"] == 0
    finally:
        _close_client(client)


def test_supplier_xlsx_preview_commit_replay_and_original_source_roundtrip(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-xlsx-roundtrip")
    try:
        content = _xlsx_bytes(
            [
                {
                    "supplier_code": 123,
                    "name": "تأمین‌کننده اکسل",
                    "national_id": "00123456789",
                    "contact_name": "رابط خرید",
                    "email": "excel-supplier@example.com",
                    "phone": "+989121234567",
                }
            ],
            number_formats={"supplier_code": "00000"},
        )
        before = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert before.status_code == 200 and before.json() == []

        response = _preview_xlsx(client, headers, company, content)
        assert response.status_code == 201, response.text
        preview = response.json()
        assert preview["source_sha256"] == hashlib.sha256(content).hexdigest()
        assert preview["source_filename"] == "suppliers.xlsx"
        assert preview["summary"]["valid_rows"] == 1
        assert preview["summary"]["invalid_rows"] == 0
        assert preview["rows"][0]["values"]["supplier_code"] == "00123"
        assert preview["rows"][0]["values"]["national_id"] == "00123456789"

        after_preview = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert after_preview.status_code == 200 and after_preview.json() == []

        source = client.get(
            f"/api/imports/batches/{preview['batch_id']}/source?company_id={company}",
            headers=headers,
        )
        assert source.status_code == 200, source.text
        assert source.content == content
        assert source.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        committed = _commit(client, headers, company, preview)
        assert committed.status_code == 201, committed.text
        assert committed.json()["status"] == "committed"
        replay = _commit(client, headers, company, preview)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        suppliers = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert suppliers.status_code == 200
        assert len(suppliers.json()) == 1
        assert suppliers.json()[0]["supplier_code"] == "00123"
    finally:
        _close_client(client)


def test_supplier_xlsx_rejects_formula_cells_and_multiple_sheets_without_creating_batches(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-xlsx-rejections")
    try:
        formula = _xlsx_bytes(
            [{"supplier_code": "XLSX-FORMULA", "name": "=1+1"}]
        )
        formula_response = _preview_xlsx(client, headers, company, formula)
        assert formula_response.status_code == 422, formula_response.text
        assert "فرمول" in formula_response.json()["detail"]

        multiple_sheets = _xlsx_bytes(
            [{"supplier_code": "XLSX-SHEETS", "name": "چند کاربرگ"}],
            extra_sheets=1,
        )
        sheets_response = _preview_xlsx(client, headers, company, multiple_sheets)
        assert sheets_response.status_code == 422, sheets_response.text
        assert "یک کاربرگ" in sheets_response.json()["detail"]

        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS count FROM import_batches WHERE company_id=?",
                (company,),
            ).fetchone()["count"] == 0
    finally:
        _close_client(client)


def test_supplier_xlsx_rejects_unformatted_numeric_identifiers_to_prevent_lost_leading_zeroes(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-xlsx-leading-zero")
    try:
        content = _xlsx_bytes(
            [
                {
                    "supplier_code": 12345,
                    "name": "شناسه عددی بدون قالب متن",
                    "national_id": "00123456789",
                }
            ]
        )
        response = _preview_xlsx(client, headers, company, content)
        assert response.status_code == 201, response.text
        preview = response.json()
        assert preview["summary"]["invalid_rows"] == 1
        assert any("Text" in item for item in preview["rows"][0]["validation_errors"])
        committed = _commit(client, headers, company, preview)
        assert committed.status_code == 200, committed.text
        assert committed.json()["results"][0]["outcome"] == "invalid"
        suppliers = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert suppliers.status_code == 200 and suppliers.json() == []
    finally:
        _close_client(client)


def test_supplier_xlsx_rejects_zip_path_traversal_and_duplicate_archive_members(
    monkeypatch, tmp_path
):
    client, headers, company = _prepare_client(monkeypatch, tmp_path, "import-xlsx-zip-guards")
    try:
        valid = _xlsx_bytes([{"supplier_code": "XLSX-ZIP", "name": "آزمون ZIP"}])
        with zipfile.ZipFile(io.BytesIO(valid), "r") as source:
            members = [(item.filename, source.read(item.filename)) for item in source.infolist()]

        traversal_buffer = io.BytesIO()
        with zipfile.ZipFile(traversal_buffer, "w", compression=zipfile.ZIP_DEFLATED) as target:
            for name, payload in members:
                target.writestr(name, payload)
            target.writestr("../outside.xml", b"not allowed")
        traversal = _preview_xlsx(client, headers, company, traversal_buffer.getvalue())
        assert traversal.status_code == 422, traversal.text

        duplicate_buffer = io.BytesIO()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", UserWarning)
            with zipfile.ZipFile(duplicate_buffer, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for name, payload in members:
                    target.writestr(name, payload)
                target.writestr(
                    "xl/workbook.xml",
                    next(payload for name, payload in members if name == "xl/workbook.xml"),
                )
            assert any("Duplicate name" in str(item.message) for item in caught)
        duplicate = _preview_xlsx(client, headers, company, duplicate_buffer.getvalue())
        assert duplicate.status_code == 422, duplicate.text

        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS count FROM import_batches WHERE company_id=?",
                (company,),
            ).fetchone()["count"] == 0
    finally:
        _close_client(client)
