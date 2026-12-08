from fastapi.testclient import TestClient

from app.database import DB_PATH, connect, initialize
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_contract_master_data_defaults_and_register_filters():
    with TestClient(app) as client:
        service = client.post("/api/contracts", json={
            "company_id": "co-master", "contract_number": "CTR-001",
            "title": "پشتیبانی سامانه", "contract_type": "service",
            "counterparty_name": "شرکت نمونه آلفا",
            "counterparty_registration_no": "REG-100",
            "responsible_person": "مسئول قرارداد",
            "amount_minor": 1250000, "currency": "irr",
            "start_date": "2026-12-01", "end_date": "2027-11-30",
            "notes": "شرح پرونده"
        })
        assert service.status_code == 201
        row = service.json()
        assert row["contract_type"] == "service"
        assert row["counterparty_name"] == "شرکت نمونه آلفا"
        assert row["counterparty_registration_no"] == "REG-100"
        assert row["amount_minor"] == 1250000
        assert row["currency"] == "IRR"
        assert row["start_date"] == "2026-12-01"
        assert row["end_date"] == "2027-11-30"

        defaulted = client.post("/api/contracts", json={
            "company_id": "co-master", "contract_number": "CTR-002",
            "title": "قرارداد محرمانگی", "contract_type": "nda"
        })
        assert defaulted.status_code == 201
        assert defaulted.json()["contract_type"] == "nda"
        assert defaulted.json()["counterparty_name"] == ""
        assert defaulted.json()["amount_minor"] is None
        assert defaulted.json()["currency"] == "IRR"

        other = client.post("/api/contracts", json={
            "company_id": "co-master", "contract_number": "CTR-003",
            "title": "تأمین تجهیزات", "contract_type": "goods_purchase",
            "counterparty_name": "شرکت نمونه بتا"
        })
        assert other.status_code == 201

        by_type = client.get("/api/contracts?company_id=co-master&contract_type=service")
        assert by_type.status_code == 200
        assert [item["contract_number"] for item in by_type.json()] == ["CTR-001"]

        by_status = client.get("/api/contracts?company_id=co-master&status=draft")
        assert by_status.status_code == 200
        assert len(by_status.json()) == 3

        by_counterparty = client.get(
            "/api/contracts?company_id=co-master&q=%D8%A2%D9%84%D9%81%D8%A7"
        )
        assert by_counterparty.status_code == 200
        assert [item["id"] for item in by_counterparty.json()] == [row["id"]]

        other_company = client.get(
            "/api/contracts?company_id=other-company&q=%D8%A2%D9%84%D9%81%D8%A7"
        )
        assert other_company.status_code == 200
        assert other_company.json() == []


def test_contract_master_data_rejects_invalid_values():
    with TestClient(app) as client:
        invalid_dates = client.post("/api/contracts", json={
            "company_id": "co-validation", "contract_number": "BAD-DATE",
            "title": "تاریخ نامعتبر", "start_date": "2027-02-01",
            "end_date": "2027-01-31"
        })
        assert invalid_dates.status_code == 422

        invalid_amount = client.post("/api/contracts", json={
            "company_id": "co-validation", "contract_number": "BAD-AMOUNT",
            "title": "مبلغ منفی", "amount_minor": -1
        })
        assert invalid_amount.status_code == 422

        invalid_currency = client.post("/api/contracts", json={
            "company_id": "co-validation", "contract_number": "BAD-CURRENCY",
            "title": "ارز نامعتبر", "currency": "RIAL"
        })
        assert invalid_currency.status_code == 422


def test_template_to_contract_preserves_master_data():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-template-master", "code": "SRV-1",
            "name": "قالب خدمات", "body": "متن پایه"
        })
        assert template.status_code == 201
        template_id = template.json()["id"]
        assert client.post(
            f"/api/templates/{template_id}/submit?company_id=co-template-master"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/approve?company_id=co-template-master"
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template_id}/publish?company_id=co-template-master"
        ).status_code == 200
        created = client.post(f"/api/templates/{template_id}/contracts", json={
            "company_id": "co-template-master", "contract_number": "SRV-2026-01",
            "title": "خدمات پشتیبانی", "created_by": "operator",
            "contract_type": "service", "counterparty_name": "تأمین‌کننده الف",
            "amount_minor": 4000000, "currency": "IRR",
            "start_date": "2026-12-10", "end_date": "2027-12-09"
        })
        assert created.status_code == 201
        assert created.json()["counterparty_name"] == "تأمین‌کننده الف"
        assert created.json()["contract_type"] == "service"
        assert created.json()["amount_minor"] == 4000000
        versions = client.get(
            f"/api/contracts/{created.json()['id']}/versions?company_id=co-template-master"
        )
        assert versions.status_code == 200
        assert versions.json()[0]["body_snapshot"] == "متن پایه"


def test_existing_sqlite_contract_table_receives_master_data_columns():
    with connect() as db:
        db.executescript("""
        CREATE TABLE contracts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            contract_number TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            current_version INTEGER NOT NULL DEFAULT 1,
            approved_version INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, contract_number)
        );
        INSERT INTO contracts(company_id,contract_number,title)
        VALUES('co-legacy','LEG-001','پرونده قدیمی');
        """)
    initialize()
    with connect() as db:
        row = db.execute(
            "SELECT contract_type,counterparty_name,currency,amount_minor "
            "FROM contracts WHERE contract_number=?",
            ("LEG-001",),
        ).fetchone()
        assert row["contract_type"] == "other"
        assert row["counterparty_name"] == ""
        assert row["currency"] == "IRR"
        assert row["amount_minor"] is None
