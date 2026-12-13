from fastapi.testclient import TestClient

import app.auth as auth_module
from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_supplier_edit_and_deactivation_preserve_history_and_block_new_procurement():
    with TestClient(app) as client:
        created = client.post("/api/commercial/suppliers", json={
            "company_id": "co-supplier-lifecycle", "supplier_code": "SUP-LIFE-01",
            "name": "تأمین‌کننده اولیه", "national_id": "14001234567",
            "contact_name": "رابط قبلی", "email": "old@example.com", "phone": "02100000000",
        })
        assert created.status_code == 201, created.text
        supplier_id = created.json()["id"]
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-supplier-lifecycle", "rfq_number": "RFQ-LIFE-01",
            "title": "خرید تجهیزات", "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201, rfq.text
        quote = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-supplier-lifecycle",
            json={"supplier_id": supplier_id, "amount_minor": 250000, "currency": "IRR", "delivery_days": 7},
        )
        assert quote.status_code == 201, quote.text
        edited = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-supplier-lifecycle", "name": "تأمین‌کننده بروزرسانی‌شده",
            "national_id": "14007654321", "contact_name": "رابط جدید",
            "email": "NEW@example.com", "phone": "02111111111",
        })
        assert edited.status_code == 200, edited.text
        assert edited.json()["name"] == "تأمین‌کننده بروزرسانی‌شده"
        assert edited.json()["national_id"] == "14007654321"
        assert edited.json()["contact_name"] == "رابط جدید"
        assert edited.json()["email"] == "new@example.com"
        assert edited.json()["supplier_code"] == "SUP-LIFE-01"

        inactive = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-supplier-lifecycle", "status": "inactive",
        })
        assert inactive.status_code == 200
        assert inactive.json()["status"] == "inactive"
        new_rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-supplier-lifecycle", "rfq_number": "RFQ-LIFE-02",
            "title": "استعلام جدید", "supplier_ids": [supplier_id],
        })
        assert new_rfq.status_code == 422
        late_quote = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-supplier-lifecycle",
            json={"supplier_id": supplier_id, "amount_minor": 260000, "currency": "IRR", "delivery_days": 8},
        )
        assert late_quote.status_code == 409
        blocked_order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-supplier-lifecycle", "po_number": "PO-LIFE-01",
            "quotation_id": quote.json()["id"],
            "award_reason": "آزمون جلوگیری از سفارش به تأمین‌کننده غیرفعال",
        })
        assert blocked_order.status_code == 409
        assert client.get("/api/commercial/suppliers?company_id=co-supplier-lifecycle").json()[0]["status"] == "inactive"
        empty_patch = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={"company_id":"co-supplier-lifecycle"})
        assert empty_patch.status_code == 422
        invalid_status = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={"company_id":"co-supplier-lifecycle","status":"suspended"})
        assert invalid_status.status_code == 422
        wrong_company = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={"company_id":"co-other","name":"نباید تغییر کند"})
        assert wrong_company.status_code == 404
        with connect() as db:
            events=db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE company_id=? AND entity_type='supplier' AND entity_id=? ORDER BY id""",
                ("co-supplier-lifecycle",str(supplier_id)),
            ).fetchall()
        assert [row["action"] for row in events] == [
            "supplier.created","supplier.updated","supplier.status_changed"
        ]
        for event in events[1:]:
            assert "new@example.com" not in event["details_json"]
            assert "تأمین‌کننده بروزرسانی‌شده" not in event["details_json"]


def test_supplier_update_requires_specialist_and_company_membership(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED","true")
    with TestClient(app) as client:
        create_user_membership("supplier-reader@example.com","Supplier Reader","Supplier-Reader-Password-2026","co-supplier-auth","user")
        create_user_membership("supplier-specialist@example.com","Supplier Specialist","Supplier-Specialist-Password-2026","co-supplier-auth","specialist")
        reader=_login(client,"supplier-reader@example.com","Supplier-Reader-Password-2026")
        specialist=_login(client,"supplier-specialist@example.com","Supplier-Specialist-Password-2026")
        created=client.post("/api/commercial/suppliers",headers=specialist,json={
            "company_id":"co-supplier-auth","supplier_code":"AUTH-SUP-1","name":"تأمین‌کننده مجاز"
        })
        assert created.status_code==201,created.text
        supplier_id=created.json()["id"]
        denied=client.patch(f"/api/commercial/suppliers/{supplier_id}",headers=reader,json={
            "company_id":"co-supplier-auth","name":"ویرایش غیرمجاز"
        })
        assert denied.status_code==403
        foreign=client.patch(f"/api/commercial/suppliers/{supplier_id}",headers=specialist,json={
            "company_id":"co-supplier-foreign","name":"ویرایش خارج از شرکت"
        })
        assert foreign.status_code==403
        allowed=client.patch(f"/api/commercial/suppliers/{supplier_id}",headers=specialist,json={
            "company_id":"co-supplier-auth","contact_name":"رابط مجاز"
        })
        assert allowed.status_code==200,allowed.text
        assert allowed.json()["contact_name"]=="رابط مجاز"
