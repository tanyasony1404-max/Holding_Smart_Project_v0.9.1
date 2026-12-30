"""Focused PostgreSQL concurrency test for supplier creation idempotency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
import os
import uuid


import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL integration tests require DATABASE_URL.",
)


def test_postgres_supplier_create_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-supplier-idem-" + suffix
    email = "supplier-idem-" + suffix + "@example.com"
    password = "Supplier-Create-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Supplier Create Idempotency", password, company, "manager"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        auth_headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        payload = {
            "company_id": company,
            "supplier_code": "SUP-" + suffix,
            "name": "تأمین‌کننده آزمون هم‌زمانی ایجاد",
            "contact_name": "واحد فروش",
            "email": "sales-" + suffix + "@example.com",
            "phone": "02100000000",
        }
        request_headers = {
            **auth_headers,
            "Idempotency-Key": "pg-supplier-create-" + uuid.uuid4().hex,
        }
        barrier = Barrier(2)

        def create_supplier_request():
            barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/suppliers", headers=request_headers, json=payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_supplier_request) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/commercial/suppliers",
            headers=request_headers,
            json={**payload, "name": "نام متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        updated = client.patch(
            f"/api/commercial/suppliers/{responses[0].json()['id']}",
            headers=auth_headers,
            json={"company_id": company, "status": "inactive"},
        )
        assert updated.status_code == 200, updated.text
        replay_after_change = client.post(
            "/api/commercial/suppliers", headers=request_headers, json=payload
        )
        assert replay_after_change.status_code == 201, replay_after_change.text
        assert replay_after_change.headers.get("idempotency-replayed") == "true"
        assert replay_after_change.json() == responses[0].json()

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=auth_headers)
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "supplier.created"
            and event["entity_id"] == str(responses[0].json()["id"])
        ]
        assert len(creation_events) == 1

def test_postgres_signature_review_and_archive_replay_under_concurrency(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "signature-evidence"))
    company = "pg-signature-idem-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    password = "Postgres-Signature-Idempotency-2026!"
    accounts = {
        "author": (f"sig-idem-author-{suffix}@example.com", "manager"),
        "legal": (f"sig-idem-legal-{suffix}@example.com", "manager"),
        "finance": (f"sig-idem-finance-{suffix}@example.com", "manager"),
        "executive": (f"sig-idem-executive-{suffix}@example.com", "senior_manager"),
        "reviewer": (f"sig-idem-independent-{suffix}@example.com", "manager"),
    }

    with TestClient(app) as client:
        headers = {}
        for role, (email, membership_role) in accounts.items():
            create_user_membership(
                email, f"Signature Idempotency {role.title()}", password,
                company, membership_role
            )
            login = client.post(
                "/api/auth/login", json={"email": email, "password": password}
            )
            assert login.status_code == 200, login.text
            headers[role] = {"Authorization": "Bearer " + login.json()["access_token"]}

        created = client.post("/api/contracts", headers=headers["author"], json={
            "company_id": company,
            "contract_number": "PG-SIGNATURE-IDEM-" + suffix,
            "title": "قرارداد آزمون تکرارپذیری بازبینی امضا",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}",
            headers=headers["author"],
        )
        assert submitted.status_code == 200, submitted.text
        for stage in ("legal", "finance", "executive"):
            approved = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id={company}",
                headers=headers[stage],
                json={
                    "stage": stage,
                    "approver_id": "untrusted-client-value",
                    "decision": "approved",
                    "comment": f"تأیید مرحله {stage}",
                },
            )
            assert approved.status_code == 200, approved.text

        signed_bytes = b"%PDF-1.7\\nPostgreSQL signature idempotency\\n"
        uploaded = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers["author"],
            files={"file": ("signed-copy.pdf", signed_bytes, "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        evidence_response = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=headers["author"],
            json={
                "signer_name": "Authorized Representative",
                "signer_capacity": "Chief Executive Officer",
                "authority_reference": "board-resolution-idem-" + suffix,
                "signing_method": "manual",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert evidence_response.status_code == 201, evidence_response.text
        evidence_id = evidence_response.json()["id"]

        review_url = (
            f"/api/contracts/{contract_id}/signatures/{evidence_id}/review"
            f"?company_id={company}"
        )
        review_headers = {
            **headers["reviewer"],
            "Idempotency-Key": "pg-signature-review-" + suffix,
        }
        review_payload = {
            "decision": "accepted",
            "review_note": "signed-copy bytes and approved version verified",
        }
        barrier = Barrier(2)

        def submit_review():
            barrier.wait(timeout=10)
            return client.post(review_url, headers=review_headers, json=review_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit_review), executor.submit(submit_review)]
            review_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in review_responses] == [200, 200], [
            (response.status_code, response.text) for response in review_responses
        ]
        assert review_responses[0].json() == review_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in review_responses
        ) == 1

        mismatch = client.post(
            review_url,
            headers=review_headers,
            json={**review_payload, "review_note": "different review payload"},
        )
        assert mismatch.status_code == 409, mismatch.text

        archive_version = int(created.json()["current_version"])
        archive_url = (
            f"/api/contracts/{contract_id}/transition?target=archived&company_id={company}"
            f"&expected_current_version={archive_version}"
        )
        archive_headers = {
            **headers["author"],
            "Idempotency-Key": "pg-signature-archive-" + suffix,
        }
        archive_barrier = Barrier(2)

        def submit_archive():
            archive_barrier.wait(timeout=10)
            return client.post(archive_url, headers=archive_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit_archive), executor.submit(submit_archive)]
            archive_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in archive_responses] == [200, 200], [
            (response.status_code, response.text) for response in archive_responses
        ]
        assert archive_responses[0].json() == archive_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in archive_responses
        ) == 1

        late_review_replay = client.post(
            review_url, headers=review_headers, json=review_payload
        )
        assert late_review_replay.status_code == 200, late_review_replay.text
        assert late_review_replay.headers.get("idempotency-replayed") == "true"
        assert late_review_replay.json() == review_responses[0].json()

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            review_count = admin.execute(
                "SELECT COUNT(*) FROM public.contract_signature_reviews WHERE signature_id=%s",
                (evidence_id,),
            ).fetchone()[0]
            review_audits = admin.execute(
                """SELECT COUNT(*) FROM public.audit_events
                   WHERE company_id=%s AND entity_type='contract_signature'
                     AND entity_id=%s AND action='contract.signature_evidence_reviewed'""",
                (company, evidence_id),
            ).fetchone()[0]
            archive_audits = admin.execute(
                """SELECT COUNT(*) FROM public.audit_events
                   WHERE company_id=%s AND entity_type='contract'
                     AND entity_id=%s AND action='contract.archived'""",
                (company, str(contract_id)),
            ).fetchone()[0]
        assert review_count == 1
        assert review_audits == 1
        assert archive_audits == 1



def test_postgres_supplier_rfq_and_receipt_quality_mutations_replay_under_concurrency(monkeypatch):
    """Profile edits, RFQ disposition and receipt quality are transactionally retry-safe."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-commercial-state-idem-" + suffix
    email = f"commercial-state-{suffix}@example.com"
    password = "Commercial-State-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "Commercial State Idempotency Manager", password, company, "manager"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company,
            "supplier_code": "SUP-" + suffix,
            "name": "تأمین‌کننده آزمون PostgreSQL",
        })
        assert supplier.status_code == 201, supplier.text
        supplier_id = supplier.json()["id"]
        supplier_url = f"/api/commercial/suppliers/{supplier_id}"
        supplier_payload = {"company_id": company, "phone": "021-77777777"}
        supplier_headers = {
            **headers,
            "Idempotency-Key": "pg-commercial-supplier-update-" + suffix,
        }
        supplier_barrier = Barrier(2)

        def update_supplier():
            supplier_barrier.wait(timeout=10)
            return client.patch(supplier_url, headers=supplier_headers, json=supplier_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(update_supplier), executor.submit(update_supplier)]
            supplier_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in supplier_responses] == [200, 200], [
            response.text for response in supplier_responses
        ]
        assert supplier_responses[0].json() == supplier_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in supplier_responses
        ) == 1
        supplier_mismatch = client.patch(
            supplier_url, headers=supplier_headers,
            json={"company_id": company, "phone": "021-88888888"},
        )
        assert supplier_mismatch.status_code == 409, supplier_mismatch.text

        rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "RFQ-" + suffix,
            "title": "استعلام برای بستن هم‌زمان",
            "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201, rfq.text
        rfq_id = rfq.json()["id"]
        close_url = f"/api/commercial/rfqs/{rfq_id}/close?company_id={company}"
        close_headers = {
            **headers,
            "Idempotency-Key": "pg-commercial-rfq-close-" + suffix,
        }
        close_barrier = Barrier(2)

        def close_rfq():
            close_barrier.wait(timeout=10)
            return client.post(close_url, headers=close_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(close_rfq), executor.submit(close_rfq)]
            close_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in close_responses] == [200, 200], [
            response.text for response in close_responses
        ]
        assert close_responses[0].json() == close_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in close_responses
        ) == 1

        # Create a separate procurement transaction to exercise the same-company
        # receipt-quality update using the authenticated runtime role.
        second_rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "QUALITY-RFQ-" + suffix,
            "title": "استعلام برای کنترل کیفیت رسید",
            "supplier_ids": [supplier_id],
        })
        assert second_rfq.status_code == 201, second_rfq.text
        quotation = client.post(
            f"/api/commercial/rfqs/{second_rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={"supplier_id": supplier_id, "amount_minor": 2000,
                  "currency": "IRR", "delivery_days": 4},
        )
        assert quotation.status_code == 201, quotation.text
        order = client.post("/api/commercial/purchase-orders", headers=headers, json={
            "company_id": company,
            "po_number": "PO-" + suffix,
            "quotation_id": quotation.json()["id"],
            "award_reason": "تطبیق کیفیت و ظرفیت تأمین‌کننده با نیاز واحد درخواست‌کننده",
        })
        assert order.status_code == 201, order.text
        order_id = order.json()["id"]
        item = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            headers=headers,
            json={"company_id": company, "item_number": "1", "description": "قلم آزمون",
                  "quantity_milli": 1000, "unit": "عدد", "unit_price_minor": 2000},
        )
        assert item.status_code == 201, item.text
        warehouse = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "MAIN-" + suffix,
            "name": "انبار آزمون PostgreSQL",
        })
        assert warehouse.status_code == 201, warehouse.text
        issued = client.post(
            f"/api/commercial/purchase-orders/{order_id}/issue?company_id={company}",
            headers=headers,
        )
        assert issued.status_code == 200, issued.text
        receipt = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts",
            headers=headers,
            json={"company_id": company, "warehouse_id": warehouse.json()["id"],
                  "receipt_number": "GRN-" + suffix, "amount_minor": 2000,
                  "items": [{"order_item_id": item.json()["id"], "quantity_milli": 1000}]},
        )
        assert receipt.status_code == 201, receipt.text
        receipt_id = receipt.json()["receipt"]["id"]
        receipt_item_id = receipt.json()["items"][0]["id"]
        quality_url = (
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt_id}"
            f"/items/{receipt_item_id}/quality"
        )
        quality_headers = {
            **headers,
            "Idempotency-Key": "pg-commercial-quality-" + suffix,
        }
        quality_payload = {
            "company_id": company, "quality_status": "quarantined",
            "note": "نیازمند بررسی تکمیلی در آزمون PostgreSQL",
        }
        quality_barrier = Barrier(2)

        def update_quality():
            quality_barrier.wait(timeout=10)
            return client.patch(quality_url, headers=quality_headers, json=quality_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(update_quality), executor.submit(update_quality)]
            quality_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in quality_responses] == [200, 200], [
            response.text for response in quality_responses
        ]
        assert quality_responses[0].json() == quality_responses[1].json()
        assert quality_responses[0].json()["quality_status"] == "quarantined"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in quality_responses
        ) == 1
        quality_mismatch = client.patch(
            quality_url, headers=quality_headers,
            json={"company_id": company, "quality_status": "accepted", "note": "محتوای متفاوت"},
        )
        assert quality_mismatch.status_code == 409, quality_mismatch.text

        accepted = client.patch(
            quality_url,
            headers={**headers, "Idempotency-Key": "pg-commercial-quality-accept-" + suffix},
            json={"company_id": company, "quality_status": "accepted", "note": "تأیید پس از بررسی"},
        )
        assert accepted.status_code == 200, accepted.text
        late_replay = client.patch(quality_url, headers=quality_headers, json=quality_payload)
        assert late_replay.status_code == 200, late_replay.text
        assert late_replay.headers.get("idempotency-replayed") == "true"
        assert late_replay.json() == quality_responses[0].json()

        audit = client.get(f"/api/audit?company_id={company}&limit=200", headers=headers)
        assert audit.status_code == 200, audit.text
        events = audit.json()
        assert sum(
            event["entity_type"] == "supplier" and event["entity_id"] == str(supplier_id)
            and event["action"] == "supplier.updated" for event in events
        ) == 1
        assert sum(
            event["entity_type"] == "rfq" and event["entity_id"] == str(rfq_id)
            and event["action"] == "rfq.closed" for event in events
        ) == 1
        assert sum(
            event["entity_type"] == "purchase_order_receipt_item"
            and event["entity_id"] == str(receipt_item_id)
            and event["action"] == "purchase_order.receipt_item_quality_updated"
            for event in events
        ) == 2
