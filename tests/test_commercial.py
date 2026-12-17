from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import sqlite3

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_supplier_and_quotation_text_fields_are_normalized():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": " co-normalize ",
            "supplier_code": " SUP-NORM ",
            "name": "  شرکت نمونه  ",
            "national_id": "  123456  ",
            "contact_name": "  مدیر فروش  ",
            "email": "  SALES@EXAMPLE.COM  ",
            "phone": "  +98-21-555  ",
        })
        assert supplier.status_code == 201, supplier.text
        supplier_data = supplier.json()
        assert supplier_data["company_id"] == "co-normalize"
        assert supplier_data["supplier_code"] == "SUP-NORM"
        assert supplier_data["name"] == "شرکت نمونه"
        assert supplier_data["national_id"] == "123456"
        assert supplier_data["contact_name"] == "مدیر فروش"
        assert supplier_data["email"] == "sales@example.com"
        assert supplier_data["phone"] == "+98-21-555"

        blank_name = client.post("/api/commercial/suppliers", json={
            "company_id": "co-normalize", "supplier_code": "SUP-BLANK", "name": "   "
        })
        assert blank_name.status_code == 422

        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-normalize", "rfq_number": "RFQ-NORM",
            "title": "استعلام آزمون استانداردسازی", "supplier_ids": [supplier_data["id"]]
        })
        assert rfq.status_code == 201, rfq.text
        quote_url = (
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations"
            "?company_id=co-normalize"
        )
        quote = client.post(quote_url, json={
            "supplier_id": supplier_data["id"], "amount_minor": 5000,
            "currency": " usd ", "delivery_days": 3,
        })
        assert quote.status_code == 201, quote.text
        assert quote.json()["currency"] == "USD"

        invalid_currency = client.post(quote_url, json={
            "supplier_id": supplier_data["id"], "amount_minor": 5000,
            "currency": "ریال", "delivery_days": 3,
        })
        assert invalid_currency.status_code == 422


def test_rfq_and_quotation_text_fields_are_normalized_and_invalid_invitees_rejected():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-rfq-normalize", "supplier_code": "RFQ-NORM-SUP",
            "name": "تأمین‌کننده آزمون استعلام",
        })
        assert supplier.status_code == 201, supplier.text
        supplier_id = supplier.json()["id"]

        rfq_headers = {"Idempotency-Key": "rfq-normalize-replay-2026"}
        rfq = client.post("/api/commercial/rfqs", headers=rfq_headers, json={
            "company_id": " co-rfq-normalize ",
            "rfq_number": " RFQ-NORM-02 ",
            "title": "  خرید تجهیزات اداری  ",
            "description": "  شرح درخواست خرید  ",
            "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201, rfq.text
        assert rfq.json()["company_id"] == "co-rfq-normalize"
        assert rfq.json()["rfq_number"] == "RFQ-NORM-02"
        assert rfq.json()["title"] == "خرید تجهیزات اداری"
        assert rfq.json()["description"] == "شرح درخواست خرید"
        rfq_replay = client.post("/api/commercial/rfqs", headers=rfq_headers, json={
            "company_id": "co-rfq-normalize", "rfq_number": "RFQ-NORM-02",
            "title": "خرید تجهیزات اداری", "description": "شرح درخواست خرید",
            "supplier_ids": [supplier_id],
        })
        assert rfq_replay.status_code == 201, rfq_replay.text
        assert rfq_replay.headers["idempotency-replayed"] == "true"
        assert rfq_replay.json() == rfq.json()

        quote_headers = {"Idempotency-Key": "quotation-normalize-replay-2026"}
        quote = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-rfq-normalize",
            headers=quote_headers,
            json={
                "supplier_id": supplier_id,
                "amount_minor": 25000,
                "currency": " eur ",
                "delivery_days": 5,
                "notes": "  تحویل در محل شرکت  ",
            },
        )
        assert quote.status_code == 201, quote.text
        assert quote.json()["currency"] == "EUR"
        assert quote.json()["notes"] == "تحویل در محل شرکت"
        quote_replay = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-rfq-normalize",
            headers=quote_headers,
            json={"supplier_id": supplier_id, "amount_minor": 25000,
                  "currency": "EUR", "delivery_days": 5,
                  "notes": "تحویل در محل شرکت"},
        )
        assert quote_replay.status_code == 201, quote_replay.text
        assert quote_replay.headers["idempotency-replayed"] == "true"
        assert quote_replay.json() == quote.json()

        for invalid_payload in (
            {"company_id": "co-rfq-normalize", "rfq_number": "   ",
             "title": "عنوان", "supplier_ids": [supplier_id]},
            {"company_id": "co-rfq-normalize", "rfq_number": "RFQ-BLANK-TITLE",
             "title": "   ", "supplier_ids": [supplier_id]},
            {"company_id": "co-rfq-normalize", "rfq_number": "RFQ-ZERO-ID",
             "title": "عنوان", "supplier_ids": [0]},
            {"company_id": "co-rfq-normalize", "rfq_number": "RFQ-NEGATIVE-ID",
             "title": "عنوان", "supplier_ids": [-4]},
            {"company_id": "co-rfq-normalize", "rfq_number": "RFQ-DUPLICATE-ID",
             "title": "عنوان", "supplier_ids": [supplier_id, supplier_id]},
        ):
            invalid = client.post("/api/commercial/rfqs", json=invalid_payload)
            assert invalid.status_code == 422, invalid.text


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
        purchase_order_payload = {
            "company_id": "co-a",
            "po_number": "PO-1",
            "quotation_id": q2.json()["id"],
            "award_reason": "تحویل قابل قبول و صرفه اقتصادی با رعایت مشخصات فنی",
        }
        purchase_order_headers = {"Idempotency-Key": "purchase-order-award-idempotency-2026"}
        order = client.post(
            "/api/commercial/purchase-orders",
            headers=purchase_order_headers,
            json=purchase_order_payload,
        )
        assert order.status_code == 201, order.text
        replayed_order = client.post(
            "/api/commercial/purchase-orders",
            headers=purchase_order_headers,
            json=purchase_order_payload,
        )
        assert replayed_order.status_code == 201, replayed_order.text
        assert replayed_order.headers["idempotency-replayed"] == "true"
        assert replayed_order.json() == order.json()
        assert order.json()["award_reason"] == purchase_order_payload["award_reason"]
        award_decision = client.get(
            f"/api/commercial/rfqs/{rid}/award-decision?company_id=co-a"
        )
        assert award_decision.status_code == 200, award_decision.text
        assert award_decision.json()["quotation_id"] == q2.json()["id"]
        assert award_decision.json()["supplier_id"] == s2.json()["id"]
        assert award_decision.json()["purchase_order_id"] == order.json()["id"]
        assert award_decision.json()["award_reason"] == purchase_order_payload["award_reason"]
        mismatch_order = client.post(
            "/api/commercial/purchase-orders",
            headers=purchase_order_headers,
            json={**purchase_order_payload, "po_number": "PO-CHANGED"},
        )
        assert mismatch_order.status_code == 409
        mismatch_reason = client.post(
            "/api/commercial/purchase-orders",
            headers=purchase_order_headers,
            json={**purchase_order_payload, "award_reason": "دلیل متفاوت برای همان کلید تکرارپذیری"},
        )
        assert mismatch_reason.status_code == 409
        order_id = order.json()["id"]
        rfq_register = client.get("/api/commercial/rfqs?company_id=co-a")
        assert rfq_register.status_code == 200
        assert rfq_register.json()[0]["status"] == "awarded"
        assert rfq_register.json()[0]["quotation_count"] == 2

        duplicate_award = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-a", "po_number": "PO-DUPLICATE",
            "quotation_id": q1.json()["id"],
            "award_reason": "پیشنهاد جایگزین برای آزمون کنترل انتخاب"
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
        issue_url = f"/api/commercial/purchase-orders/{order_id}/issue?company_id=co-a"
        issue_headers = {"Idempotency-Key": "purchase-order-issue-idempotency-2026"}
        issued = client.post(issue_url, headers=issue_headers)
        assert issued.status_code == 200, issued.text
        assert issued.json()["status"] == "issued"
        replayed_issue = client.post(issue_url, headers=issue_headers)
        assert replayed_issue.status_code == 200, replayed_issue.text
        assert replayed_issue.headers["idempotency-replayed"] == "true"
        assert replayed_issue.json() == issued.json()



def test_rfq_creation_idempotency_replays_invitation_set_and_rejects_changed_payload():
    with TestClient(app) as client:
        suppliers = []
        for code in ("RFQ-IDEM-A", "RFQ-IDEM-B"):
            response = client.post("/api/commercial/suppliers", json={
                "company_id": "co-rfq-idem",
                "supplier_code": code,
                "name": code,
            })
            assert response.status_code == 201, response.text
            suppliers.append(response.json()["id"])

        payload = {
            "company_id": "co-rfq-idem",
            "rfq_number": "RFQ-IDEM-001",
            "title": "استعلام برای آزمون تکرارپذیری",
            "description": "دو تأمین‌کننده دعوت‌شده",
            "supplier_ids": suppliers,
        }
        headers = {"Idempotency-Key": "rfq-create-idempotency-2026"}
        created = client.post("/api/commercial/rfqs", headers=headers, json=payload)
        assert created.status_code == 201, created.text

        # Invitation ordering is not semantically meaningful; an equivalent
        # request with a reversed supplier list must replay the stored response.
        replayed = client.post(
            "/api/commercial/rfqs",
            headers=headers,
            json={**payload, "supplier_ids": list(reversed(suppliers))},
        )
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == created.json()

        mismatch = client.post(
            "/api/commercial/rfqs",
            headers=headers,
            json={**payload, "title": "عنوان متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            rfq_count = db.execute(
                "SELECT COUNT(*) AS total FROM rfqs WHERE company_id=?",
                ("co-rfq-idem",),
            ).fetchone()["total"]
            invitation_count = db.execute(
                """SELECT COUNT(*) AS total FROM rfq_invitations i
                   JOIN rfqs r ON r.id=i.rfq_id
                   WHERE r.company_id=? AND r.id=?""",
                ("co-rfq-idem", created.json()["id"]),
            ).fetchone()["total"]
        assert rfq_count == 1
        assert invitation_count == 2


def test_supplier_quotation_idempotency_replays_after_rfq_closes_and_rejects_changed_body():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-quote-idem",
            "supplier_code": "QUOTE-IDEM-SUP",
            "name": "تأمین‌کننده آزمون تکرارپذیری پیشنهاد",
        })
        assert supplier.status_code == 201, supplier.text
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-quote-idem",
            "rfq_number": "QUOTE-IDEM-RFQ",
            "title": "استعلام برای آزمون تکرارپذیری پیشنهاد",
            "supplier_ids": [supplier.json()["id"]],
        })
        assert rfq.status_code == 201, rfq.text

        quote_url = (
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations"
            "?company_id=co-quote-idem"
        )
        payload = {
            "supplier_id": supplier.json()["id"],
            "amount_minor": 125000,
            "currency": "IRR",
            "delivery_days": 5,
            "notes": "پیشنهاد اولیه",
        }
        headers = {"Idempotency-Key": "supplier-quotation-idempotency-2026"}
        created = client.post(quote_url, headers=headers, json=payload)
        assert created.status_code == 201, created.text

        # The replay must survive a later RFQ state transition because the
        # original command already committed and its response was lost.
        closed = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/close?company_id=co-quote-idem"
        )
        assert closed.status_code == 200, closed.text

        replayed = client.post(quote_url, headers=headers, json=payload)
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == created.json()

        mismatch = client.post(
            quote_url,
            headers=headers,
            json={**payload, "amount_minor": payload["amount_minor"] + 1},
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            quotation_count = db.execute(
                "SELECT COUNT(*) AS total FROM quotations WHERE rfq_id=?",
                (rfq.json()["id"],),
            ).fetchone()["total"]
        assert quotation_count == 1


def test_rfq_contract_link_is_company_scoped_and_inherited_to_purchase_order():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "co-link",
            "contract_number": "CTR-LINK-001",
            "title": "قرارداد مرجع خرید",
        })
        foreign_contract = client.post("/api/contracts", json={
            "company_id": "co-other",
            "contract_number": "CTR-FOREIGN-001",
            "title": "قرارداد شرکت دیگر",
        })
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-link",
            "supplier_code": "SUP-LINK",
            "name": "تأمین‌کننده پیوند",
        })
        assert contract.status_code == foreign_contract.status_code == supplier.status_code == 201

        foreign_link = client.post("/api/commercial/rfqs", json={
            "company_id": "co-link",
            "rfq_number": "RFQ-FOREIGN-LINK",
            "title": "استعلام با قرارداد شرکت دیگر",
            "contract_id": foreign_contract.json()["id"],
            "supplier_ids": [supplier.json()["id"]],
        })
        assert foreign_link.status_code == 422

        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-link",
            "rfq_number": "RFQ-LINK-001",
            "title": "استعلام مرتبط با قرارداد",
            "contract_id": contract.json()["id"],
            "supplier_ids": [supplier.json()["id"]],
        })
        assert rfq.status_code == 201, rfq.text
        assert rfq.json()["contract_id"] == contract.json()["id"]
        assert rfq.json()["contract_number"] == "CTR-LINK-001"

        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-link",
            json={
                "supplier_id": supplier.json()["id"],
                "amount_minor": 125000,
                "currency": "IRR",
                "delivery_days": 5,
            },
        )
        assert quotation.status_code == 201, quotation.text
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-link",
            "po_number": "PO-LINK-001",
            "quotation_id": quotation.json()["id"],
            "award_reason": "تطبیق مشخصات فنی و تحویل در موعد مقرر",
        })
        assert order.status_code == 201, order.text
        assert order.json()["contract_id"] == contract.json()["id"]
        assert order.json()["contract_number"] == "CTR-LINK-001"

        register = client.get("/api/commercial/purchase-orders?company_id=co-link")
        assert register.status_code == 200
        assert register.json()[0]["contract_id"] == contract.json()["id"]
        assert register.json()[0]["contract_title"] == "قرارداد مرجع خرید"

        trace = client.get(
            f"/api/commercial/contracts/{contract.json()['id']}/procurement-trace?company_id=co-link"
        )
        assert trace.status_code == 200, trace.text
        assert trace.json()["contract_id"] == contract.json()["id"]
        assert trace.json()["rfq_count"] == 1
        assert trace.json()["purchase_order_count"] == 1
        assert trace.json()["rfqs"][0]["rfq_number"] == "RFQ-LINK-001"
        assert trace.json()["purchase_orders"][0]["po_number"] == "PO-LINK-001"
        assert trace.json()["purchase_orders"][0]["supplier_name"] == "تأمین‌کننده پیوند"
        assert trace.json()["purchase_orders"][0]["received_amount_minor"] == 0
        assert trace.json()["purchase_orders"][0]["net_received_amount_minor"] == 0
        assert trace.json()["purchase_orders"][0]["remaining_amount_minor"] == 125000

        hidden_from_other_company = client.get(
            f"/api/commercial/contracts/{contract.json()['id']}/procurement-trace?company_id=co-other"
        )
        assert hidden_from_other_company.status_code == 404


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
            "quotation_id": quotation["id"],
            "award_reason": "توجیه فنی و زمان تحویل متناسب با نیاز",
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
        second_receipt_item_id = second.json()["items"][0]["id"]
        assert first.json()["items"][0]["quality_status"] == "pending"
        pending_return = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns",
            json={"company_id": "co-receipt", "return_number": "RET-PENDING",
                  "amount_minor": 100, "reason": "تلاش پیش از بازرسی",
                  "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 100}]}
        )
        assert pending_return.status_code == 409
        missing_quality_reason = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "quarantined"},
        )
        assert missing_quality_reason.status_code == 422
        quarantined = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "quarantined", "note": "نیازمند بررسی"},
        )
        assert quarantined.status_code == 200
        assert quarantined.json()["quality_status"] == "quarantined"
        quarantined_return = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/returns",
            json={"company_id": "co-receipt", "return_number": "RET-QUARANTINED",
                  "amount_minor": 100, "reason": "تلاش در زمان قرنطینه",
                  "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 100}]}
        )
        assert quarantined_return.status_code == 409
        held_inventory = client.get("/api/commercial/inventory?company_id=co-receipt").json()[0]
        assert held_inventory["quarantined_quantity_milli"] == 400
        assert held_inventory["pending_quality_quantity_milli"] == 600
        assert held_inventory["on_hand_quantity_milli"] == 0
        released = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "accepted", "note": "تأیید کنترل کیفیت"},
        )
        assert released.status_code == 200
        accepted_second = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{second.json()['receipt']['id']}/items/{second_receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "accepted", "note": "تأیید کنترل کیفیت"},
        )
        assert accepted_second.status_code == 200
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

        rejected = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "rejected", "note": "رد نهایی پس از آزمون"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["quality_status"] == "rejected"
        rejected_terminal = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-receipt", "quality_status": "accepted", "note": "تلاش برای بازگشایی"},
        )
        assert rejected_terminal.status_code == 409
        final_inventory = client.get("/api/commercial/inventory?company_id=co-receipt").json()[0]
        assert final_inventory["rejected_quantity_milli"] == 400
        assert final_inventory["on_hand_quantity_milli"] == 600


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
            "quotation_id": quotation["id"],
            "award_reason": "تطبیق فنی و هزینه مناسب برای سازمان",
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



def test_purchase_order_item_idempotency_replays_same_item_and_rejects_key_reuse():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-po-item-idem", "supplier_code": "PO-ITEM-IDEM-SUP",
            "name": "تأمین‌کننده آزمون تکرارناپذیری قلم",
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-po-item-idem", "rfq_number": "PO-ITEM-IDEM-RFQ",
            "title": "آزمون ثبت تکرارناپذیر قلم سفارش", "supplier_ids": [supplier["id"]],
        }).json()
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-po-item-idem",
            json={"supplier_id": supplier["id"], "amount_minor": 3000,
                  "currency": "IRR", "delivery_days": 2},
        ).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-po-item-idem", "po_number": "PO-ITEM-IDEM-PO",
            "quotation_id": quotation["id"],
            "award_reason": "تطبیق فنی و زمان تحویل قابل قبول",
        }).json()
        url = f"/api/commercial/purchase-orders/{order['id']}/items"
        headers = {"Idempotency-Key": "po-item-create-idem-0001"}
        payload = {
            "company_id": "co-po-item-idem", "item_number": "1",
            "description": "قلم آزمایشی تکرارناپذیر", "quantity_milli": 1000,
            "unit": "عدد", "unit_price_minor": 3000,
        }

        created = client.post(url, headers=headers, json=payload)
        assert created.status_code == 201, created.text
        replay = client.post(url, headers=headers, json=payload)
        assert replay.status_code == 201, replay.text
        assert replay.json() == created.json()
        assert replay.headers.get("idempotency-replayed") == "true"

        mismatch = client.post(
            url, headers=headers, json={**payload, "quantity_milli": 2000}
        )
        assert mismatch.status_code == 409

        items = client.get(
            f"/api/commercial/purchase-orders/{order['id']}/items?company_id=co-po-item-idem"
        )
        assert items.status_code == 200
        assert len(items.json()["items"]) == 1
        assert items.json()["items_total_minor"] == 3000

        issued = client.post(
            f"/api/commercial/purchase-orders/{order['id']}/issue?company_id=co-po-item-idem"
        )
        assert issued.status_code == 200, issued.text
        replay_after_issue = client.post(url, headers=headers, json=payload)
        assert replay_after_issue.status_code == 201
        assert replay_after_issue.json() == created.json()
        assert replay_after_issue.headers.get("idempotency-replayed") == "true"

        final_items = client.get(
            f"/api/commercial/purchase-orders/{order['id']}/items?company_id=co-po-item-idem"
        )
        assert final_items.status_code == 200
        assert len(final_items.json()["items"]) == 1


def test_rfq_invitee_register_is_company_scoped_and_marks_prior_quotations():
    with TestClient(app) as client:
        invited_a = client.post("/api/commercial/suppliers", json={
            "company_id": "co-invitees", "supplier_code": "INV-A", "name": "دعوت‌شده الف"
        }).json()
        invited_b = client.post("/api/commercial/suppliers", json={
            "company_id": "co-invitees", "supplier_code": "INV-B", "name": "دعوت‌شده ب"
        }).json()
        unrelated = client.post("/api/commercial/suppliers", json={
            "company_id": "other-invitees", "supplier_code": "OTHER", "name": "تأمین‌کننده شرکت دیگر"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-invitees", "rfq_number": "INV-RFQ",
            "title": "استعلام برای فهرست دعوت‌شدگان",
            "supplier_ids": [invited_a["id"], invited_b["id"]],
        }).json()

        quote = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-invitees",
            json={
                "supplier_id": invited_a["id"], "amount_minor": 125000,
                "currency": "IRR", "delivery_days": 5,
            },
        )
        assert quote.status_code == 201

        response = client.get(
            f"/api/commercial/rfqs/{rfq['id']}/invitees?company_id=co-invitees"
        )
        assert response.status_code == 200
        rows = response.json()
        assert {row["supplier_id"] for row in rows} == {invited_a["id"], invited_b["id"]}
        by_id = {row["supplier_id"]: row for row in rows}
        assert by_id[invited_a["id"]]["quotation_status"] == "submitted"
        assert by_id[invited_b["id"]]["quotation_status"] is None
        assert unrelated["id"] not in by_id

        wrong_company = client.get(
            f"/api/commercial/rfqs/{rfq['id']}/invitees?company_id=other-invitees"
        )
        assert wrong_company.status_code == 404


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


def test_rfq_response_deadline_is_inclusive_and_blocks_late_quotations():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-deadline", "supplier_code": "DEADLINE-SUP",
            "name": "تأمین‌کننده مهلت‌دار",
        }).json()
        today = date.today()
        today_rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-deadline", "rfq_number": "TODAY-RFQ",
            "title": "استعلام با مهلت امروز",
            "response_due_date": today.isoformat(),
            "supplier_ids": [supplier["id"]],
        })
        assert today_rfq.status_code == 201
        assert today_rfq.json()["deadline_state"] == "due_today"
        assert today_rfq.json()["accepts_quotations"] is True
        on_time = client.post(
            f"/api/commercial/rfqs/{today_rfq.json()['id']}/quotations?company_id=co-deadline",
            json={"supplier_id": supplier["id"], "amount_minor": 1200,
                  "currency": "IRR", "delivery_days": 2},
        )
        assert on_time.status_code == 201

        expired_rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-deadline", "rfq_number": "EXPIRED-RFQ",
            "title": "استعلام مهلت‌گذشته", "supplier_ids": [supplier["id"]],
        })
        assert expired_rfq.status_code == 201
        expired_id = expired_rfq.json()["id"]
        yesterday = (today - timedelta(days=1)).isoformat()
        with connect() as db:
            db.execute(
                "UPDATE rfqs SET response_due_date=? WHERE id=?",
                (yesterday, expired_id),
            )

        listed = client.get("/api/commercial/rfqs?company_id=co-deadline")
        assert listed.status_code == 200
        expired_row = next(row for row in listed.json() if row["id"] == expired_id)
        assert expired_row["deadline_state"] == "expired"
        assert expired_row["accepts_quotations"] is False

        late = client.post(
            f"/api/commercial/rfqs/{expired_id}/quotations?company_id=co-deadline",
            json={"supplier_id": supplier["id"], "amount_minor": 1300,
                  "currency": "IRR", "delivery_days": 3},
        )
        assert late.status_code == 409
        assert "مهلت دریافت پیشنهاد" in late.json()["detail"]

        invalid_past = client.post("/api/commercial/rfqs", json={
            "company_id": "co-deadline", "rfq_number": "PAST-RFQ",
            "title": "استعلام با تاریخ گذشته",
            "response_due_date": yesterday,
            "supplier_ids": [supplier["id"]],
        })
        assert invalid_past.status_code == 422


def test_rfqs_without_deadline_remain_open_for_quotations():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-no-deadline", "supplier_code": "NO-DEADLINE-SUP",
            "name": "تأمین‌کننده بدون مهلت",
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-no-deadline", "rfq_number": "NO-DEADLINE-RFQ",
            "title": "استعلام بدون مهلت", "supplier_ids": [supplier["id"]],
        })
        assert rfq.status_code == 201
        assert rfq.json()["deadline_state"] == "not_set"
        assert rfq.json()["accepts_quotations"] is True


def test_stock_catalog_uom_conversion_flows_into_purchase_and_inventory_balances():
    with TestClient(app) as client:
        company = "co-stock-catalog"
        pcs = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count"
        })
        box = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "BOX", "name": "جعبه", "dimension": "count"
        })
        kg = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "KG", "name": "کیلوگرم", "dimension": "mass"
        })
        assert pcs.status_code == box.status_code == kg.status_code == 201

        product = client.post("/api/commercial/stock-items", json={
            "company_id": company, "sku": "SKU-001", "name": "پیچ صنعتی",
            "description": "پیچ فولادی", "category": "اتصالات", "base_unit_id": pcs.json()["id"]
        })
        assert product.status_code == 201, product.text
        product_id = product.json()["id"]
        assert product.json()["base_unit_code"] == "PCS"
        duplicate = client.post("/api/commercial/stock-items", json={
            "company_id": company, "sku": "SKU-001", "name": "کالای تکراری",
            "base_unit_id": pcs.json()["id"]
        })
        assert duplicate.status_code == 409

        base_units = client.get(
            f"/api/commercial/stock-items/{product_id}/units?company_id={company}"
        )
        assert base_units.status_code == 200
        assert len(base_units.json()) == 1
        assert base_units.json()[0]["is_base"] == 1
        assert base_units.json()[0]["to_base_numerator"] == 1
        assert base_units.json()[0]["to_base_denominator"] == 1

        box_conversion = client.post(
            f"/api/commercial/stock-items/{product_id}/units",
            json={"company_id": company, "unit_id": box.json()["id"],
                  "to_base_numerator": 12, "to_base_denominator": 1},
        )
        assert box_conversion.status_code == 201, box_conversion.text
        assert box_conversion.json()["unit_code"] == "BOX"
        mismatch = client.post(
            f"/api/commercial/stock-items/{product_id}/units",
            json={"company_id": company, "unit_id": kg.json()["id"],
                  "to_base_numerator": 1, "to_base_denominator": 1},
        )
        assert mismatch.status_code == 422
        other_company_unit = client.post("/api/commercial/stock-units", json={
            "company_id": "co-other-stock", "code": "PCS", "name": "عدد", "dimension": "count"
        }).json()
        foreign_company_item = client.post("/api/commercial/stock-items", json={
            "company_id": "co-other-stock", "sku": "FOREIGN-1", "name": "کالای دیگر",
            "base_unit_id": pcs.json()["id"]
        })
        assert foreign_company_item.status_code == 404
        assert other_company_unit["company_id"] == "co-other-stock"

        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": company, "supplier_code": "SUP-1", "name": "تأمین‌کننده"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": company, "rfq_number": "RFQ-STOCK-1", "title": "خرید پیچ",
            "supplier_ids": [supplier["id"]]
        }).json()
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id={company}",
            json={"supplier_id": supplier["id"], "amount_minor": 1000,
                  "currency": "IRR", "delivery_days": 5},
        ).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": company, "po_number": "PO-STOCK-1", "quotation_id": quotation["id"],
            "award_reason": "تطبیق فنی با موجودی و قیمت مناسب",
        }).json()
        line = client.post(f"/api/commercial/purchase-orders/{order['id']}/items", json={
            "company_id": company, "item_number": "10", "quantity_milli": 2000,
            "unit_price_minor": 500, "stock_item_id": product_id,
            "stock_item_unit_id": box_conversion.json()["id"]
        })
        assert line.status_code == 201, line.text
        assert line.json()["description"] == "پیچ صنعتی"
        assert line.json()["unit"] == "BOX"
        assert line.json()["stock_item_id"] == product_id
        assert line.json()["line_total_minor"] == 1000

        warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "MAIN", "name": "انبار اصلی"
        }).json()
        assert client.post(
            f"/api/commercial/purchase-orders/{order['id']}/issue?company_id={company}"
        ).status_code == 200
        receipt_payload = {
            "company_id": company,
            "warehouse_id": warehouse["id"],
            "receipt_number": "GRN-STOCK-1",
            "amount_minor": 750,
            "notes": "رسید آزمایشی",
            "items": [{"order_item_id": line.json()["id"], "quantity_milli": 1500}],
        }
        receipt_headers = {"Idempotency-Key": "purchase-receipt-stock-2026-01"}
        receipt_url = f"/api/commercial/purchase-orders/{order['id']}/receipts"
        receipt = client.post(receipt_url, headers=receipt_headers, json=receipt_payload)
        assert receipt.status_code == 201, receipt.text
        replayed_receipt = client.post(receipt_url, headers=receipt_headers, json=receipt_payload)
        assert replayed_receipt.status_code == 201, replayed_receipt.text
        assert replayed_receipt.headers["idempotency-replayed"] == "true"
        assert replayed_receipt.json() == receipt.json()
        mismatch_receipt = client.post(
            receipt_url,
            headers=receipt_headers,
            json={**receipt_payload, "notes": "شرح متفاوت"},
        )
        assert mismatch_receipt.status_code == 409
        receipt_register = client.get(
            f"/api/commercial/purchase-orders/{order['id']}/receipts?company_id={company}"
        )
        assert receipt_register.status_code == 200
        assert sum(item["receipt_number"] == "GRN-STOCK-1" for item in receipt_register.json()) == 1
        receipt_item_id = receipt.json()["items"][0]["id"]
        quality = client.patch(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/items/{receipt_item_id}/quality",
            json={"company_id": company, "quality_status": "accepted", "note": "کنترل اولیه تأیید شد"},
        )
        assert quality.status_code == 200, quality.text
        return_payload = {
            "company_id": company,
            "return_number": "RET-STOCK-1",
            "amount_minor": 125,
            "reason": "مرجوعی نمونه",
            "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 250}],
        }
        return_headers = {"Idempotency-Key": "supplier-return-stock-2026-01"}
        returned = client.post(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=return_headers,
            json=return_payload,
        )
        assert returned.status_code == 201, returned.text
        replayed_return = client.post(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=return_headers,
            json=return_payload,
        )
        assert replayed_return.status_code == 201, replayed_return.text
        assert replayed_return.headers["idempotency-replayed"] == "true"
        assert replayed_return.json() == returned.json()
        mismatch_return = client.post(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=return_headers,
            json={**return_payload, "reason": "شرح متفاوت"},
        )
        assert mismatch_return.status_code == 409
        with connect() as db:
            saved_return_count = db.execute(
                "SELECT COUNT(*) AS total FROM purchase_order_returns WHERE return_number=?",
                ("RET-STOCK-1",),
            ).fetchone()["total"]
        assert saved_return_count == 1

        inventory = client.get(f"/api/commercial/inventory?company_id={company}")
        assert inventory.status_code == 200
        assert len(inventory.json()) == 1
        stock = inventory.json()[0]
        assert stock["stock_item_id"] == product_id
        assert stock["item_number"] == "SKU-001"
        assert stock["unit"] == "PCS"
        assert stock["received_quantity_milli"] == 18000
        assert stock["returned_quantity_milli"] == 3000
        assert stock["on_hand_quantity_milli"] == 15000

        destination = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "BRANCH", "name": "انبار شعبه"
        })
        assert destination.status_code == 201, destination.text
        foreign_warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": "co-transfer-other", "warehouse_code": "OTHER", "name": "انبار شرکت دیگر"
        }).json()
        transfer_payload = {
            "company_id": company, "transfer_number": "TR-STOCK-1",
            "source_warehouse_id": warehouse["id"],
            "destination_warehouse_id": destination.json()["id"],
            "notes": "انتقال آزمایشی", "items": [{"stock_item_id": product_id, "quantity_milli": 4000}],
        }
        same_warehouse = client.post("/api/commercial/stock-transfers", json={
            **transfer_payload, "destination_warehouse_id": warehouse["id"]
        })
        assert same_warehouse.status_code == 422
        foreign_target = client.post("/api/commercial/stock-transfers", json={
            **transfer_payload, "destination_warehouse_id": foreign_warehouse["id"]
        })
        assert foreign_target.status_code == 404
        duplicate_lines = client.post("/api/commercial/stock-transfers", json={
            **transfer_payload, "items": [
                {"stock_item_id": product_id, "quantity_milli": 1000},
                {"stock_item_id": product_id, "quantity_milli": 1000},
            ]
        })
        assert duplicate_lines.status_code == 422
        overdraw = client.post("/api/commercial/stock-transfers", json={
            **transfer_payload, "transfer_number": "TR-OVER", "items": [{"stock_item_id": product_id, "quantity_milli": 16000}]
        })
        assert overdraw.status_code == 409

        transfer_key = "stock-transfer-idempotency-2026-01"
        transfer_headers = {"Idempotency-Key": transfer_key}
        invalid_key = client.post(
            "/api/commercial/stock-transfers",
            headers={"Idempotency-Key": "too-short"},
            json={**transfer_payload, "transfer_number": "TR-SHORT-KEY"},
        )
        assert invalid_key.status_code == 422

        transfer = client.post(
            "/api/commercial/stock-transfers",
            headers=transfer_headers,
            json=transfer_payload,
        )
        assert transfer.status_code == 201, transfer.text
        assert transfer.json()["status"] == "posted"
        assert transfer.json()["items"][0]["unit_snapshot"] == "PCS"
        assert transfer.json()["items"][0]["quantity_milli"] == 4000

        replayed_transfer = client.post(
            "/api/commercial/stock-transfers",
            headers=transfer_headers,
            json=transfer_payload,
        )
        assert replayed_transfer.status_code == 201, replayed_transfer.text
        assert replayed_transfer.headers["idempotency-replayed"] == "true"
        assert replayed_transfer.json() == transfer.json()

        mismatched_replay = client.post(
            "/api/commercial/stock-transfers",
            headers=transfer_headers,
            json={**transfer_payload, "notes": "محتوای متفاوت با همان کلید"},
        )
        assert mismatched_replay.status_code == 409
        transfer_list = client.get(f"/api/commercial/stock-transfers?company_id={company}")
        assert transfer_list.status_code == 200
        assert len(transfer_list.json()) == 1
        assert transfer_list.json()[0]["id"] == transfer.json()["id"]

        moved_inventory = client.get(f"/api/commercial/inventory?company_id={company}")
        assert moved_inventory.status_code == 200
        balances = {row["warehouse_id"]: row for row in moved_inventory.json()}
        assert balances[warehouse["id"]]["on_hand_quantity_milli"] == 11000
        assert balances[warehouse["id"]]["transferred_out_quantity_milli"] == 4000
        assert balances[destination.json()["id"]]["on_hand_quantity_milli"] == 4000
        assert balances[destination.json()["id"]]["transferred_in_quantity_milli"] == 4000
        assert balances[warehouse["id"]]["on_hand_quantity_milli"] + balances[destination.json()["id"]]["on_hand_quantity_milli"] == 15000
        # The aggregate endpoint pages only after receipt, return and transfer
        # balances have been merged, preserving the exact full-ledger row set.
        first_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=0"
        )
        second_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=1"
        )
        assert first_page.status_code == second_page.status_code == 200
        assert first_page.headers["x-total-count"] == "2"
        assert first_page.headers["x-page-limit"] == "1"
        assert first_page.headers["x-page-offset"] == "0"
        assert first_page.headers["x-has-more"] == "true"
        assert second_page.headers["x-total-count"] == "2"
        assert second_page.headers["x-has-more"] == "false"
        paged_rows = first_page.json() + second_page.json()
        assert paged_rows == moved_inventory.json()

        empty_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=2"
        )
        assert empty_page.status_code == 200
        assert empty_page.json() == []
        assert empty_page.headers["x-total-count"] == "2"
        assert empty_page.headers["x-has-more"] == "false"

        selected_warehouse = client.get(
            f"/api/commercial/inventory?company_id={company}&warehouse_id={warehouse['id']}&limit=1"
        )
        assert selected_warehouse.status_code == 200
        assert selected_warehouse.headers["x-total-count"] == "1"
        assert selected_warehouse.headers["x-has-more"] == "false"
        assert selected_warehouse.json()[0]["warehouse_id"] == warehouse["id"]

        assert client.get(
            f"/api/commercial/inventory?company_id={company}&limit=0"
        ).status_code == 422
        assert client.get(
            f"/api/commercial/inventory?company_id={company}&offset=-1"
        ).status_code == 422
        assert client.get(
            f"/api/commercial/inventory?company_id={company}&offset=1000001"
        ).status_code == 422
        no_stock = client.get(
            "/api/commercial/inventory?company_id=empty-inventory-company&limit=1"
        )
        assert no_stock.status_code == 200
        assert no_stock.json() == []
        assert no_stock.headers["x-total-count"] == "0"
        assert no_stock.headers["x-has-more"] == "false"

        late_return = client.post(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/returns",
            json={"company_id": company, "return_number": "RET-AFTER-TRANSFER", "amount_minor": 500,
                  "reason": "آزمون منع مرجوعی بیش از موجودی در انبار", "items": [{"receipt_item_id": receipt_item_id, "quantity_milli": 1000}]},
        )
        assert late_return.status_code == 409
        late_quarantine = client.patch(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt.json()['receipt']['id']}/items/{receipt_item_id}/quality",
            json={"company_id": company, "quality_status": "quarantined", "note": "آزمون پس از انتقال"},
        )
        assert late_quarantine.status_code == 409

        with connect() as db:
            db.execute("SAVEPOINT raw_quality_reclassification")
            with pytest.raises(sqlite3.IntegrityError, match="accepted stock cannot be reclassified"):
                db.execute(
                    """UPDATE purchase_order_receipt_items
                       SET quality_status='quarantined',quality_note='raw SQL guard',
                           quality_inspected_by='test',quality_inspected_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (receipt_item_id,),
                )
            db.execute("ROLLBACK TO raw_quality_reclassification")
            db.execute("RELEASE raw_quality_reclassification")
            db.execute("SAVEPOINT overdraw_transfer")
            raw_transfer = db.execute(
                """INSERT INTO stock_transfers(
                       company_id,transfer_number,source_warehouse_id,destination_warehouse_id,status
                   ) VALUES(?,?,?,?, 'posted') RETURNING id""",
                (company,"TR-RAW-OVER",warehouse["id"],destination.json()["id"]),
            ).fetchone()["id"]
            with pytest.raises(sqlite3.IntegrityError, match="insufficient available stock"):
                db.execute(
                    """INSERT INTO stock_transfer_items(
                           company_id,transfer_id,stock_item_id,sku_snapshot,name_snapshot,unit_snapshot,quantity_milli
                       ) VALUES(?,?,?,?,?,?,?)""",
                    (company,raw_transfer,product_id,"SKU-001","پیچ صنعتی","PCS",11001),
                )
            db.execute("ROLLBACK TO overdraw_transfer")
            db.execute("RELEASE overdraw_transfer")
            with pytest.raises(sqlite3.IntegrityError, match="posted stock transfers are immutable"):
                db.execute("UPDATE stock_transfers SET notes='tampered' WHERE transfer_number='TR-STOCK-1'")
            with pytest.raises(sqlite3.IntegrityError, match="posted stock transfer items are immutable"):
                db.execute("UPDATE stock_transfer_items SET quantity_milli=1 WHERE transfer_id=?", (transfer.json()["id"],))


def test_catalog_linked_purchase_order_item_rejects_inactive_item_or_unpaired_uom():
    with TestClient(app) as client:
        company = "co-stock-inactive"
        unit = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count"
        }).json()
        product = client.post("/api/commercial/stock-items", json={
            "company_id": company, "sku": "SKU-INACTIVE", "name": "کالای غیرفعال",
            "base_unit_id": unit["id"]
        }).json()
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": company, "supplier_code": "SUP", "name": "تأمین‌کننده"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": company, "rfq_number": "RFQ-INACTIVE", "title": "استعلام",
            "supplier_ids": [supplier["id"]]
        }).json()
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id={company}",
            json={"supplier_id": supplier["id"], "amount_minor": 100,
                  "currency": "IRR", "delivery_days": 1},
        ).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": company, "po_number": "PO-INACTIVE", "quotation_id": quotation["id"],
            "award_reason": "پیشنهاد برای بررسی وضعیت تأمین‌کننده غیرفعال",
        }).json()
        unit_link = client.get(
            f"/api/commercial/stock-items/{product['id']}/units?company_id={company}"
        ).json()[0]
        unpaired = client.post(f"/api/commercial/purchase-orders/{order['id']}/items", json={
            "company_id": company, "item_number": "1", "stock_item_unit_id": unit_link["id"],
            "quantity_milli": 1000, "unit_price_minor": 100,
        })
        assert unpaired.status_code == 422
        inactive = client.patch(f"/api/commercial/stock-items/{product['id']}", json={
            "company_id": company, "is_active": False
        })
        assert inactive.status_code == 200
        blocked = client.post(f"/api/commercial/purchase-orders/{order['id']}/items", json={
            "company_id": company, "item_number": "2", "stock_item_id": product["id"],
            "stock_item_unit_id": unit_link["id"], "quantity_milli": 1000,
            "unit_price_minor": 100,
        })
        assert blocked.status_code == 409

        source = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "SRC", "name": "مبدأ"
        }).json()
        destination = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "DST", "name": "مقصد"
        }).json()
        with connect() as db:
            transfer_id = db.execute(
                """INSERT INTO stock_transfers(
                       company_id,transfer_number,source_warehouse_id,destination_warehouse_id,status
                   ) VALUES(?,?,?,?, 'posted') RETURNING id""",
                (company,"TR-INACTIVE",source["id"],destination["id"]),
            ).fetchone()["id"]
            with pytest.raises(sqlite3.IntegrityError, match="transfer item/company/catalog mismatch"):
                db.execute(
                    """INSERT INTO stock_transfer_items(
                           company_id,transfer_id,stock_item_id,sku_snapshot,name_snapshot,unit_snapshot,quantity_milli
                       ) VALUES(?,?,?,?,?,?,?)""",
                    (company,transfer_id,product["id"],product["sku"],product["name"],"PCS",1000),
                )


def test_database_trigger_blocks_supplier_return_until_quality_disposition():
    with TestClient(app) as client:
        warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": "co-quality-guard", "warehouse_code": "MAIN", "name": "انبار اصلی"
        }).json()
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-quality-guard", "supplier_code": "SUP", "name": "تأمین‌کننده"
        }).json()
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-quality-guard", "rfq_number": "RFQ", "title": "کالا",
            "supplier_ids": [supplier["id"]],
        }).json()
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq['id']}/quotations?company_id=co-quality-guard",
            json={"supplier_id": supplier["id"], "amount_minor": 1000,
                  "currency": "IRR", "delivery_days": 1},
        ).json()
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-quality-guard", "po_number": "PO", "quotation_id": quotation["id"],
            "award_reason": "تأیید کیفیت و زمان تحویل مناسب",
        }).json()
        item = client.post(f"/api/commercial/purchase-orders/{order['id']}/items", json={
            "company_id": "co-quality-guard", "item_number": "1", "description": "قلم",
            "quantity_milli": 1000, "unit": "عدد", "unit_price_minor": 1000,
        }).json()
        assert client.post(
            f"/api/commercial/purchase-orders/{order['id']}/issue?company_id=co-quality-guard"
        ).status_code == 200
        receipt = client.post(f"/api/commercial/purchase-orders/{order['id']}/receipts", json={
            "company_id": "co-quality-guard", "warehouse_id": warehouse["id"],
            "receipt_number": "GRN", "amount_minor": 1000,
            "items": [{"order_item_id": item["id"], "quantity_milli": 1000}],
        }).json()
        receipt_item_id = receipt["items"][0]["id"]
        receipt_id = receipt["receipt"]["id"]

        with connect() as db:
            return_header = db.execute(
                """INSERT INTO purchase_order_returns(
                       order_id,receipt_id,return_number,amount_minor,reason
                   ) VALUES(?,?,?,?,?)""",
                (order["id"], receipt_id, "RAW-PENDING", 100, "trigger test"),
            )
            with pytest.raises(sqlite3.IntegrityError, match="quality disposition"):
                db.execute(
                    """INSERT INTO purchase_order_return_items(
                           order_id,return_id,receipt_item_id,quantity_milli,amount_minor
                       ) VALUES(?,?,?,?,?)""",
                    (order["id"], return_header.lastrowid, receipt_item_id, 100, 100),
                )
            db.execute("DELETE FROM purchase_order_returns WHERE id=?", (return_header.lastrowid,))

        accepted = client.patch(
            f"/api/commercial/purchase-orders/{order['id']}/receipts/{receipt_id}/items/{receipt_item_id}/quality",
            json={"company_id": "co-quality-guard", "quality_status": "accepted", "note": "تأیید شد"},
        )
        assert accepted.status_code == 200


def test_commercial_catalog_pagination_for_suppliers_rfqs_and_purchase_orders():
    company = "co-catalog-pages"
    with TestClient(app) as client:
        supplier_ids = []
        rfq_ids = []
        order_ids = []
        for index in range(5):
            supplier = client.post("/api/commercial/suppliers", json={
                "company_id": company,
                "supplier_code": f"CAT-SUP-{index:02d}",
                "name": f"Catalog supplier {index:02d}",
            })
            assert supplier.status_code == 201, supplier.text
            supplier_id = supplier.json()["id"]
            supplier_ids.append(supplier_id)

            rfq = client.post("/api/commercial/rfqs", json={
                "company_id": company,
                "rfq_number": f"CAT-RFQ-{index:02d}",
                "title": f"Catalog RFQ {index:02d}",
                "supplier_ids": [supplier_id],
            })
            assert rfq.status_code == 201, rfq.text
            rfq_id = rfq.json()["id"]
            rfq_ids.append(rfq_id)

            quotation = client.post(
                f"/api/commercial/rfqs/{rfq_id}/quotations?company_id={company}",
                json={
                    "supplier_id": supplier_id,
                    "amount_minor": 1000 + index,
                    "currency": "IRR",
                    "delivery_days": 5 + index,
                },
            )
            assert quotation.status_code == 201, quotation.text
            order = client.post("/api/commercial/purchase-orders", json={
                "company_id": company,
                "po_number": f"CAT-PO-{index:02d}",
                "quotation_id": quotation.json()["id"],
                "award_reason": "تطبیق مشخصات فنی و شرایط تحویل",
            })
            assert order.status_code == 201, order.text
            order_ids.append(order.json()["id"])

        supplier_page = client.get(
            f"/api/commercial/suppliers?company_id={company}&limit=2&offset=2"
        )
        assert supplier_page.status_code == 200, supplier_page.text
        assert supplier_page.headers["x-total-count"] == "5"
        assert supplier_page.headers["x-page-limit"] == "2"
        assert supplier_page.headers["x-page-offset"] == "2"
        assert supplier_page.headers["x-has-more"] == "true"
        assert [row["id"] for row in supplier_page.json()] == sorted(supplier_ids)[2:4]

        rfq_page = client.get(
            f"/api/commercial/rfqs?company_id={company}&limit=2&offset=2"
        )
        assert rfq_page.status_code == 200, rfq_page.text
        assert rfq_page.headers["x-total-count"] == "5"
        assert rfq_page.headers["x-has-more"] == "true"
        assert [row["id"] for row in rfq_page.json()] == sorted(rfq_ids, reverse=True)[2:4]

        order_page = client.get(
            f"/api/commercial/purchase-orders?company_id={company}&limit=2&offset=2"
        )
        assert order_page.status_code == 200, order_page.text
        assert order_page.headers["x-total-count"] == "5"
        assert order_page.headers["x-has-more"] == "true"
        assert [row["id"] for row in order_page.json()] == sorted(order_ids, reverse=True)[2:4]

        for path in ("suppliers", "rfqs", "purchase-orders"):
            assert client.get(
                f"/api/commercial/{path}?company_id={company}&limit=0"
            ).status_code == 422
            assert client.get(
                f"/api/commercial/{path}?company_id={company}&offset=-1"
            ).status_code == 422
            assert client.get(
                f"/api/commercial/{path}?company_id=other-company&limit=2"
            ).json() == []


def test_stock_item_catalog_pagination_filters_inactive_rows_and_scopes_company():
    company = "co-stock-item-pages"
    with TestClient(app) as client:
        unit = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count"
        })
        assert unit.status_code == 201, unit.text

        created = []
        for index in range(5):
            item = client.post("/api/commercial/stock-items", json={
                "company_id": company,
                "sku": f"PAGE-SKU-{index:03d}",
                "name": f"کالای صفحه {index:03d}",
                "base_unit_id": unit.json()["id"],
            })
            assert item.status_code == 201, item.text
            created.append(item.json())

        inactive = client.patch(
            f"/api/commercial/stock-items/{created[1]['id']}",
            json={"company_id": company, "is_active": False},
        )
        assert inactive.status_code == 200, inactive.text

        first = client.get(
            f"/api/commercial/stock-items?company_id={company}&limit=2&offset=0"
        )
        assert first.status_code == 200, first.text
        assert first.headers["x-total-count"] == "4"
        assert first.headers["x-page-limit"] == "2"
        assert first.headers["x-page-offset"] == "0"
        assert first.headers["x-has-more"] == "true"
        assert [row["sku"] for row in first.json()] == ["PAGE-SKU-000", "PAGE-SKU-002"]

        second = client.get(
            f"/api/commercial/stock-items?company_id={company}&limit=2&offset=2"
        )
        assert second.status_code == 200, second.text
        assert second.headers["x-total-count"] == "4"
        assert second.headers["x-has-more"] == "false"
        assert [row["sku"] for row in second.json()] == ["PAGE-SKU-003", "PAGE-SKU-004"]

        include_inactive = client.get(
            f"/api/commercial/stock-items?company_id={company}&active_only=false&limit=1&offset=4"
        )
        assert include_inactive.status_code == 200, include_inactive.text
        assert include_inactive.headers["x-total-count"] == "5"
        assert include_inactive.headers["x-has-more"] == "false"
        assert include_inactive.json()[0]["id"] == created[4]["id"]

        for params in ("limit=0", "limit=1001", "offset=-1", "offset=1000001"):
            invalid = client.get(f"/api/commercial/stock-items?company_id={company}&{params}")
            assert invalid.status_code == 422, (params, invalid.text)

        foreign = client.get(
            "/api/commercial/stock-items?company_id=another-stock-company&limit=1"
        )
        assert foreign.status_code == 200
        assert foreign.json() == []
        assert foreign.headers["x-total-count"] == "0"
        assert foreign.headers["x-has-more"] == "false"


def test_supplier_creation_idempotency_replays_original_result_and_rejects_changed_payload():
    with TestClient(app) as client:
        payload = {
            "company_id": "co-supplier-idem",
            "supplier_code": "SUP-IDEM-001",
            "name": "تأمین‌کننده آزمون تکرارپذیری",
            "contact_name": "واحد فروش",
            "email": "sales@example.test",
            "phone": "02100000000",
        }
        headers = {"Idempotency-Key": "supplier-create-idempotency-0001"}
        created = client.post("/api/commercial/suppliers", headers=headers, json=payload)
        assert created.status_code == 201, created.text

        replayed = client.post("/api/commercial/suppliers", headers=headers, json=payload)
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == created.json()

        mismatch = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={**payload, "name": "نام تغییر یافته"},
        )
        assert mismatch.status_code == 409, mismatch.text

        changed = client.patch(
            f"/api/commercial/suppliers/{created.json()['id']}",
            json={"company_id": payload["company_id"], "status": "inactive"},
        )
        assert changed.status_code == 200, changed.text
        replay_after_change = client.post(
            "/api/commercial/suppliers", headers=headers, json=payload
        )
        assert replay_after_change.status_code == 201, replay_after_change.text
        assert replay_after_change.headers.get("idempotency-replayed") == "true"
        assert replay_after_change.json() == created.json()

        with connect() as db:
            supplier_count = db.execute(
                "SELECT COUNT(*) AS total FROM suppliers WHERE company_id=?",
                (payload["company_id"],),
            ).fetchone()["total"]
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='supplier.created'",
                (payload["company_id"],),
            ).fetchone()["total"]
        assert supplier_count == 1
        assert audit_count == 1


def test_rfq_award_reason_is_required_and_award_ledger_is_append_only():
    with TestClient(app) as client:
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": "co-award-ledger", "supplier_code": "AWARD-SUP-1",
            "name": "تأمین‌کننده تصمیم‌نامه"
        })
        assert supplier.status_code == 201
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": "co-award-ledger", "rfq_number": "RFQ-AWARD-LEDGER",
            "title": "آزمون ثبت دلیل انتخاب", "supplier_ids": [supplier.json()["id"]]
        })
        assert rfq.status_code == 201
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id=co-award-ledger",
            json={"supplier_id": supplier.json()["id"], "amount_minor": 12000,
                  "currency": "IRR", "delivery_days": 2},
        )
        assert quotation.status_code == 201
        invalid = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-award-ledger", "po_number": "PO-AWARD-INVALID",
            "quotation_id": quotation.json()["id"], "award_reason": " کوتاه "
        })
        assert invalid.status_code == 422
        missing = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-award-ledger", "po_number": "PO-AWARD-MISSING",
            "quotation_id": quotation.json()["id"]
        })
        assert missing.status_code == 422
        created = client.post("/api/commercial/purchase-orders", json={
            "company_id": "co-award-ledger", "po_number": "PO-AWARD-VALID",
            "quotation_id": quotation.json()["id"],
            "award_reason": "تطبیق مشخصات فنی و زمان تحویل مناسب"
        })
        assert created.status_code == 201, created.text
        with connect() as db:
            rows = db.execute(
                "SELECT * FROM rfq_award_decisions WHERE company_id=?",
                ("co-award-ledger",),
            ).fetchall()
            assert len(rows) == 1
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("UPDATE rfq_award_decisions SET award_reason='تغییر غیرمجاز' WHERE id=?", (rows[0]["id"],))
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("DELETE FROM rfq_award_decisions WHERE id=?", (rows[0]["id"],))


def test_supplier_update_and_rfq_close_cancel_are_idempotent():
    with TestClient(app) as client:
        company = "co-commercial-state-idempotency"
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": company,
            "supplier_code": "STATE-SUP-109",
            "name": "تأمین‌کننده آزمون گردش وضعیت",
        })
        assert supplier.status_code == 201, supplier.text
        supplier_id = supplier.json()["id"]
        supplier_url = f"/api/commercial/suppliers/{supplier_id}"
        supplier_payload = {"company_id": company, "phone": "021-11111111"}
        supplier_headers = {"Idempotency-Key": "commercial-supplier-update-109"}

        updated = client.patch(supplier_url, headers=supplier_headers, json=supplier_payload)
        assert updated.status_code == 200, updated.text
        assert updated.json()["phone"] == "021-11111111"
        replay = client.patch(supplier_url, headers=supplier_headers, json=supplier_payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == updated.json()

        noop_headers = {"Idempotency-Key": "commercial-supplier-noop-109"}
        noop_first = client.patch(supplier_url, headers=noop_headers, json=supplier_payload)
        assert noop_first.status_code == 200, noop_first.text
        noop_replay = client.patch(supplier_url, headers=noop_headers, json=supplier_payload)
        assert noop_replay.status_code == 200, noop_replay.text
        assert noop_replay.headers.get("idempotency-replayed") == "true"
        assert noop_replay.json() == noop_first.json()

        mismatch = client.patch(
            supplier_url, headers=supplier_headers,
            json={"company_id": company, "phone": "021-22222222"},
        )
        assert mismatch.status_code == 409, mismatch.text

        # A later profile/status operation must not alter the committed response
        # returned for a lost-response retry of the first update.
        deactivated = client.patch(
            supplier_url,
            json={"company_id": company, "status": "inactive"},
        )
        assert deactivated.status_code == 200, deactivated.text
        late_replay = client.patch(supplier_url, headers=supplier_headers, json=supplier_payload)
        assert late_replay.status_code == 200, late_replay.text
        assert late_replay.headers.get("idempotency-replayed") == "true"
        assert late_replay.json()["phone"] == "021-11111111"
        assert late_replay.json()["status"] == "active"
        current_supplier = client.get(f"/api/commercial/suppliers?company_id={company}")
        assert current_supplier.status_code == 200
        assert current_supplier.json()[0]["status"] == "inactive"

        rfq_supplier = client.post("/api/commercial/suppliers", json={
            "company_id": company,
            "supplier_code": "STATE-RFQ-SUP-109",
            "name": "تأمین‌کننده فعال برای استعلام",
        })
        assert rfq_supplier.status_code == 201, rfq_supplier.text
        rfq_supplier_id = rfq_supplier.json()["id"]
        first_rfq = client.post("/api/commercial/rfqs", json={
            "company_id": company, "rfq_number": "STATE-109-CLOSE",
            "title": "استعلام برای بستن تکرارپذیر", "supplier_ids": [rfq_supplier_id],
        })
        assert first_rfq.status_code == 201, first_rfq.text
        first_id = first_rfq.json()["id"]
        close_url = f"/api/commercial/rfqs/{first_id}/close?company_id={company}"
        close_headers = {"Idempotency-Key": "commercial-rfq-close-2026-109"}
        closed = client.post(close_url, headers=close_headers)
        assert closed.status_code == 200, closed.text
        closed_replay = client.post(close_url, headers=close_headers)
        assert closed_replay.status_code == 200, closed_replay.text
        assert closed_replay.headers.get("idempotency-replayed") == "true"
        assert closed_replay.json() == closed.json()

        second_rfq = client.post("/api/commercial/rfqs", json={
            "company_id": company, "rfq_number": "STATE-109-CANCEL",
            "title": "استعلام برای لغو تکرارپذیر", "supplier_ids": [rfq_supplier_id],
        })
        assert second_rfq.status_code == 201, second_rfq.text
        second_id = second_rfq.json()["id"]
        # The key is scoped to the operation and company; changing the RFQ resource
        # under the same key is a payload conflict rather than a second mutation.
        cross_resource = client.post(
            f"/api/commercial/rfqs/{second_id}/close?company_id={company}",
            headers=close_headers,
        )
        assert cross_resource.status_code == 409, cross_resource.text

        cancel_url = f"/api/commercial/rfqs/{second_id}/cancel?company_id={company}"
        cancel_headers = {"Idempotency-Key": "commercial-rfq-cancel-2026-109"}
        cancelled = client.post(cancel_url, headers=cancel_headers)
        assert cancelled.status_code == 200, cancelled.text
        cancelled_replay = client.post(cancel_url, headers=cancel_headers)
        assert cancelled_replay.status_code == 200, cancelled_replay.text
        assert cancelled_replay.headers.get("idempotency-replayed") == "true"
        assert cancelled_replay.json() == cancelled.json()

        with connect() as db:
            supplier_updates = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='supplier' AND entity_id=? AND action='supplier.updated'",
                (company, str(supplier_id)),
            ).fetchone()["total"]
            supplier_status = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='supplier' AND entity_id=? AND action='supplier.status_changed'",
                (company, str(supplier_id)),
            ).fetchone()["total"]
            close_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='rfq.closed'",
                (company,),
            ).fetchone()["total"]
            cancel_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='rfq.cancelled'",
                (company,),
            ).fetchone()["total"]
        assert supplier_updates == 1
        assert supplier_status == 1
        assert close_audits == 1
        assert cancel_audits == 1


def test_receipt_quality_idempotency_replays_after_following_disposition_and_concurrent_retry():
    with TestClient(app) as client:
        company = "co-quality-idempotency-109"
        warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "MAIN-109",
            "name": "انبار آزمون کیفیت", "is_default": True,
        })
        assert warehouse.status_code == 201, warehouse.text
        supplier = client.post("/api/commercial/suppliers", json={
            "company_id": company, "supplier_code": "QUALITY-SUP-109",
            "name": "تأمین‌کننده آزمون کیفیت",
        })
        assert supplier.status_code == 201, supplier.text
        supplier_id = supplier.json()["id"]
        rfq = client.post("/api/commercial/rfqs", json={
            "company_id": company, "rfq_number": "QUALITY-RFQ-109",
            "title": "استعلام کالای نیازمند بازرسی", "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201, rfq.text
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            json={"supplier_id": supplier_id, "amount_minor": 1000,
                  "currency": "IRR", "delivery_days": 3},
        )
        assert quotation.status_code == 201, quotation.text
        order = client.post("/api/commercial/purchase-orders", json={
            "company_id": company, "po_number": "QUALITY-PO-109",
            "quotation_id": quotation.json()["id"],
            "award_reason": "تطبیق کیفیت و زمان تحویل با نیاز عملیاتی",
        })
        assert order.status_code == 201, order.text
        order_id = order.json()["id"]
        item = client.post(f"/api/commercial/purchase-orders/{order_id}/items", json={
            "company_id": company, "item_number": "1", "description": "قلم کنترل کیفیت",
            "quantity_milli": 1000, "unit": "عدد", "unit_price_minor": 1000,
        })
        assert item.status_code == 201, item.text
        issued = client.post(f"/api/commercial/purchase-orders/{order_id}/issue?company_id={company}")
        assert issued.status_code == 200, issued.text
        receipt = client.post(f"/api/commercial/purchase-orders/{order_id}/receipts", json={
            "company_id": company, "warehouse_id": warehouse.json()["id"],
            "receipt_number": "QUALITY-GRN-109", "amount_minor": 1000,
            "items": [{"order_item_id": item.json()["id"], "quantity_milli": 1000}],
        })
        assert receipt.status_code == 201, receipt.text
        receipt_id = receipt.json()["receipt"]["id"]
        receipt_item_id = receipt.json()["items"][0]["id"]
        quality_url = (
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}"
            f"/items/{receipt_item_id}/quality"
        )
        quarantined_payload = {
            "company_id": company, "quality_status": "quarantined",
            "note": "بسته‌بندی نیازمند بررسی تکمیلی",
        }
        quarantine_headers = {"Idempotency-Key": "commercial-quality-quarantine-109"}
        barrier = Barrier(2)

        def quarantine_same_item():
            barrier.wait(timeout=10)
            return client.patch(quality_url, headers=quarantine_headers, json=quarantined_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(quarantine_same_item), executor.submit(quarantine_same_item)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert responses[0].json()["quality_status"] == "quarantined"
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in responses) == 1

        mismatch = client.patch(
            quality_url, headers=quarantine_headers,
            json={"company_id": company, "quality_status": "accepted", "note": "تغییر هدف"},
        )
        assert mismatch.status_code == 409, mismatch.text

        accepted_payload = {
            "company_id": company, "quality_status": "accepted",
            "note": "پس از تکمیل بررسی، مورد تأیید قرار گرفت",
        }
        accepted = client.patch(
            quality_url, headers={"Idempotency-Key": "commercial-quality-accept-109"},
            json=accepted_payload,
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["quality_status"] == "accepted"

        # A late retry of the earlier quarantine command must return its committed
        # response and must not restore quarantine over the current accepted state.
        late_replay = client.patch(quality_url, headers=quarantine_headers, json=quarantined_payload)
        assert late_replay.status_code == 200, late_replay.text
        assert late_replay.headers.get("idempotency-replayed") == "true"
        assert late_replay.json()["quality_status"] == "quarantined"
        receipts = client.get(f"/api/commercial/purchase-orders/{order_id}/receipts?company_id={company}")
        assert receipts.status_code == 200
        assert receipts.json()[0]["items"][0]["quality_status"] == "accepted"

        with connect() as db:
            quality_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND action='purchase_order.receipt_item_quality_updated' "
                "AND entity_id=?",
                (company, str(receipt_item_id)),
            ).fetchone()["total"]
        assert quality_audits == 2




def test_stock_item_unit_conversion_and_warehouse_mutations_are_idempotent():
    with TestClient(app) as client:
        company = "co-inventory-idempotency-110"
        base_unit = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count",
        })
        box_unit = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "BOX", "name": "جعبه", "dimension": "count",
        })
        assert base_unit.status_code == 201, base_unit.text
        assert box_unit.status_code == 201, box_unit.text

        item_payload = {
            "company_id": company, "sku": "IDEM-110-001",
            "name": "کالای قابل ردیابی", "base_unit_id": base_unit.json()["id"],
        }
        create_headers = {"Idempotency-Key": "stock-item-create-inventory-110"}
        barrier = Barrier(2)

        def create_same_item():
            barrier.wait(timeout=10)
            return client.post("/api/commercial/stock-items", headers=create_headers, json=item_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_same_item), executor.submit(create_same_item)]
            create_responses = [future.result(timeout=30) for future in futures]
        assert [response.status_code for response in create_responses] == [201, 201], [
            response.text for response in create_responses
        ]
        assert create_responses[0].json() == create_responses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in create_responses) == 1
        item_id = create_responses[0].json()["id"]

        mismatch = client.post(
            "/api/commercial/stock-items", headers=create_headers,
            json={**item_payload, "name": "نام متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        update_payload = {"company_id": company, "is_active": False}
        update_headers = {"Idempotency-Key": "stock-item-update-deactivate-110"}
        updated = client.patch(
            f"/api/commercial/stock-items/{item_id}", headers=update_headers, json=update_payload
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["is_active"] == 0
        replayed_update = client.patch(
            f"/api/commercial/stock-items/{item_id}", headers=update_headers, json=update_payload
        )
        assert replayed_update.status_code == 200, replayed_update.text
        assert replayed_update.headers.get("idempotency-replayed") == "true"
        assert replayed_update.json() == updated.json()
        changed_again = client.patch(
            f"/api/commercial/stock-items/{item_id}",
            headers={"Idempotency-Key": "stock-item-update-reactivate-110"},
            json={"company_id": company, "is_active": True},
        )
        assert changed_again.status_code == 200, changed_again.text
        late_replay = client.patch(
            f"/api/commercial/stock-items/{item_id}", headers=update_headers, json=update_payload
        )
        assert late_replay.status_code == 200
        assert late_replay.headers.get("idempotency-replayed") == "true"
        assert late_replay.json()["is_active"] == 0
        current_item = client.get(
            f"/api/commercial/stock-items?company_id={company}&active_only=false"
        )
        assert current_item.status_code == 200
        assert current_item.json()[0]["is_active"] == 1

        conversion_payload = {
            "company_id": company, "unit_id": box_unit.json()["id"],
            "to_base_numerator": 12, "to_base_denominator": 1,
        }
        conversion_headers = {"Idempotency-Key": "stock-item-unit-conversion-110"}
        conversion_url = f"/api/commercial/stock-items/{item_id}/units"
        conversion = client.post(conversion_url, headers=conversion_headers, json=conversion_payload)
        assert conversion.status_code == 201, conversion.text
        conversion_replay = client.post(conversion_url, headers=conversion_headers, json=conversion_payload)
        assert conversion_replay.status_code == 201, conversion_replay.text
        assert conversion_replay.headers.get("idempotency-replayed") == "true"
        assert conversion_replay.json() == conversion.json()
        conversion_mismatch = client.post(
            conversion_url, headers=conversion_headers,
            json={**conversion_payload, "to_base_numerator": 24},
        )
        assert conversion_mismatch.status_code == 409, conversion_mismatch.text

        warehouse_payload = {
            "company_id": company, "warehouse_code": "MAIN-110",
            "name": "انبار اصلی", "is_default": True,
        }
        warehouse_headers = {"Idempotency-Key": "warehouse-create-main-110"}
        warehouse = client.post(
            "/api/commercial/warehouses", headers=warehouse_headers, json=warehouse_payload
        )
        assert warehouse.status_code == 201, warehouse.text
        second_warehouse = client.post("/api/commercial/warehouses", json={
            "company_id": company, "warehouse_code": "BRANCH-110",
            "name": "انبار شعبه", "is_default": True,
        })
        assert second_warehouse.status_code == 201, second_warehouse.text
        warehouse_replay = client.post(
            "/api/commercial/warehouses", headers=warehouse_headers, json=warehouse_payload
        )
        assert warehouse_replay.status_code == 201, warehouse_replay.text
        assert warehouse_replay.headers.get("idempotency-replayed") == "true"
        assert warehouse_replay.json() == warehouse.json()
        warehouses = client.get(f"/api/commercial/warehouses?company_id={company}")
        assert warehouses.status_code == 200
        by_code = {row["warehouse_code"]: row for row in warehouses.json()}
        assert by_code["MAIN-110"]["is_default"] == 0
        assert by_code["BRANCH-110"]["is_default"] == 1

        with connect() as db:
            audit_counts = {
                "stock_item_created": db.execute(
                    "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='stock_item.created'",
                    (company,),
                ).fetchone()["total"],
                "stock_item_updated": db.execute(
                    "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='stock_item.updated'",
                    (company,),
                ).fetchone()["total"],
                "stock_item_unit_added": db.execute(
                    "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='stock_item.unit_added'",
                    (company,),
                ).fetchone()["total"],
                "warehouse_created": db.execute(
                    "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='warehouse.created'",
                    (company,),
                ).fetchone()["total"],
            }
        assert audit_counts == {
            "stock_item_created": 1,
            "stock_item_updated": 2,
            "stock_item_unit_added": 1,
            "warehouse_created": 2,
        }


def test_stock_item_idempotent_noop_update_is_stored_without_duplicate_audit():
    with TestClient(app) as client:
        company = "co-inventory-noop-110"
        unit = client.post("/api/commercial/stock-units", json={
            "company_id": company, "code": "PCS", "name": "عدد", "dimension": "count",
        })
        assert unit.status_code == 201, unit.text
        item = client.post("/api/commercial/stock-items", json={
            "company_id": company, "sku": "NOOP-110", "name": "نام ثابت",
            "base_unit_id": unit.json()["id"],
        })
        assert item.status_code == 201, item.text
        payload = {"company_id": company, "name": "نام ثابت"}
        headers = {"Idempotency-Key": "stock-item-update-noop-110"}
        first = client.patch(f"/api/commercial/stock-items/{item.json()['id']}", headers=headers, json=payload)
        assert first.status_code == 200, first.text
        replay = client.patch(f"/api/commercial/stock-items/{item.json()['id']}", headers=headers, json=payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        with connect() as db:
            audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND action='stock_item.updated' AND entity_id=?",
                (company, str(item.json()["id"])),
            ).fetchone()["total"]
        assert audits == 0
