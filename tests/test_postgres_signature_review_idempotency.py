"""PostgreSQL concurrency coverage for signature review and archive idempotency."""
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
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}



def test_postgres_archive_requires_all_three_approval_ledger_rows_even_when_status_is_spoofed(
    monkeypatch, tmp_path
):
    """A direct status update must not bypass the durable approval-stage ledger."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "archive-stage-gate"))
    suffix = uuid.uuid4().hex[:12]
    company = "pg-archive-stage-" + suffix
    password = "Postgres-Archive-Stage-2026!"
    author_email = f"archive-stage-author-{suffix}@example.com"
    reviewer_email = f"archive-stage-reviewer-{suffix}@example.com"
    create_user_membership(author_email, "Archive Stage Author", password, company, "manager")
    create_user_membership(reviewer_email, "Archive Stage Reviewer", password, company, "manager")

    with TestClient(app) as client:
        author_login = _login(client, author_email, password)
        reviewer_login = _login(client, reviewer_email, password)

        created = client.post("/api/contracts", headers=author_login, json={
            "company_id": company,
            "contract_number": "PG-ARCHIVE-STAGE-" + suffix,
            "title": "PostgreSQL archive approval-stage gate",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        # Simulate a SQL caller changing status fields without any approval rows.
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            admin.execute(
                """UPDATE public.contracts
                   SET status='approved',approved_version=current_version
                   WHERE company_id=%s AND id=%s""",
                (company, contract_id),
            )
            approval_count = admin.execute(
                "SELECT COUNT(*) FROM public.contract_approvals WHERE contract_id=%s",
                (contract_id,),
            ).fetchone()[0]
        assert approval_count == 0

        signed_copy = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=author_login,
            files={"file": ("signed-copy.pdf", b"%PDF-1.7\\narchive stage evidence\\n", "application/pdf")},
        )
        assert signed_copy.status_code == 201, signed_copy.text
        signed_at = datetime.now(timezone.utc).isoformat()
        evidence = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=author_login,
            json={
                "signer_name": "Authorized Representative",
                "signer_capacity": "Chief Executive Officer",
                "authority_reference": "board-resolution-" + suffix,
                "signing_method": "manual",
                "signed_at": signed_at,
                "evidence_document_id": signed_copy.json()["id"],
            },
        )
        assert evidence.status_code == 201, evidence.text
        reviewed = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence.json()['id']}/review?company_id={company}",
            headers=reviewer_login,
            json={"decision": "accepted", "review_note": "signature evidence independently reviewed"},
        )
        assert reviewed.status_code == 200, reviewed.text

        readiness = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}",
            headers=author_login,
        )
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is False
        assert readiness.json()["missing_approval_stages"] == ["legal", "finance", "executive"]

        archive = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived&company_id={company}",
            headers=author_login,
        )
        assert archive.status_code == 409, archive.text

        # Database trigger is authoritative even when the API is bypassed.
        with pytest.raises(psycopg.errors.CheckViolation, match="legal, finance, and executive"):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    """UPDATE public.contracts
                       SET archive_status='archived',archived_at=CURRENT_TIMESTAMP,
                           archived_by='database-bypass-test'
                       WHERE company_id=%s AND id=%s""",
                    (company, contract_id),
                )
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            archived = admin.execute(
                "SELECT archive_status FROM public.contracts WHERE company_id=%s AND id=%s",
                (company, contract_id),
            ).fetchone()[0]
        assert archived == "active"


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

        signed_bytes = b"%PDF-1.7\nPostgreSQL signature idempotency\n"
        uploaded = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers["author"],
            files={"file": ("signed-copy.pdf", signed_bytes, "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        signature_base_url = (
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
        )
        signature_headers = {
            **headers["author"],
            "Idempotency-Key": "pg-signature-create-" + suffix,
        }
        signature_payload = {
            "signer_name": "Authorized Representative",
            "signer_capacity": "Chief Executive Officer",
            "authority_reference": "board-resolution-idem-" + suffix,
            "signing_method": "manual",
            "signed_at": datetime.now(timezone.utc).isoformat(),
            "evidence_document_id": uploaded.json()["id"],
        }

        missing_version = client.post(
            signature_base_url, headers=signature_headers, json=signature_payload
        )
        assert missing_version.status_code == 422, missing_version.text

        stale_version = client.post(
            signature_base_url + "&expected_current_version=2",
            headers=signature_headers,
            json=signature_payload,
        )
        assert stale_version.status_code == 409, stale_version.text

        # The stale request must roll back its provisional idempotency reservation.
        signature_url = signature_base_url + "&expected_current_version=1"
        signature_barrier = Barrier(2)

        def register_signature():
            signature_barrier.wait(timeout=10)
            return client.post(
                signature_url, headers=signature_headers, json=signature_payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(register_signature), executor.submit(register_signature)]
            evidence_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in evidence_responses] == [201, 201], [
            (response.status_code, response.text) for response in evidence_responses
        ]
        assert evidence_responses[0].json() == evidence_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in evidence_responses
        ) == 1
        evidence_response = evidence_responses[0]
        evidence_id = evidence_response.json()["id"]

        changed_signature = client.post(
            signature_url,
            headers=signature_headers,
            json={**signature_payload, "authority_reference": "different-resolution"},
        )
        assert changed_signature.status_code == 409, changed_signature.text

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

        # Archive writes are version-pinned; the contract is still on its approved v1 here.
        archive_url = (
            f"/api/contracts/{contract_id}/transition"
            f"?target=archived&company_id={company}&expected_current_version=1"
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

        # A late retry remains replayable after the archive transition committed.
        late_review_replay = client.post(
            review_url, headers=review_headers, json=review_payload
        )
        assert late_review_replay.status_code == 200, late_review_replay.text
        assert late_review_replay.headers.get("idempotency-replayed") == "true"
        assert late_review_replay.json() == review_responses[0].json()

        # The original evidence registration can also be recovered after archive.
        late_signature_replay = client.post(
            signature_url, headers=signature_headers, json=signature_payload
        )
        assert late_signature_replay.status_code == 201, late_signature_replay.text
        assert late_signature_replay.headers.get("idempotency-replayed") == "true"
        assert late_signature_replay.json() == evidence_response.json()

        archive_rejected_signature_key = "pg-signature-create-after-archive-" + suffix
        new_signature_after_archive = client.post(
            signature_url,
            headers={
                **signature_headers,
                "Idempotency-Key": archive_rejected_signature_key,
            },
            json=signature_payload,
        )
        assert new_signature_after_archive.status_code == 409, (
            new_signature_after_archive.status_code,
            new_signature_after_archive.text,
        )

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            signature_count = admin.execute(
                "SELECT COUNT(*) FROM public.contract_signatures WHERE id=%s",
                (evidence_id,),
            ).fetchone()[0]
            signature_audits = admin.execute(
                """SELECT COUNT(*) FROM public.audit_events
                   WHERE company_id=%s AND entity_type='contract_signature'
                     AND entity_id=%s AND action='contract.signature_evidence_recorded'""",
                (company, evidence_id),
            ).fetchone()[0]
            signature_idempotency_count = admin.execute(
                """SELECT COUNT(*) FROM public.api_idempotency_records
                   WHERE company_id=%s
                     AND operation='contracts.signature_evidence.record'
                     AND idempotency_key=%s""",
                (company, signature_headers["Idempotency-Key"]),
            ).fetchone()[0]
            new_after_archive_key_count = admin.execute(
                """SELECT COUNT(*) FROM public.api_idempotency_records
                   WHERE company_id=%s
                     AND operation='contracts.signature_evidence.record'
                     AND idempotency_key=%s""",
                (company, archive_rejected_signature_key),
            ).fetchone()[0]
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
        assert signature_count == 1
        assert signature_audits == 1
        assert signature_idempotency_count == 1
        assert new_after_archive_key_count == 0
        assert review_count == 1
        assert review_audits == 1
        assert archive_audits == 1
