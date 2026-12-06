from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_supplier_rfq_quote_comparison_and_purchase_order():
    with TestClient(app) as client:
        s1 = client.post("/api/commercial/suppliers", json={
            "company_id": "co-a", "supplier_code": "S-1", "name": "تأمین‌کننده الف"
        })
        s2 = client.post("/api/commercial/suppliers", json={
            "company_id": "co-a", "supplier_code": "S-2", "name": "تأمین‌کننده ب"
        })
        assert s1.status_code == s2.status_code == 201
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-a", "rfq_number": "RFQ-1", "title": "خرید تجهیزات",
            "supplier_ids": [s1.json()["id"], s2.json()["id"]]
        })
        assert rfq.status_code == 201
        rid = rfq.json()["id"]
        q1 = client.post(f"/api/commercial/rfqs/{rid}/quotations", json={
            "supplier_id": s1.json()["id"], "amount_minor": 120000,
            "currency": "IRR", "delivery_days": 8
        })
        q2 = client.post(f"/api/commercial/rfqs/{rid}/quotations", json={
            "supplier_id": s2.json()["id"], "amount_minor": 100000,
            "currency": "IRR", "delivery_days": 12
        })
        assert q1.status_code == q2.status_code == 201
        comparison = client.get(f"/api/commercial/rfqs/{rid}/comparison?company_id=co-a")
        assert comparison.status_code == 200
        assert comparison.json()["quotations"][0]["amount_minor"] == 100000
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-a", "po_number": "PO-1", "quotation_id": q2.json()["id"]
        })
        assert order.status_code == 201
        issued = client.post(f"/api/commercial/purchase-orders/{order.json()['id']}/issue?company_id=co-a")
        assert issued.status_code == 200
        assert issued.json()["status"] == "issued"


def test_non_invited_supplier_cannot_quote():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-b", "supplier_code": "S-3", "name": "تأمین‌کننده"
        }).json()
        invited = client.post("/api/commercial/suppliers", json={
            "company_id": "co-b", "supplier_code": "S-4", "name": "دعوت‌شده"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-b", "rfq_number": "RFQ-2", "title": "استعلام",
            "supplier_ids": [invited["id"]]
        }).json()
        response = client.post(f"/api/commercial/rfqs/{rfq['id']}/quotations", json={
            "supplier_id": supplier["id"], "amount_minor": 500,
            "currency": "IRR", "delivery_days": 2
        })
        assert response.status_code == 403
