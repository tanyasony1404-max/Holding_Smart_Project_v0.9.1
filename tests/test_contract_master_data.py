from fastapi.testclient import TestClient

from app.auth import create_user_membership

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

def test_template_catalog_pagination_published_snapshot_and_privileged_read_audit():
    company = "co-template-catalog"
    accounts = {
        "author": ("catalog-author@example.com", "Catalog-Author-Password-2026!", "specialist"),
        "approver": ("catalog-approver@example.com", "Catalog-Approver-Password-2026!", "manager"),
        "publisher": ("catalog-publisher@example.com", "Catalog-Publisher-Password-2026!", "senior_manager"),
        "viewer": ("catalog-viewer@example.com", "Catalog-Viewer-Password-2026!", "user"),
    }

    with TestClient(app) as client:
        tokens = {}
        for role, (email, password, membership_role) in accounts.items():
            create_user_membership(email, role.title(), password, company, membership_role)
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200, login.text
            tokens[role] = {"Authorization": "Bearer " + login.json()["access_token"]}

        def create_published_template(code, name, body):
            created = client.post(
                "/api/templates",
                headers=tokens["author"],
                json={
                    "company_id": company,
                    "code": code,
                    "name": name,
                    "body": body,
                    "category": "خدمات",
                },
            )
            assert created.status_code == 201, created.text
            template_id = created.json()["id"]
            submitted = client.post(
                f"/api/templates/{template_id}/submit?company_id={company}",
                headers=tokens["author"],
            )
            assert submitted.status_code == 200, submitted.text
            approved = client.post(
                f"/api/templates/{template_id}/approve?company_id={company}",
                headers=tokens["approver"],
            )
            assert approved.status_code == 200, approved.text
            published = client.post(
                f"/api/templates/{template_id}/publish?company_id={company}",
                headers=tokens["publisher"],
            )
            assert published.status_code == 200, published.text
            return template_id

        first_id = create_published_template(
            "CATALOG-SRV-A", "Published service A", "Published body A"
        )
        second_id = create_published_template(
            "CATALOG-SRV-B", "Published service B", "Published body B"
        )

        revision = client.post(
            f"/api/templates/{first_id}/revisions?company_id={company}",
            headers=tokens["author"],
            json={
                "name": "Unpublished working revision A",
                "body": "Draft body that must not leak",
                "category": "پیش‌نویس",
            },
        )
        assert revision.status_code == 201, revision.text

        draft = client.post(
            "/api/templates",
            headers=tokens["author"],
            json={
                "company_id": company,
                "code": "CATALOG-DRAFT",
                "name": "Unpublished draft",
                "body": "Unpublished draft body",
                "category": "خدمات",
            },
        )
        assert draft.status_code == 201, draft.text

        first_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=0",
            headers=tokens["viewer"],
        )
        assert first_page.status_code == 200, first_page.text
        assert first_page.headers["x-total-count"] == "2"
        assert first_page.headers["x-page-limit"] == "1"
        assert first_page.headers["x-page-offset"] == "0"
        assert first_page.headers["x-has-more"] == "true"
        assert len(first_page.json()) == 1
        first = first_page.json()[0]
        assert first["id"] == first_id
        assert first["name"] == "Published service A"
        assert first["body"] == "Published body A"
        assert first["current_version"] == 1
        assert first["current_version_status"] == "PUBLISHED"
        assert "Draft body that must not leak" not in str(first)
        assert "Unpublished working revision A" not in str(first)
        assert "Unpublished draft" not in str(first)

        second_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=1",
            headers=tokens["viewer"],
        )
        assert second_page.status_code == 200, second_page.text
        assert second_page.headers["x-total-count"] == "2"
        assert second_page.headers["x-has-more"] == "false"
        assert len(second_page.json()) == 1
        assert second_page.json()[0]["id"] == second_id
        assert second_page.json()[0]["body"] == "Published body B"

        assert client.get(
            f"/api/templates?company_id={company}&limit=0",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            f"/api/templates?company_id={company}&limit=1001",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            f"/api/templates?company_id={company}&offset=-1",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            "/api/templates?company_id=another-company",
            headers=tokens["viewer"],
        ).status_code == 403

        # Published catalog reads by ordinary members are not written to the
        # privileged read-audit stream.
        with connect() as db:
            viewer_events = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE action='template.catalog_read' AND actor_id=?",
                (accounts["viewer"][0],),
            ).fetchone()["total"]
        assert viewer_events == 0

        privileged_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=0",
            headers=tokens["author"],
        )
        assert privileged_page.status_code == 200, privileged_page.text
        assert privileged_page.headers["x-total-count"] == "3"
        assert privileged_page.headers["x-has-more"] == "true"
        with connect() as db:
            audit_row = db.execute(
                "SELECT actor_id,entity_type,entity_id,action,details_json "
                "FROM audit_events WHERE action='template.catalog_read' "
                "ORDER BY id DESC LIMIT 1"
            ).fetchone()
        assert audit_row["actor_id"] == accounts["author"][0]
        assert audit_row["entity_type"] == "contract_template_catalog"
        assert audit_row["entity_id"] == "list"
        assert audit_row["action"] == "template.catalog_read"
        assert '"includes_working_versions":true' in audit_row["details_json"]
        assert '"total_count":3' in audit_row["details_json"]
        assert "Published body A" not in audit_row["details_json"]
        assert "Draft body that must not leak" not in audit_row["details_json"]
