from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect
from app.auth import create_user_membership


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
        q1 = client.post(f"/api/commercial/rfqs/{rid}/quotations?company_id=co-a", json={
            "supplier_id": s1.json()["id"], "amount_minor": 120000,
            "currency": "IRR", "delivery_days": 8
        })
        q2 = client.post(f"/api/commercial/rfqs/{rid}/quotations?company_id=co-a", json={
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
        order_id = order.json()["id"]
        rfq_register = client.get("/api/commercial/rfqs?company_id=co-a")
        assert rfq_register.status_code == 200
        assert rfq_register.json()[0]["status"] == "awarded"
        assert rfq_register.json()[0]["quotation_count"] == 2

        duplicate_award = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-a", "po_number": "PO-DUPLICATE",
            "quotation_id": q1.json()["id"]
        })
        assert duplicate_award.status_code == 409
        item = client.post(f"/api/commercial/purchase-orders/{order_id}/items", json={
            "company_id": "co-a", "item_number": "1", "description": "تجهیز اصلی",
            "quantity_milli": 1000, "unit": "عدد", "unit_price_minor": 100000
        })
        assert item.status_code == 201
        assert item.json()["line_total_minor"] == 100000
        items = client.get(
            f"/api/commercial/purchase-orders/{order_id}/items?company_id=co-a"
        )
        assert items.status_code == 200
        assert items.json()["items_total_minor"] == 100000
        issued = client.post(f"/api/commercial/purchase-orders/{order_id}/issue?company_id=co-a")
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
        response = client.post(f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-b", json={
            "supplier_id": supplier["id"], "amount_minor": 500,
            "currency": "IRR", "delivery_days": 2
        })
        assert response.status_code == 403


def test_partial_receipts_full_receipt_and_return_limits():
    with TestClient(app) as client:
        warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": "co-receipt", "warehouse_code": "MAIN",
            "name": "انبار اصلی", "is_default": True,
        })
        assert warehouse.status_code == 201
        warehouse_id = warehouse.json()["id"]
        assert warehouse.json()["is_default"] == 1
        other_warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": "other-company", "warehouse_code": "OTHER",
            "name": "انبار شرکت دیگر",
        }).json()
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-receipt", "supplier_code": "SUP-R", "name": "تأمین‌کننده"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-receipt", "rfq_number": "RFQ-R", "title": "تجهیزات",
            "supplier_ids": [supplier["id"]]
        }).json()
        quotation = client.post(f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-receipt", json={
            "supplier_id": supplier["id"], "amount_minor": 1000,
            "currency": "IRR", "delivery_days": 4
        }).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-receipt", "po_number": "PO-R",
            "quotation_id": quotation["id"]
        }).json()
        order_id = order["id"]
        item = client.post(f"/api/commercial/purchase-orders/{order_id}/items", json={
            "company_id": "co-receipt", "item_number": "1", "description": "کالای قابل تحویل",
            "quantity_milli": 1000, "unit": "عدد", "unit_price_minor": 1000
        })
        assert item.status_code == 201
        assert client.post(f"/api/commercial/purchase-orders/{order_id}/receipts", json={
            "company_id": "co-receipt", "warehouse_id": warehouse_id, "receipt_number": "GRN-0",
            "amount_minor": 100, "notes": "قبل از صدور",
            "items": [{"order_item_id": item.json()["id"], "quantity_milli": 100}]
        }).status_code == 409

        assert client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id=co-receipt"
        ).status_code == 200

        wrong_warehouse = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts",
            json={
                "company_id": "co-receipt", "warehouse_id": other_warehouse["id"],
                "receipt_number": "GRN-WRONG-WAREHOUSE", "amount_minor": 1,
                "items": [{"order_item_id": item.json()["id"], "quantity_milli": 1}],
            },
        )
        assert wrong_warehouse.status_code == 404

        first = client.post(f"/api/commercial/purchase-orders/{order_id}/receipts", json={
            "company_id": "co-receipt", "warehouse_id": warehouse_id, "receipt_number": "GRN-1", "amount_minor": 400,
            "items": [{"order_item_id": item.json()["id"], "quantity_milli": 400}]
        })
        assert first.status_code == 201
        assert first.json()["remaining_amount_minor"] == 600
        assert first.json()["order_status"] == "issued"

        too_much = client.post(f"/api/commercial/purchase-orders/{order_id}/receipts", json={
            "company_id": "co-receipt", "warehouse_id": warehouse_id, "receipt_number": "GRN-OVER", "amount_minor": 601,
            "items": [{"order_item_id": item.json()["id"], "quantity_milli": 601}]
        })
        assert too_much.status_code == 409

        second = client.post(f"/api/commercial/purchase-orders/{order_id}/receipts", json={
            "company_id": "co-receipt", "warehouse_id": warehouse_id, "receipt_number": "GRN-2", "amount_minor": 600,
            "items": [{"order_item_id": item.json()["id"], "quantity_milli": 600}]
        })
        assert second.status_code == 201
        assert second.json()["order_status"] == "received"
        assert second.json()["remaining_amount_minor"] == 0

        receipt_id = first.json()["receipt"]["id"]
        receipt_item_id = first.json()["items"][0]["id"]
        returned = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns",
            json={"company_id": "co-receipt", "return_number": "RET-1",
                  "amount_minor": 150, "reason": "آسیب‌دیدگی بخشی از کالا",
                  "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 150}]}
        )
        assert returned.status_code == 201
        assert returned.json()["remaining_returnable_minor"] == 250

        over_return = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns",
            json={"company_id": "co-receipt", "return_number": "RET-OVER",
                  "amount_minor": 251, "reason": "مرجوعی مازاد",
                  "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 251}]}
        )
        assert over_return.status_code == 409

        receipt_list = client.get(
            f"/api/commercial/purchase-orders/{order_id}/receipts?company_id=co-receipt"
        )
        assert receipt_list.status_code == 200
        assert len(receipt_list.json()) == 2
        first_receipt_item = receipt_list.json()[0]["items"][0]
        assert first_receipt_item["returned_quantity_milli"] == 150
        assert first_receipt_item["remaining_returnable_quantity_milli"] == 250
        returns = client.get(
            f"/api/commercial/purchase-orders/{order_id}/returns?company_id=co-receipt"
        )
        assert returns.status_code == 200
        assert len(returns.json()) == 1

        order_register = client.get(
            "/api/commercial/purchase-orders?company_id=co-receipt"
        )
        assert order_register.status_code == 200
        assert order_register.json()[0]["received_amount_minor"] == 1000
        assert order_register.json()[0]["returned_amount_minor"] == 150
        assert order_register.json()[0]["outstanding_amount_minor"] == 0

        inventory = client.get("/api/commercial/inventory?company_id=co-receipt")
        assert inventory.status_code == 200
        assert len(inventory.json()) == 1
        stock = inventory.json()[0]
        assert stock["warehouse_id"] == warehouse_id
        assert stock["received_quantity_milli"] == 1000
        assert stock["returned_quantity_milli"] == 150
        assert stock["on_hand_quantity_milli"] == 850

        scoped_inventory = client.get(
            "/api/commercial/inventory?company_id=co-receipt&warehouse_id="+str(warehouse_id)
        )
        assert scoped_inventory.status_code == 200
        assert len(scoped_inventory.json()) == 1


def test_receipt_and_return_queries_enforce_company_scope():
    with TestClient(app) as client:
        response = client.get(
            "/api/commercial/purchase-orders/999/receipts?company_id=other-company"
        )
        assert response.status_code == 404



def test_purchase_order_items_are_company_scoped_and_balanced_before_issue():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-items", "supplier_code": "ITEM-SUP", "name": "تأمین‌کننده اقلام"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-items", "rfq_number": "ITEM-RFQ", "title": "اقلام سفارش",
            "supplier_ids": [supplier["id"]]
        }).json()
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-items",
            json={"supplier_id": supplier["id"], "amount_minor": 2500,
                  "currency": "IRR", "delivery_days": 2}
        ).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-items", "po_number": "ITEM-PO",
            "quotation_id": quotation["id"]
        }).json()
        order_id = order["id"]

        assert client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id=co-items"
        ).status_code == 409

        wrong_company = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            json={"company_id": "another-company", "item_number": "1",
                  "description": "نباید درج شود", "quantity_milli": 1000,
                  "unit": "عدد", "unit_price_minor": 2500}
        )
        assert wrong_company.status_code == 404

        over_limit = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            json={"company_id": "co-items", "item_number": "1",
                  "description": "قلم بیش از سقف", "quantity_milli": 1000,
                  "unit": "عدد", "unit_price_minor": 2501}
        )
        assert over_limit.status_code == 409

        first = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            json={"company_id": "co-items", "item_number": "1",
                  "description": "قلم اول", "quantity_milli": 1000,
                  "unit": "عدد", "unit_price_minor": 1500}
        )
        assert first.status_code == 201
        assert first.json()["line_total_minor"] == 1500

        second = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            json={"company_id": "co-items", "item_number": "2",
                  "description": "قلم دوم", "quantity_milli": 2000,
                  "unit": "کیلوگرم", "unit_price_minor": 500}
        )
        assert second.status_code == 201
        assert second.json()["line_total_minor"] == 1000

        items = client.get(
            f"/api/commercial/purchase-orders/{order_id}/items?company_id=co-items"
        )
        assert items.status_code == 200
        assert items.json()["items_total_minor"] == 2500
        assert len(items.json()["items"]) == 2

        issued = client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id=co-items"
        )
        assert issued.status_code == 200

        blocked = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            json={"company_id": "co-items", "item_number": "3",
                  "description": "قلم پس از صدور", "quantity_milli": 1000,
                  "unit": "عدد", "unit_price_minor": 1}
        )
        assert blocked.status_code == 409



def test_rfq_close_cancel_and_closed_rfq_rejects_new_quotations():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-rfq-state", "supplier_code": "STATE-SUP",
            "name": "تأمین‌کننده گردش وضعیت"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-rfq-state", "rfq_number": "STATE-RFQ",
            "title": "استعلام دارای وضعیت", "supplier_ids": [supplier["id"]]
        }).json()

        listed = client.get("/api/commercial/rfqs?company_id=co-rfq-state")
        assert listed.status_code == 200
        assert listed.json()[0]["status"] == "open"
        assert listed.json()[0]["invited_supplier_count"] == 1

        closed = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/close?company_id=co-rfq-state"
        )
        assert closed.status_code == 200
        assert closed.json()["status"] == "closed"

        blocked_quote = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-rfq-state",
            json={
                "supplier_id": supplier["id"], "amount_minor": 5000,
                "currency": "IRR", "delivery_days": 3
            }
        )
        assert blocked_quote.status_code == 409

        cancelled = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/cancel?company_id=co-rfq-state"
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"

        repeated_cancel = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/cancel?company_id=co-rfq-state"
        )
        assert repeated_cancel.status_code == 409

        final_list = client.get("/api/commercial/rfqs?company_id=co-rfq-state")
        assert final_list.json()[0]["status"] == "cancelled"



def test_supplier_profile_edit_status_lifecycle_and_audit():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-supplier-lifecycle", "supplier_code": "SUP-LIFE-01",
            "name": "تأمین‌کننده اولیه", "national_id": "14001234567",
            "contact_name": "رابط قبلی", "email": "old@example.com", "phone": "02100000000",
        })
        assert supplier.status_code == 201
        supplier_id = supplier.json()["id"]
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-supplier-lifecycle", "rfq_number": "RFQ-LIFE-01",
            "title": "خرید تجهیزات", "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-supplier-lifecycle",
            json={"supplier_id": supplier_id, "amount_minor": 250000, "currency": "IRR", "delivery_days": 7},
        )
        assert quotation.status_code == 201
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
        new_order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-supplier-lifecycle", "po_number": "PO-LIFE-01",
            "quotation_id": quotation.json()["id"],
        })
        assert new_order.status_code == 409
        inactive_again = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-supplier-lifecycle", "status": "inactive",
        })
        assert inactive_again.status_code == 200
        missing = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-supplier-lifecycle",
        })
        assert missing.status_code == 422
        invalid_status = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-supplier-lifecycle", "status": "suspended",
        })
        assert invalid_status.status_code == 422
        wrong_company = client.patch(f"/api/commercial/suppliers/{supplier_id}", json={
            "company_id": "co-other", "name": "نباید جابجا شود",
        })
        assert wrong_company.status_code == 404
        register = client.get("/api/commercial/suppliers?company_id=co-supplier-lifecycle")
        assert register.status_code == 200 and len(register.json()) == 1
        assert register.json()[0]["status"] == "inactive"
        with connect() as db:
            events = db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE company_id=? AND entity_type='supplier' AND entity_id=? ORDER BY id""",
                ("co-supplier-lifecycle", str(supplier_id)),
            ).fetchall()
        assert [row["action"] for row in events] == [
            "supplier.created", "supplier.updated", "supplier.status_changed"
        ]
        for row in events[1:]:
            assert "new@example.com" not in row["details_json"]
            assert "تأمین‌کننده بروزرسانی‌شده" not in row["details_json"]


def test_supplier_profile_update_requires_specialist_and_company_scope(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "supplier-reader@example.com", "Supplier Reader", "Supplier-Reader-Password-2026",
            "co-supplier-auth", "user",
        )
        create_user_membership(
            "supplier-specialist@example.com", "Supplier Specialist", "Supplier-Specialist-Password-2026",
            "co-supplier-auth", "specialist",
        )
        reader = client.post("/api/auth/login", json={
            "email": "supplier-reader@example.com", "password": "Supplier-Reader-Password-2026",
        }).json()["access_token"]
        specialist = client.post("/api/auth/login", json={
            "email": "supplier-specialist@example.com", "password": "Supplier-Specialist-Password-2026",
        }).json()["access_token"]
        reader_headers = {"Authorization": f"Bearer {reader}"}
        specialist_headers = {"Authorization": f"Bearer {specialist}"}
        created = client.post("/api/commercial/suppliers", headers=specialist_headers, json={
            "company_id": "co-supplier-auth", "supplier_code": "AUTH-SUP-1", "name": "تأمین‌کننده مجاز",
        })
        assert created.status_code == 201
        supplier_id = created.json()["id"]
        denied_role = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=reader_headers, json={
            "company_id": "co-supplier-auth", "name": "ویرایش غیرمجاز",
        })
        assert denied_role.status_code == 403
        denied_company = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=specialist_headers, json={
            "company_id": "co-supplier-foreign", "name": "ویرایش خارج از شرکت",
        })
        assert denied_company.status_code == 403
        allowed = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=specialist_headers, json={
            "company_id": "co-supplier-auth", "contact_name": "رابط مجاز",
        })
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["contact_name"] == "رابط مجاز"
