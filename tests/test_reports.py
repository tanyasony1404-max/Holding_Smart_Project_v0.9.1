import csv
from io import StringIO

import pytest

from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.main import app
from app.reports import _csv_cell


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def parse_csv_response(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["cache-control"] == "no-store"
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(StringIO(text)))


def test_contract_export_is_company_scoped_and_neutralizes_spreadsheet_formulas():
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": "report-company-a",
            "contract_number": "=1+1",
            "title": "قرارداد نمونه",
            "counterparty_name": "+SUM(1,1)",
            "amount_minor": 123456,
            "currency": "IRR",
        })
        assert created.status_code == 201, created.text
        other = client.post("/api/contracts", json={
            "company_id": "report-company-b",
            "contract_number": "SECRET-OTHER",
            "title": "نباید در خروجی شرکت دیگر باشد",
        })
        assert other.status_code == 201, other.text

        rows = parse_csv_response(client.get(
            "/api/reports/contracts.csv?company_id=report-company-a"
        ))
        assert rows[0][0:3] == ["شناسه", "شماره قرارداد", "عنوان"]
        assert len(rows) == 2
        assert rows[1][1] == "'=1+1"
        assert rows[1][4] == "'+SUM(1,1)"
        assert "SECRET-OTHER" not in str(rows)
        with connect() as db:
            event = db.execute(
                "SELECT action,entity_type,entity_id,details_json FROM audit_events "
                "WHERE action='report.exported' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        assert event["action"] == "report.exported"
        assert event["entity_type"] == "report"
        assert event["entity_id"] == "contracts"
        assert '"row_count":1' in event["details_json"]


def test_purchase_order_export_uses_company_join_and_existing_receipt_totals():
    with TestClient(app) as client:
        with connect() as db:
            supplier = db.execute(
                """INSERT INTO suppliers(company_id,supplier_code,name)
                   VALUES(?,?,?)""",
                ("report-purchasing", "SUP-1", "تأمین‌کننده گزارش"),
            )
            supplier_id = supplier.lastrowid
            warehouse = db.execute(
                "INSERT INTO warehouses(company_id,warehouse_code,name) VALUES(?,?,?)",
                ("report-purchasing", "WH-1", "انبار گزارش"),
            )
            warehouse_id = warehouse.lastrowid
            order = db.execute(
                """INSERT INTO purchase_orders(company_id,po_number,supplier_id,amount_minor,currency,status)
                   VALUES(?,?,?,?,?,?)""",
                ("report-purchasing", "PO-1", supplier_id, 9000, "IRR", "issued"),
            )
            order_id = order.lastrowid
            db.execute(
                """INSERT INTO purchase_order_receipts(order_id,receipt_number,amount_minor,warehouse_id)
                   VALUES(?,?,?,?)""",
                (order_id, "RC-1", 4000, warehouse_id),
            )
        rows = parse_csv_response(client.get(
            "/api/reports/purchase-orders.csv?company_id=report-purchasing"
        ))
        assert len(rows) == 2
        assert rows[1][0:7] == ["PO-1", "SUP-1", "تأمین‌کننده گزارش", "issued", "9000", "IRR", "4000"]


def test_obligation_export_applies_due_filters_and_company_scope():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "obligation-report-a",
            "contract_number": "OBL-1",
            "title": "قرارداد تعهدات",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]
        from datetime import date, timedelta
        due = date.today() - timedelta(days=1)
        obligation = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=obligation-report-a",
            json={"title": "پرداخت معوق", "obligation_type": "payment", "due_date": due.isoformat()},
        )
        assert obligation.status_code == 201
        result = client.get(
            "/api/reports/contract-obligations.csv?company_id=obligation-report-a&overdue_only=true"
        )
        rows = parse_csv_response(result)
        assert len(rows) == 2
        assert rows[1][1] == "OBL-1"
        assert rows[1][3] == "پرداخت معوق"
        assert rows[1][10] == "overdue"
        assert rows[1][11] == "-1"  # Numeric lateness stays numeric in spreadsheet imports.

        future_due = date.today() + timedelta(days=7)
        reminder = date.today() - timedelta(days=1)
        reminder_obligation = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=obligation-report-a",
            json={
                "title": "یادآوری موعدشده",
                "obligation_type": "report",
                "due_date": future_due.isoformat(),
                "reminder_date": reminder.isoformat(),
            },
        )
        assert reminder_obligation.status_code == 201, reminder_obligation.text
        reminder_export = client.get(
            "/api/reports/contract-obligations.csv"
            "?company_id=obligation-report-a&reminder_due_only=true"
        )
        reminder_rows = parse_csv_response(reminder_export)
        assert len(reminder_rows) == 2
        assert reminder_rows[1][3] == "یادآوری موعدشده"
        assert reminder_rows[1][10] == "reminder_due"
        assert reminder_rows[1][11] == str((future_due - date.today()).days)


def test_export_rejects_invalid_date_range_and_caps_rows():
    with TestClient(app) as client:
        invalid = client.get(
            "/api/reports/contract-obligations.csv?company_id=reports&due_from=2026-12-10&due_to=2026-12-01"
        )
        assert invalid.status_code == 422
        with connect() as db:
            for index in range(2):
                db.execute(
                    "INSERT INTO contracts(company_id,contract_number,title) VALUES(?,?,?)",
                    ("reports", f"C-{index}", f"قرارداد {index}"),
                )
                contract_id = db.execute("SELECT id FROM contracts WHERE company_id=? AND contract_number=?", ("reports", f"C-{index}")).fetchone()["id"]
                db.execute(
                    "INSERT INTO contract_versions(contract_id,version_number,title_snapshot,body_snapshot,created_by) VALUES(?,?,?,?,?)",
                    (contract_id, 1, f"قرارداد {index}", "", "test"),
                )
        limited = client.get("/api/reports/contracts.csv?company_id=reports&limit=1")
        assert limited.status_code == 413
        assert limited.json()["detail"]["code"] == "REPORT_ROW_LIMIT_EXCEEDED"


def test_export_rejects_cross_company_membership_for_authenticated_user():
    from app.auth import create_user_membership

    with TestClient(app) as client:
        create_user_membership(
            "report-user@example.com", "Report User", "Report-Password-2026",
            "report-authorized-company", "user",
        )
        login = client.post("/api/auth/login", json={
            "email": "report-user@example.com", "password": "Report-Password-2026",
        })
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        allowed = client.get(
            "/api/reports/contracts.csv?company_id=report-authorized-company", headers=headers,
        )
        denied = client.get(
            "/api/reports/contracts.csv?company_id=report-other-company", headers=headers,
        )
        assert allowed.status_code == 200
        assert denied.status_code == 403

@pytest.mark.parametrize(
    "value",
    [
        "\v=1+1",
        "\f+SUM(1,1)",
        "\x00@SUM(A1:A2)",
        "\u00a0=1+1",
        "\u2003-1+2",
        "\u0085=1+1",
        "\ufeff=1+1",
        "\u200b=1+1",
    ],
)
def test_csv_cell_neutralizes_formula_after_unicode_or_control_prefix(value):
    assert _csv_cell(value) == "'" + value


def test_csv_cell_keeps_ordinary_whitespace_and_numeric_values():
    assert _csv_cell("  ordinary text") == "  ordinary text"
    assert _csv_cell("ordinary text") == "ordinary text"
    assert _csv_cell("\u200fordinary text") == "\u200fordinary text"
    assert _csv_cell("\x00ordinary text") == "\x00ordinary text"
    # Preserve the pre-existing treatment of literal leading tab/CR/LF.
    assert _csv_cell("\tordinary text") == "'\tordinary text"
    assert _csv_cell(-1) == "-1"
    assert _csv_cell(12.5) == "12.5"
    assert _csv_cell(True) == "1"
    assert _csv_cell(None) == ""

@pytest.mark.parametrize("value", ["\u200fordinary text", "\u200eNormal text"])
def test_csv_cell_preserves_format_prefix_before_ordinary_text(value):
    assert _csv_cell(value) == value


@pytest.mark.parametrize("value", ["\tordinary text", "\rordinary text", "\nordinary text"])
def test_csv_cell_preserves_legacy_leading_control_prefix_handling(value):
    assert _csv_cell(value) == "'" + value

def test_contract_export_fails_closed_when_audit_cannot_be_committed(monkeypatch):
    with TestClient(app, raise_server_exceptions=False) as client:
        created = client.post("/api/contracts", json={
            "company_id": "report-audit-outage",
            "contract_number": "REPORT-AUDIT-001",
            "title": "قرارداد آزمون خروجی ممیزی",
        })
        assert created.status_code == 201, created.text

        def fail_report_audit(*_args, **_kwargs):
            raise OSError("simulated report audit store outage")

        monkeypatch.setattr("app.audit.write_audit", fail_report_audit)
        response = client.get("/api/reports/contracts.csv?company_id=report-audit-outage")
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated report audit store outage" not in response.text

        with connect() as db:
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='report'
                     AND entity_id='contracts' AND action='report.exported'""",
                ("report-audit-outage",),
            ).fetchone()["n"]
        assert audits == 0

