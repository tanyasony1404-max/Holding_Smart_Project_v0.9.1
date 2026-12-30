"""PostgreSQL-only integration coverage for account-bound contract obligations."""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
import hmac
import os
import time
import uuid
from threading import Barrier

from datetime import date, timedelta

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from psycopg.rows import dict_row
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import connect, is_postgres
from app.main import app

pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration requires DATABASE_URL."
)


def _set_business_context(db, company_id: str, user_id: int) -> None:
    issued_at = str(int(time.time()))
    signature = hmac.new(
        os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
        f"{company_id}:{user_id}:{issued_at}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    for setting, value in (
        ("holding.company_id", company_id),
        ("holding.user_id", str(user_id)),
        ("holding.issued_at", issued_at),
        ("holding.signature", signature),
    ):
        db.execute("SELECT set_config(?, ?, true)", (setting, value))


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_postgres_assignment_directory_inbox_and_database_guard(monkeypatch):

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:10]
    company = "pg-obligation-assignment-" + suffix
    other_company = "pg-obligation-other-" + suffix
    assigner_email = f"assigner-{suffix}@example.com"
    assignee_email = f"assignee-{suffix}@example.com"
    peer_email = f"peer-{suffix}@example.com"
    foreign_email = f"foreign-{suffix}@example.com"
    assigner_id = create_user_membership(
        assigner_email, "PG Assignment Manager", "Assign-Manager-Password-2026", company, "specialist"
    )
    assignee_id = create_user_membership(
        assignee_email, "PG Assigned Member", "Assign-Member-Password-2026", company, "user"
    )
    peer_id = create_user_membership(
        peer_email, "PG Peer Member", "Assign-Peer-Password-2026", company, "user"
    )
    foreign_id = create_user_membership(
        foreign_email, "PG Foreign Member", "Assign-Foreign-Password-2026", other_company, "user"
    )

    with TestClient(app) as client:
        manager_headers = _login(client, assigner_email, "Assign-Manager-Password-2026")
        contract = client.post("/api/contracts", headers=manager_headers, json={
            "company_id": company, "contract_number": "PG-ASSIGN-" + suffix,
            "title": "قرارداد تخصیص مسئول",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=manager_headers,
            json={
                "title": "پیگیری تحویل مستندات",
                "responsible_person": "مسئولیت قدیمی",
                "due_date": (date.today() + timedelta(days=9)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]

        directory = client.get(
            f"/api/contract-obligations/assignees?company_id={company}",
            headers=manager_headers,
        )
        assert directory.status_code == 200, directory.text
        assert {row["user_id"] for row in directory.json()} == {assigner_id, assignee_id, peer_id}
        assert all(set(row) == {"user_id", "full_name"} for row in directory.json())
        assert foreign_id not in {row["user_id"] for row in directory.json()}

        outside_assignment = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": foreign_id},
        )
        assert outside_assignment.status_code == 422
        assigned = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": assignee_id},
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["responsible_person"] == "مسئولیت قدیمی"

        assignee_headers = _login(client, assignee_email, "Assign-Member-Password-2026")
        mine = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=assignee_headers
        )
        assert mine.status_code == 200, mine.text
        assert [item["id"] for item in mine.json()] == [obligation_id]

        peer_headers = _login(client, peer_email, "Assign-Peer-Password-2026")
        peer_mine = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=peer_headers
        )
        assert peer_mine.status_code == 200 and peer_mine.json() == []

        foreign_headers = _login(client, foreign_email, "Assign-Foreign-Password-2026")
        cross_company = client.get(
            f"/api/contract-obligations/mine?company_id={company}", headers=foreign_headers
        )
        assert cross_company.status_code == 403

        unassigned = client.put(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee?company_id={company}",
            headers=manager_headers, json={"assigned_user_id": None},
        )
        assert unassigned.status_code == 200, unassigned.text
        assert unassigned.json()["assigned_user_id"] is None
        assert unassigned.json()["responsible_person"] == "مسئولیت قدیمی"

    # Bypass the API and prove that the trigger itself rejects a cross-tenant ID.
    with connect() as db:
        _set_business_context(db, company, assigner_id)
        db.execute("SAVEPOINT assignment_guard")
        try:
            with pytest.raises(psycopg.errors.CheckViolation):
                db.execute(
                    "UPDATE contract_obligations SET assigned_user_id=? "
                    "WHERE id=? AND company_id=?",
                    (foreign_id, obligation_id, company),
                )
        finally:
            # The adapter exposes DB-API commit/rollback rather than psycopg.transaction().
            db.execute("ROLLBACK TO SAVEPOINT assignment_guard")
            db.execute("RELEASE SAVEPOINT assignment_guard")


def test_postgres_obligation_create_assignment_and_transition_are_idempotent_under_concurrency(monkeypatch):
    """The three high-impact obligation writes commit one business effect and one audit event."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-obligation-idem-" + suffix
    password = "Obligation-Idempotency-" + suffix + "-Aa!"
    manager_email = "obligation-manager-" + suffix + "@example.com"
    assignee_email = "obligation-assignee-" + suffix + "@example.com"
    manager_id = create_user_membership(
        manager_email, "Obligation Idempotency Manager", password, company, "manager"
    )
    assignee_id = create_user_membership(
        assignee_email, "Obligation Idempotency Assignee", password, company, "user"
    )

    with TestClient(app) as client:
        headers = _login(client, manager_email, password)
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-OBL-IDEM-" + suffix,
            "title": "قرارداد آزمون تکرارناپذیری تعهدات",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        create_url = f"/api/contracts/{contract_id}/obligations?company_id={company}"
        create_payload = {
            "title": "تحویل مستندات فنی",
            "obligation_type": "delivery",
            "responsible_person": "واحد اجرا",
            "due_date": (date.today() + timedelta(days=12)).isoformat(),
        }
        create_headers = {
            **headers,
            "Idempotency-Key": "pg-obligation-create-" + suffix,
        }
        create_barrier = Barrier(2)

        def create_obligation():
            create_barrier.wait(timeout=10)
            return client.post(create_url, headers=create_headers, json=create_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            create_futures = [
                executor.submit(create_obligation),
                executor.submit(create_obligation),
            ]
            create_responses = [future.result(timeout=45) for future in create_futures]

        assert [response.status_code for response in create_responses] == [201, 201], [
            response.text for response in create_responses
        ]
        assert create_responses[0].json() == create_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in create_responses
        ) == 1
        mismatch_create = client.post(
            create_url, headers=create_headers,
            json={**create_payload, "title": "عنوان متفاوت"},
        )
        assert mismatch_create.status_code == 409, mismatch_create.text

        obligation_id = create_responses[0].json()["id"]
        assign_url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/assignee"
            f"?company_id={company}"
        )
        assign_payload = {"assigned_user_id": assignee_id}
        assign_headers = {
            **headers,
            "Idempotency-Key": "pg-obligation-assign-" + suffix,
        }
        assign_barrier = Barrier(2)

        def assign_obligation():
            assign_barrier.wait(timeout=10)
            return client.put(assign_url, headers=assign_headers, json=assign_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            assign_futures = [
                executor.submit(assign_obligation),
                executor.submit(assign_obligation),
            ]
            assign_responses = [future.result(timeout=45) for future in assign_futures]

        assert [response.status_code for response in assign_responses] == [200, 200], [
            response.text for response in assign_responses
        ]
        assert assign_responses[0].json() == assign_responses[1].json()
        assert assign_responses[0].json()["assigned_user_id"] == assignee_id
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in assign_responses
        ) == 1
        mismatch_assign = client.put(
            assign_url, headers=assign_headers, json={"assigned_user_id": None}
        )
        assert mismatch_assign.status_code == 409, mismatch_assign.text

        transition_url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=in_progress"
        )
        transition_headers = {
            **headers,
            "Idempotency-Key": "pg-obligation-transition-" + suffix,
        }
        transition_barrier = Barrier(2)

        def start_obligation():
            transition_barrier.wait(timeout=10)
            return client.post(transition_url, headers=transition_headers, json={})

        with ThreadPoolExecutor(max_workers=2) as executor:
            transition_futures = [
                executor.submit(start_obligation),
                executor.submit(start_obligation),
            ]
            transition_responses = [
                future.result(timeout=45) for future in transition_futures
            ]

        assert [response.status_code for response in transition_responses] == [200, 200], [
            response.text for response in transition_responses
        ]
        assert transition_responses[0].json() == transition_responses[1].json()
        assert transition_responses[0].json()["status"] == "in_progress"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in transition_responses
        ) == 1
        mismatch_transition = client.post(
            transition_url, headers=transition_headers,
            json={"resolution_note": "داده متفاوت"},
        )
        assert mismatch_transition.status_code == 409, mismatch_transition.text

        update_url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}"
            f"?company_id={company}"
        )
        update_payload = {
            "responsible_person": "واحد حقوقی",
            "description": "شرح بازبینی‌شده پس از دریافت مستندات",
        }
        update_headers = {
            **headers,
            "Idempotency-Key": "pg-obligation-update-" + suffix,
        }
        update_barrier = Barrier(2)

        def update_obligation():
            update_barrier.wait(timeout=10)
            return client.patch(
                update_url, headers=update_headers, json=update_payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            update_futures = [
                executor.submit(update_obligation),
                executor.submit(update_obligation),
            ]
            update_responses = [
                future.result(timeout=45) for future in update_futures
            ]

        assert [response.status_code for response in update_responses] == [200, 200], [
            response.text for response in update_responses
        ]
        assert update_responses[0].json() == update_responses[1].json()
        assert update_responses[0].json()["responsible_person"] == "واحد حقوقی"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in update_responses
        ) == 1
        mismatch_update = client.patch(
            update_url, headers=update_headers,
            json={**update_payload, "responsible_person": "واحد مالی"},
        )
        assert mismatch_update.status_code == 409, mismatch_update.text

        # Closing the item must not make a committed edit retry fail.
        complete_url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=completed"
        )
        complete_headers = {
            **headers,
            "Idempotency-Key": "pg-obligation-complete-" + suffix,
        }
        completed = client.post(
            complete_url, headers=complete_headers,
            json={"resolution_note": "تعهد تکمیل و تأیید شد"},
        )
        assert completed.status_code == 200, completed.text
        assert completed.json()["status"] == "completed"
        update_after_close = client.patch(
            update_url, headers=update_headers, json=update_payload
        )
        assert update_after_close.status_code == 200, update_after_close.text
        assert update_after_close.headers.get("idempotency-replayed") == "true"
        assert update_after_close.json() == update_responses[0].json()
        assert update_after_close.json()["status"] == "in_progress"

    with psycopg.connect(os.environ["DATABASE_ADMIN_URL"], row_factory=dict_row) as admin:
        counts = admin.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM public.contract_obligations
               WHERE company_id=%s AND contract_id=%s) AS obligations,
              (SELECT COUNT(*) FROM public.audit_events
               WHERE company_id=%s AND entity_type='contract_obligation'
                 AND entity_id=%s AND action='contract_obligation.created') AS created_audits,
              (SELECT COUNT(*) FROM public.audit_events
               WHERE company_id=%s AND entity_type='contract_obligation'
                 AND entity_id=%s AND action='contract_obligation.assigned') AS assignment_audits,
              (SELECT COUNT(*) FROM public.audit_events
               WHERE company_id=%s AND entity_type='contract_obligation'
                 AND entity_id=%s AND action='contract_obligation.status_changed') AS transition_audits,
              (SELECT COUNT(*) FROM public.audit_events
               WHERE company_id=%s AND entity_type='contract_obligation'
                 AND entity_id=%s AND action='contract_obligation.updated') AS update_audits,
              (SELECT COUNT(*) FROM public.api_idempotency_records
               WHERE company_id=%s AND actor_id=%s
                 AND operation IN (
                   'contracts.obligation.create',
                   'contracts.obligation.assign',
                   'contracts.obligation.transition',
                   'contracts.obligation.update'
                 )) AS idempotency_rows
            """,
            (
                company, contract_id,
                company, str(obligation_id),
                company, str(obligation_id),
                company, str(obligation_id),
                company, str(obligation_id),
                company, manager_id,
            ),
        ).fetchone()
    assert counts["obligations"] == 1
    assert counts["created_audits"] == 1
    assert counts["assignment_audits"] == 1
    assert counts["transition_audits"] == 2
    assert counts["update_audits"] == 1
    assert counts["idempotency_rows"] == 5
