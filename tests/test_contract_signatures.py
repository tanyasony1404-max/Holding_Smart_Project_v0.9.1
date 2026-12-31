from __future__ import annotations

import base64
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.auth import create_user_membership
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def configure_document_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def create_approved_contract(client, company_id: str, contract_number: str):
    created = client.post("/api/contracts", json={
        "company_id": company_id,
        "contract_number": contract_number,
        "title": "قرارداد آماده امضا",
    })
    assert created.status_code == 201, created.text
    contract = created.json()
    submitted = client.post(
        f"/api/contracts/{contract['id']}/transition?target=review&company_id={company_id}"
    )
    assert submitted.status_code == 200, submitted.text
    for stage in ("legal", "finance", "executive"):
        decision = client.post(
            f"/api/contracts/{contract['id']}/approvals?company_id={company_id}",
            json={
                "stage": stage,
                "approver_id": f"{stage}-reviewer",
                "decision": "approved",
            },
        )
        assert decision.status_code == 200, decision.text
    current = client.get(f"/api/contracts?company_id={company_id}")
    approved = next(item for item in current.json() if item["id"] == contract["id"])
    assert approved["status"] == "approved"
    assert approved["approved_version"] == approved["current_version"]
    return approved


def upload_signed_copy(client, contract_id: int, company_id: str):
    document = client.post(
        f"/api/contracts/{contract_id}/documents?company_id={company_id}",
        files={"file": ("signed-copy.pdf", b"%PDF-1.7\nSigned agreement evidence\n", "application/pdf")},
    )
    assert document.status_code == 201, document.text
    return document.json()


def signature_payload(document_id: str):
    return {
        "signer_name": "نماینده مجاز طرف قرارداد",
        "signer_capacity": "مدیرعامل",
        "authority_reference": "مصوبه-اختیار-آزمون-001",
        "signing_method": "manual",
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "evidence_document_id": document_id,
    }


def test_signature_evidence_is_bound_to_approved_version_and_document_hash(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-company"

    with TestClient(app) as client:
        contract = create_approved_contract(client, company, "SIG-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)

        response = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert response.status_code == 201, response.text
        evidence = response.json()
        assert evidence["contract_id"] == contract["id"]
        assert evidence["version_number"] == contract["current_version"]
        assert evidence["evidence_document_id"] == signed_copy["id"]
        assert evidence["evidence_sha256"] == signed_copy["sha256"]
        assert evidence["verification_status"] == "recorded_unverified"
        assert evidence["signing_method"] == "manual"
        assert evidence["recorded_by"] == "development"

        listed = client.get(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}"
        )
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()] == [evidence["id"]]
        assert listed.json()[0]["current_version_number"] == contract["current_version"]
        assert listed.json()[0]["version_number"] == contract["current_version"]

        # One signed-copy file may contain several authorized signers.
        second_signer = signature_payload(signed_copy["id"])
        second_signer["signer_name"] = "نماینده دوم طرف قرارداد"
        second_signer["signer_capacity"] = "عضو هیئت‌مدیره"
        second_signer["authority_reference"] = "مصوبه-اختیار-آزمون-002"
        second_response = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=second_signer,
        )
        assert second_response.status_code == 201, second_response.text
        listed_after_second = client.get(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}"
        )
        assert {row["id"] for row in listed_after_second.json()} == {
            evidence["id"], second_response.json()["id"]
        }

        reviewer_email = "signature-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Signature Reviewer", "Signature-Reviewer-Password-2026",
            company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Signature-Reviewer-Password-2026"
        })
        assert login.status_code == 200, login.text
        reviewer_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        for evidence_id in (evidence["id"], second_response.json()["id"]):
            reviewed = client.post(
                f"/api/contracts/{contract['id']}/signatures/{evidence_id}/review?company_id={company}",
                headers=reviewer_headers,
                json={"decision": "accepted", "review_note": "مدرک با نسخه تأییدشده مطابقت دارد"},
            )
            assert reviewed.status_code == 200, reviewed.text
            assert reviewed.json()["review_status"] == "accepted"

        reviewed_rows = client.get(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}"
        )
        assert reviewed_rows.status_code == 200
        assert all(row["review_status"] == "accepted" for row in reviewed_rows.json())

        wrong_company = client.get(
            f"/api/contracts/{contract['id']}/signatures?company_id=other-company"
        )
        assert wrong_company.status_code == 404

        duplicate = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert duplicate.status_code == 409

        audit = client.get(f"/api/audit?company_id={company}&limit=100")
        assert audit.status_code == 200
        assert any(
            row["action"] == "contract.signature_evidence_recorded"
            and row["entity_id"] == evidence["id"]
            for row in audit.json()
        )

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_signatures SET signer_name=? WHERE id=?",
                    ("نام تغییر یافته", evidence["id"]),
                )
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM contract_signatures WHERE id=?",
                    (evidence["id"],),
                )


def test_signature_evidence_rejects_unapproved_wrong_contract_and_archived_case(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-guards"

    with TestClient(app) as client:
        draft = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "SIG-DRAFT-001",
            "title": "قرارداد پیش‌نویس",
        }).json()
        draft_copy = upload_signed_copy(client, draft["id"], company)
        not_approved = client.post(
            f"/api/contracts/{draft['id']}/signatures?company_id={company}",
            json=signature_payload(draft_copy["id"]),
        )
        assert not_approved.status_code == 409

        # Database guards must reject a direct insert even if an API caller is bypassed.
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    """INSERT INTO contract_signatures(
                           id,company_id,contract_id,version_number,
                           signer_name,signer_capacity,authority_reference,
                           signing_method,signed_at,evidence_document_id,evidence_sha256,
                           verification_status,recorded_by
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        "b" * 32, company, draft["id"], 1,
                        "نماینده", "مدیرعامل", "authority-001",
                        "manual", datetime.now(timezone.utc).isoformat(),
                        draft_copy["id"], draft_copy["sha256"],
                        "recorded_unverified", "test-bypass",
                    ),
                )

        approved = create_approved_contract(client, company, "SIG-APPROVED-001")
        unrelated_copy = upload_signed_copy(client, draft["id"], company)
        wrong_contract_document = client.post(
            f"/api/contracts/{approved['id']}/signatures?company_id={company}",
            json=signature_payload(unrelated_copy["id"]),
        )
        assert wrong_contract_document.status_code == 404

        approved_copy = upload_signed_copy(client, approved["id"], company)
        evidence = client.post(
            f"/api/contracts/{approved['id']}/signatures?company_id={company}",
            json=signature_payload(approved_copy["id"]),
        )
        assert evidence.status_code == 201, evidence.text

        # The legacy lifecycle status must not bypass the archive evidence/review gate.
        with connect() as db:
            with pytest.raises(Exception, match="legacy status-based archive is disabled"):
                db.execute(
                    "UPDATE contracts SET status='archived' WHERE id=?",
                    (approved["id"],),
                )

        blocked_without_review = client.post(
            f"/api/contracts/{approved['id']}/transition?target=archived&company_id={company}"
        )
        assert blocked_without_review.status_code == 409
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contracts SET archive_status='archived' WHERE id=?",
                    (approved["id"],),
                )

        reviewer_email = "signature-archive-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Archive Reviewer", "Signature-Archive-Password-2026",
            company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Signature-Archive-Password-2026"
        })
        assert login.status_code == 200, login.text
        reviewed = client.post(
            f"/api/contracts/{approved['id']}/signatures/{evidence.json()['id']}/review?company_id={company}",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
            json={"decision": "accepted", "review_note": "مدرک امضا تأیید شد"},
        )
        assert reviewed.status_code == 200, reviewed.text
        archived = client.post(
            f"/api/contracts/{approved['id']}/transition?target=archived&company_id={company}"
        )
        assert archived.status_code == 200, archived.text
        cannot_register_after_archive = client.post(
            f"/api/contracts/{approved['id']}/signatures?company_id={company}",
            json=signature_payload(approved_copy["id"]),
        )
        assert cannot_register_after_archive.status_code == 409



def test_archive_readiness_reports_blockers_and_recomputes_after_independent_review(
    monkeypatch, tmp_path
):
    """Readiness is tenant-scoped and tracks the latest independent review."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "archive-readiness-company"

    with TestClient(app) as client:
        draft = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "ARCHIVE-READINESS-001",
            "title": "قرارداد کنترل آمادگی بایگانی",
        })
        assert draft.status_code == 201, draft.text
        draft_id = draft.json()["id"]
        draft_readiness = client.get(
            f"/api/contracts/{draft_id}/archive-readiness?company_id={company}"
        )
        assert draft_readiness.status_code == 200
        assert {item["code"] for item in draft_readiness.json()["blockers"]} == {
            "contract_not_approved",
            "approved_version_not_current",
            "approval_stages_incomplete",
            "signature_evidence_missing",
        }

        contract = create_approved_contract(client, company, "ARCHIVE-READINESS-002")
        contract_id = contract["id"]

        specialist_email = "archive-readiness-specialist@example.com"
        specialist_password = "Archive-Readiness-Specialist-Password"
        create_user_membership(
            specialist_email, "Archive Readiness Specialist",
            specialist_password, company, "specialist"
        )
        specialist_login = client.post("/api/auth/login", json={
            "email": specialist_email, "password": specialist_password
        })
        assert specialist_login.status_code == 200
        denied = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}",
            headers={"Authorization": "Bearer " + specialist_login.json()["access_token"]},
        )
        assert denied.status_code == 403
        wrong_company = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id=other-company"
        )
        assert wrong_company.status_code == 404

        missing = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        ).json()
        assert missing["ready"] is False
        assert "signature_evidence_missing" in {item["code"] for item in missing["blockers"]}

        signed_copy = upload_signed_copy(client, contract_id, company)
        evidence = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert evidence.status_code == 201, evidence.text
        pending = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        ).json()
        assert pending["ready"] is False
        assert pending["pending_count"] == 1
        assert "signature_review_pending" in {item["code"] for item in pending["blockers"]}

        reviewers = []
        for number in (1, 2):
            email = f"archive-readiness-reviewer-{number}@example.com"
            password = f"Archive-Readiness-Password-{number}"
            create_user_membership(
                email, f"Archive Readiness Reviewer {number}", password,
                company, "manager"
            )
            login = client.post("/api/auth/login", json={
                "email": email, "password": password
            })
            assert login.status_code == 200
            reviewers.append({"Authorization": "Bearer " + login.json()["access_token"]})

        evidence_id = evidence.json()["id"]
        rejected = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence_id}/review?company_id={company}",
            headers=reviewers[0],
            json={"decision": "rejected", "review_note": "نیازمند رسیدگی مجدد"},
        )
        assert rejected.status_code == 200, rejected.text
        rejected_state = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        ).json()
        assert rejected_state["rejected_count"] == 1
        assert "signature_review_rejected" in {
            item["code"] for item in rejected_state["blockers"]
        }

        accepted = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence_id}/review?company_id={company}",
            headers=reviewers[1],
            json={"decision": "accepted", "review_note": "مدرک و نسخه تطبیق داده شد"},
        )
        assert accepted.status_code == 200, accepted.text
        ready = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        ).json()
        assert ready["ready"] is True
        assert ready["blockers"] == []
        assert ready["accepted_count"] == 1
        assert ready["signature_evidence"][0]["review_status"] == "accepted"

        archived = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived&company_id={company}"
        )
        assert archived.status_code == 200, archived.text
        after_archive = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        ).json()
        assert after_archive["ready"] is False
        assert "already_archived" in {
            item["code"] for item in after_archive["blockers"]
        }


def test_signature_evidence_requires_timezone_and_rejects_non_pdf_or_image(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-validation"

    with TestClient(app) as client:
        contract = create_approved_contract(client, company, "SIG-VALID-001")
        payload = signature_payload("missing-document")
        payload["signed_at"] = "2026-12-08T12:00:00"
        no_timezone = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=payload,
        )
        assert no_timezone.status_code == 422

        png_copy = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id={company}",
            files={"file": ("signed-copy.png", b"\x89PNG\r\n\x1a\nEvidence", "image/png")},
        )
        assert png_copy.status_code == 201
        valid = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=signature_payload(png_copy.json()["id"]),
        )
        assert valid.status_code == 201



def test_archive_requires_all_three_stage_approval_ledger_rows_even_when_status_is_spoofed(
    monkeypatch, tmp_path
):
    """Database and API gates must reject status-only approval without stage evidence."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "archive-stage-ledger-gate"

    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "ARCHIVE-STAGE-GATE-001",
            "title": "قرارداد آزمون جلوگیری از دور زدن تأییدها",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        # Simulate a direct SQL caller that changes the convenience status columns
        # without creating the three append-only approval decisions.
        with connect() as db:
            db.execute(
                """UPDATE contracts
                   SET status='approved',approved_version=current_version
                   WHERE id=? AND company_id=?""",
                (contract_id, company),
            )
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contract_approvals WHERE contract_id=?",
                (contract_id,),
            ).fetchone()["n"] == 0

        signed_copy = upload_signed_copy(client, contract_id, company)
        evidence = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert evidence.status_code == 201, evidence.text

        reviewer_email = "archive-stage-reviewer@example.com"
        reviewer_password = "Archive-Stage-Reviewer-Password-2026"
        create_user_membership(
            reviewer_email, "Archive Stage Reviewer", reviewer_password,
            company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": reviewer_password
        })
        assert login.status_code == 200, login.text
        reviewer_headers = {
            "Authorization": "Bearer " + login.json()["access_token"]
        }
        reviewed = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence.json()['id']}/review?company_id={company}",
            headers=reviewer_headers,
            json={"decision": "accepted", "review_note": "مدرک امضا بررسی شد"},
        )
        assert reviewed.status_code == 200, reviewed.text

        readiness = client.get(
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        )
        assert readiness.status_code == 200, readiness.text
        ready = readiness.json()
        assert ready["ready"] is False
        assert ready["missing_approval_stages"] == ["legal", "finance", "executive"]
        assert "approval_stages_incomplete" in {
            item["code"] for item in ready["blockers"]
        }
        assert ready["accepted_count"] == 1

        # The API gives a controlled 409 rather than relying on a database 500.
        api_archive = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived&company_id={company}"
        )
        assert api_archive.status_code == 409, api_archive.text
        assert "legal" in api_archive.json()["detail"]

        # A caller bypassing the API still cannot flip archive_status directly.
        with pytest.raises(sqlite3.IntegrityError, match="legal, finance, and executive"):
            with connect() as db:
                db.execute(
                    "UPDATE contracts SET archive_status='archived' WHERE id=? AND company_id=?",
                    (contract_id, company),
                )
        with connect() as db:
            state = db.execute(
                """SELECT status,approved_version,current_version,archive_status
                   FROM contracts WHERE id=? AND company_id=?""",
                (contract_id, company),
            ).fetchone()
            assert state["status"] == "approved"
            assert state["approved_version"] == state["current_version"]
            assert state["archive_status"] == "active"


def test_archive_requires_latest_independent_review_for_every_signature_evidence_item(
    monkeypatch, tmp_path
):
    """Every signed-copy evidence item must have a latest accepted independent review."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "archive-all-signature-evidence"

    with TestClient(app) as client:
        contract = create_approved_contract(client, company, "ARCHIVE-ALL-001")

        signed_copies = []
        for number in (1, 2):
            response = client.post(
                f"/api/contracts/{contract['id']}/documents?company_id={company}",
                files={
                    "file": (
                        f"signed-copy-{number}.pdf",
                        f"%PDF-1.7\\nSigned agreement evidence {number}\\n".encode(),
                        "application/pdf",
                    )
                },
            )
            assert response.status_code == 201, response.text
            signed_copies.append(response.json())

        evidence_items = []
        for number, document in enumerate(signed_copies, start=1):
            payload = signature_payload(document["id"])
            payload["signer_name"] = f"نماینده امضاکننده {number}"
            payload["authority_reference"] = f"مصوبه-اختیار-ARCHIVE-{number:03d}"
            response = client.post(
                f"/api/contracts/{contract['id']}/signatures?company_id={company}",
                json=payload,
            )
            assert response.status_code == 201, response.text
            evidence_items.append(response.json())

        def reviewer_headers(number: int):
            email = f"archive-evidence-reviewer-{number}@example.com"
            password = f"Archive-Evidence-Password-{number}-2026"
            create_user_membership(
                email, f"Archive Evidence Reviewer {number}", password,
                company, "manager"
            )
            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            assert login.status_code == 200, login.text
            return {"Authorization": "Bearer " + login.json()["access_token"]}

        first_reviewer = reviewer_headers(1)
        first_review = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence_items[0]['id']}/review"
            f"?company_id={company}",
            headers=first_reviewer,
            json={"decision": "accepted", "review_note": "مدرک اول با نسخه مصوب تطبیق شد"},
        )
        assert first_review.status_code == 200, first_review.text

        partially_reviewed = client.get(
            f"/api/contracts/{contract['id']}/archive-readiness?company_id={company}"
        )
        assert partially_reviewed.status_code == 200
        partial_state = partially_reviewed.json()
        assert partial_state["ready"] is False
        assert partial_state["accepted_count"] == 1
        assert partial_state["pending_count"] == 1
        blocked = client.post(
            f"/api/contracts/{contract['id']}/transition?target=archived&company_id={company}"
        )
        assert blocked.status_code == 409

        second_reviewer = reviewer_headers(2)
        second_review = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence_items[1]['id']}/review"
            f"?company_id={company}",
            headers=second_reviewer,
            json={"decision": "accepted", "review_note": "مدرک دوم با نسخه مصوب تطبیق شد"},
        )
        assert second_review.status_code == 200, second_review.text
        ready = client.get(
            f"/api/contracts/{contract['id']}/archive-readiness?company_id={company}"
        ).json()
        assert ready["ready"] is True
        assert ready["accepted_count"] == 2
        assert ready["pending_count"] == 0
        assert ready["rejected_count"] == 0

        # A newer independent rejection supersedes an older acceptance and closes the gate.
        third_reviewer = reviewer_headers(3)
        superseding_rejection = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence_items[0]['id']}/review"
            f"?company_id={company}",
            headers=third_reviewer,
            json={"decision": "rejected", "review_note": "مدرک اول نیازمند اصلاح است"},
        )
        assert superseding_rejection.status_code == 200, superseding_rejection.text
        rejected_state = client.get(
            f"/api/contracts/{contract['id']}/archive-readiness?company_id={company}"
        ).json()
        assert rejected_state["ready"] is False
        assert rejected_state["accepted_count"] == 1
        assert rejected_state["rejected_count"] == 1
        rejected_archive = client.post(
            f"/api/contracts/{contract['id']}/transition?target=archived&company_id={company}"
        )
        assert rejected_archive.status_code == 409

        fourth_reviewer = reviewer_headers(4)
        final_acceptance = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence_items[0]['id']}/review"
            f"?company_id={company}",
            headers=fourth_reviewer,
            json={"decision": "accepted", "review_note": "مدرک اصلاح و مجدداً تأیید شد"},
        )
        assert final_acceptance.status_code == 200, final_acceptance.text
        final_state = client.get(
            f"/api/contracts/{contract['id']}/archive-readiness?company_id={company}"
        ).json()
        assert final_state["ready"] is True
        assert final_state["accepted_count"] == 2
        assert final_state["pending_count"] == 0
        assert final_state["rejected_count"] == 0

        archived = client.post(
            f"/api/contracts/{contract['id']}/transition?target=archived&company_id={company}"
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["archive_status"] == "archived"


def test_signature_review_and_archive_are_idempotent_and_replay_after_archive(
    monkeypatch, tmp_path
):
    """Committed review/archive retries replay exactly once without weakening gates."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-idempotency"

    with TestClient(app) as client:
        contract = create_approved_contract(client, company, "SIG-IDEM-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)
        signature_author_email = "signature-idem-author@example.com"
        signature_author_password = "Signature-Idempotency-Author-Password-2026!"
        create_user_membership(
            signature_author_email, "Signature Idempotency Author", signature_author_password,
            company, "manager"
        )
        monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
        signature_author_login = client.post("/api/auth/login", json={
            "email": signature_author_email, "password": signature_author_password
        })
        assert signature_author_login.status_code == 200, signature_author_login.text
        signature_headers = {
            "Authorization": "Bearer " + signature_author_login.json()["access_token"],
            "Idempotency-Key": "signature-evidence-create-idempotency-0001",
        }
        signature_url = (
            f"/api/contracts/{contract['id']}/signatures?company_id={company}"
            f"&expected_current_version={contract['current_version']}"
        )
        signature_payload_value = signature_payload(signed_copy["id"])
        evidence = client.post(
            signature_url, headers=signature_headers, json=signature_payload_value
        )
        assert evidence.status_code == 201, evidence.text
        evidence_replay = client.post(
            signature_url, headers=signature_headers, json=signature_payload_value
        )
        assert evidence_replay.status_code == 201, evidence_replay.text
        assert evidence_replay.headers.get("idempotency-replayed") == "true"
        assert evidence_replay.json() == evidence.json()

        reviewer_email = "signature-idem-reviewer@example.com"
        reviewer_password = "Signature-Idempotency-Password-2026!"
        create_user_membership(
            reviewer_email, "Signature Idempotency Reviewer", reviewer_password,
            company, "manager"
        )
        monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": reviewer_password
        })
        assert login.status_code == 200, login.text
        reviewer_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        review_url = (
            f"/api/contracts/{contract['id']}/signatures/{evidence.json()['id']}"
            f"/review?company_id={company}"
        )
        review_headers = {
            **reviewer_headers,
            "Idempotency-Key": "signature-review-idempotency-0001",
        }
        review_payload = {
            "decision": "accepted",
            "review_note": "مدرک با نسخه مصوب تطبیق داده شد",
        }

        first_review = client.post(review_url, headers=review_headers, json=review_payload)
        assert first_review.status_code == 200, first_review.text
        assert first_review.json()["review_status"] == "accepted"
        review_replay = client.post(review_url, headers=review_headers, json=review_payload)
        assert review_replay.status_code == 200, review_replay.text
        assert review_replay.headers.get("idempotency-replayed") == "true"
        assert review_replay.json() == first_review.json()

        review_mismatch = client.post(
            review_url,
            headers=review_headers,
            json={**review_payload, "review_note": "توضیح متفاوت"},
        )
        assert review_mismatch.status_code == 409, review_mismatch.text

        archive_version = int(contract["current_version"])
        archive_url = (
            f"/api/contracts/{contract['id']}/transition"
            f"?target=archived&company_id={company}"
            f"&expected_current_version={archive_version}"
        )
        archive_headers = {
            **reviewer_headers,
            "Idempotency-Key": "signature-archive-idempotency-0001",
        }
        first_archive = client.post(archive_url, headers=archive_headers)
        assert first_archive.status_code == 200, first_archive.text
        assert first_archive.json()["archive_status"] == "archived"
        archive_replay = client.post(archive_url, headers=archive_headers)
        assert archive_replay.status_code == 200, archive_replay.text
        assert archive_replay.headers.get("idempotency-replayed") == "true"
        assert archive_replay.json() == first_archive.json()

        # Both the original registration and its review remain replayable after archive.
        evidence_after_archive = client.post(
            signature_url, headers=signature_headers, json=signature_payload_value
        )
        assert evidence_after_archive.status_code == 201, evidence_after_archive.text
        assert evidence_after_archive.headers.get("idempotency-replayed") == "true"
        assert evidence_after_archive.json() == evidence.json()

        review_after_archive = client.post(
            review_url, headers=review_headers, json=review_payload
        )
        assert review_after_archive.status_code == 200, review_after_archive.text
        assert review_after_archive.headers.get("idempotency-replayed") == "true"
        assert review_after_archive.json() == first_review.json()

        # New work is still blocked after archive; idempotency does not bypass lifecycle gates.
        new_review = client.post(
            review_url,
            headers={
                **reviewer_headers,
                "Idempotency-Key": "signature-review-new-action-0001",
            },
            json=review_payload,
        )
        assert new_review.status_code == 409, new_review.text
        new_archive = client.post(
            archive_url,
            headers={
                **reviewer_headers,
                "Idempotency-Key": "signature-archive-new-action-0001",
            },
        )
        assert new_archive.status_code == 409, new_archive.text

        with connect() as db:
            signature_count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_signatures WHERE id=?",
                (evidence.json()["id"],),
            ).fetchone()["total"]
            signature_audit_count = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='contract_signature'
                     AND entity_id=? AND action='contract.signature_evidence_recorded'""",
                (company, evidence.json()["id"]),
            ).fetchone()["total"]
            review_count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_signature_reviews WHERE signature_id=?",
                (evidence.json()["id"],),
            ).fetchone()["total"]
            review_audit_count = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='contract_signature'
                     AND entity_id=? AND action='contract.signature_evidence_reviewed'""",
                (company, evidence.json()["id"]),
            ).fetchone()["total"]
            archive_audit_count = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.archived'""",
                (company, str(contract["id"])),
            ).fetchone()["total"]
        assert signature_count == 1
        assert signature_audit_count == 1
        assert review_count == 1
        assert review_audit_count == 1
        assert archive_audit_count == 1


def test_signature_evidence_registration_is_version_pinned_and_idempotent(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-create-idempotency"
    key = "signature-evidence-create-idempotent-0001"

    with TestClient(app) as client:
        contract = create_approved_contract(client, company, "SIG-IDEM-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)
        payload = signature_payload(signed_copy["id"])
        base_url = f"/api/contracts/{contract['id']}/signatures?company_id={company}"
        headers = {"Idempotency-Key": key}

        missing_version = client.post(base_url, headers=headers, json=payload)
        assert missing_version.status_code == 422, missing_version.text

        stale_version = client.post(
            base_url + "&expected_current_version=2", headers=headers, json=payload
        )
        assert stale_version.status_code == 409, stale_version.text

        first = client.post(
            base_url + "&expected_current_version=1", headers=headers, json=payload
        )
        assert first.status_code == 201, first.text
        assert first.headers.get("idempotency-replayed") is None

        replay = client.post(
            base_url + "&expected_current_version=1", headers=headers, json=payload
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        payload_changed = {**payload, "authority_reference": "different-board-resolution"}
        conflict = client.post(
            base_url + "&expected_current_version=1",
            headers=headers,
            json=payload_changed,
        )
        assert conflict.status_code == 409, conflict.text

        with connect() as db:
            signature_count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_signatures WHERE company_id=? AND contract_id=?",
                (company, contract["id"]),
            ).fetchone()["total"]
            idempotency_count = db.execute(
                """SELECT COUNT(*) AS total FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.signature_evidence.record'
                     AND idempotency_key=?""",
                (company, key),
            ).fetchone()["total"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='contract_signature'
                     AND entity_id=? AND action='contract.signature_evidence_recorded'""",
                (company, first.json()["id"]),
            ).fetchone()["total"]

        assert signature_count == 1
        assert idempotency_count == 1
        assert audit_count == 1


def test_new_version_invalidates_previous_signature_review_and_archive_eligibility(
    monkeypatch, tmp_path
):
    """A v1 approval/signature must never satisfy the archive gate for v2."""
    configure_document_store(monkeypatch, tmp_path / "version-pinned-encrypted-store")
    company = "signature-version-pinning-company"

    reviewer_email = "signature-version-pinning-reviewer@example.com"
    reviewer_password = "Signature-Version-Pinning-Reviewer-2026!"
    with TestClient(app) as client:
        create_user_membership(
            reviewer_email,
            "Signature Version Reviewer",
            reviewer_password,
            company,
            "manager",
        )
        contract = create_approved_contract(client, company, "SIG-VERSION-PIN-001")
        contract_id = contract["id"]
        readiness_url = (
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        )

        # Complete the first version's signed-copy and independent-review gates.
        v1_document = upload_signed_copy(client, contract_id, company)
        v1_signature = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=1",
            headers={"Idempotency-Key": "signature-v1-record-key-0001"},
            json=signature_payload(v1_document["id"]),
        )
        assert v1_signature.status_code == 201, v1_signature.text

        reviewer_login = client.post(
            "/api/auth/login",
            json={"email": reviewer_email, "password": reviewer_password},
        )
        assert reviewer_login.status_code == 200, reviewer_login.text
        reviewer_headers = {
            "Authorization": "Bearer " + reviewer_login.json()["access_token"]
        }
        v1_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v1_signature.json()['id']}"
            f"/review?company_id={company}",
            headers=reviewer_headers,
            json={
                "decision": "accepted",
                "review_note": "مدرک نسخه اول با نسخه تأییدشده تطبیق داده شد",
            },
        )
        assert v1_review.status_code == 200, v1_review.text
        assert v1_review.json()["review_status"] == "accepted"
        v1_readiness = client.get(readiness_url)
        assert v1_readiness.status_code == 200, v1_readiness.text
        assert v1_readiness.json()["ready"] is True
        assert v1_readiness.json()["current_version"] == 1
        assert v1_readiness.json()["accepted_count"] == 1

        # A content revision must reset approval and pin the next archive check
        # to v2. The v1 evidence and review remain immutable historical records.
        v2 = client.post(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers={"Idempotency-Key": "signature-v2-create-key-0001"},
            json={
                "title": "نسخه دوم قرارداد پس از اصلاح تعهدات",
                "body": "متن نسخه دوم؛ اصلاح تعهدات و مدت قرارداد",
                "created_by": "untrusted-dashboard-value",
            },
        )
        assert v2.status_code == 201, v2.text
        assert v2.json()["version_number"] == 2

        changed = client.get(readiness_url)
        assert changed.status_code == 200, changed.text
        changed_body = changed.json()
        blockers = {item["code"] for item in changed_body["blockers"]}
        assert changed_body["ready"] is False
        assert changed_body["current_version"] == 2
        assert changed_body["approved_version"] is None
        assert changed_body["signature_count"] == 0
        assert changed_body["accepted_count"] == 0
        assert {
            "contract_not_approved",
            "approved_version_not_current",
            "signature_evidence_missing",
        } <= blockers

        history = client.get(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
        )
        assert history.status_code == 200, history.text
        old_rows = [row for row in history.json() if row["id"] == v1_signature.json()["id"]]
        assert len(old_rows) == 1
        assert old_rows[0]["version_number"] == 1
        assert old_rows[0]["current_version_number"] == 2
        assert old_rows[0]["review_status"] == "accepted"

        # No old-version evidence can authorize archival while v2 is a draft.
        early_archive = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived"
            f"&company_id={company}&expected_current_version=2",
            headers={"Idempotency-Key": "signature-v2-archive-key-0001"},
        )
        assert early_archive.status_code == 409, early_archive.text

        # Re-approve v2 with its own ordered approval cycle.
        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=2"
        )
        assert submitted.status_code == 200, submitted.text
        for stage in ("legal", "finance", "executive"):
            decision = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id={company}&version_number=2",
                json={
                    "stage": stage,
                    "approver_id": f"{stage}-version-two-reviewer",
                    "decision": "approved",
                    "comment": "نسخه دوم بررسی شد",
                },
            )
            assert decision.status_code == 200, decision.text
        approved = client.get(f"/api/contracts?company_id={company}")
        assert approved.status_code == 200, approved.text
        current = next(row for row in approved.json() if row["id"] == contract_id)
        assert current["status"] == "approved"
        assert current["current_version"] == 2
        assert current["approved_version"] == 2

        # Retrying a new review against v1 must fail; it is not a review of v2.
        stale_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v1_signature.json()['id']}"
            f"/review?company_id={company}",
            headers={**reviewer_headers, "Idempotency-Key": "signature-v1-stale-review-0001"},
            json={
                "decision": "accepted",
                "review_note": "تلاش برای استفاده مجدد از بررسی نسخه قدیمی",
            },
        )
        assert stale_review.status_code == 409, stale_review.text

        # A v1 signed-copy document cannot be registered as v2 evidence.
        stale_document = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=2",
            headers={"Idempotency-Key": "signature-v2-stale-doc-key-0001"},
            json=signature_payload(v1_document["id"]),
        )
        assert stale_document.status_code == 404, stale_document.text

        # Only a document uploaded against v2 can satisfy the new evidence gate.
        v2_document = upload_signed_copy(client, contract_id, company)
        v2_payload = signature_payload(v2_document["id"])
        v2_payload["signer_name"] = "نماینده مجاز نسخه دوم"
        v2_signature = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=2",
            headers={"Idempotency-Key": "signature-v2-record-key-0001"},
            json=v2_payload,
        )
        assert v2_signature.status_code == 201, v2_signature.text
        v2_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v2_signature.json()['id']}"
            f"/review?company_id={company}",
            headers=reviewer_headers,
            json={
                "decision": "accepted",
                "review_note": "مدرک نسخه دوم با نسخه تأییدشده تطبیق داده شد",
            },
        )
        assert v2_review.status_code == 200, v2_review.text

        final_readiness = client.get(readiness_url)
        assert final_readiness.status_code == 200, final_readiness.text
        assert final_readiness.json()["ready"] is True
        assert final_readiness.json()["current_version"] == 2
        assert final_readiness.json()["approved_version"] == 2
        assert final_readiness.json()["signature_count"] == 1
        assert final_readiness.json()["accepted_count"] == 1
        assert final_readiness.json()["blockers"] == []

        archived = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived"
            f"&company_id={company}&expected_current_version=2",
            headers={"Idempotency-Key": "signature-v2-archive-key-0002"},
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["archive_status"] == "archived"
        assert archived.json()["current_version"] == 2
        assert archived.json()["approved_version"] == 2


def test_archive_audit_failure_rolls_back_archive_and_idempotency_claim(
    monkeypatch, tmp_path
):
    """A contract must not become archived unless its audit event commits."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "archive-audit-outage"
    key = "archive-audit-outage-idempotency-0001"

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_approved_contract(client, company, "ARCHIVE-AUDIT-OUTAGE-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)
        evidence = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert evidence.status_code == 201, evidence.text

        reviewer_email = "archive-audit-reviewer@example.com"
        reviewer_password = "Archive-Audit-Reviewer-Password-2026"
        create_user_membership(
            reviewer_email, "Archive Audit Reviewer", reviewer_password,
            company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": reviewer_password
        })
        assert login.status_code == 200, login.text
        reviewer_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        reviewed = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence.json()['id']}/review?company_id={company}",
            headers=reviewer_headers,
            json={"decision": "accepted", "review_note": "مدرک امضا بررسی شد"},
        )
        assert reviewed.status_code == 200, reviewed.text

        def fail_archive_audit(*_args, **_kwargs):
            raise OSError("simulated archive audit store outage")

        # The route imports this function at call time, so this simulates a
        # failure at the final governance-evidence write after all gates pass.
        monkeypatch.setattr("app.audit.write_audit", fail_archive_audit)
        response = client.post(
            f"/api/contracts/{contract['id']}/transition?target=archived&company_id={company}"
            f"&expected_current_version={contract['current_version']}",
            headers={"Idempotency-Key": key},
        )
        assert response.status_code == 503, response.text
        assert "بایگانی قرارداد انجام نشد" in response.json()["detail"]
        assert "simulated archive audit store outage" not in response.text

        with connect() as db:
            state = db.execute(
                "SELECT archive_status,status,current_version FROM contracts "
                "WHERE id=? AND company_id=?",
                (contract["id"], company),
            ).fetchone()
            archive_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.archived'""",
                (company, str(contract["id"])),
            ).fetchone()["n"]
            idempotency_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.archive'
                     AND idempotency_key=?""",
                (company, key),
            ).fetchone()["n"]

        assert state["archive_status"] == "active"
        assert state["status"] == "approved"
        assert state["current_version"] == contract["current_version"]
        assert archive_audits == 0
        assert idempotency_count == 0



def _raise_signature_audit_outage(*_args, **_kwargs):
    raise OSError("simulated signature audit store outage")


def test_signature_evidence_recording_rolls_back_when_audit_fails(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-audit-outage"

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_approved_contract(client, company, "SIG-AUDIT-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)
        idempotency_key = "signature-audit-create-failure-001"

        monkeypatch.setattr("app.audit.write_audit", _raise_signature_audit_outage)
        response = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}"
            f"&expected_current_version={contract['current_version']}",
            headers={"Idempotency-Key": idempotency_key},
            json=signature_payload(signed_copy["id"]),
        )

        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated signature audit store outage" not in response.text

        with connect() as db:
            evidence_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_signatures WHERE company_id=? AND contract_id=?",
                (company, contract["id"]),
            ).fetchone()["n"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_signature'
                     AND action='contract.signature_evidence_recorded'""",
                (company,),
            ).fetchone()["n"]
            idempotency_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.signature_evidence.record'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]

        assert evidence_count == 0
        assert audit_count == 0
        assert idempotency_count == 0


def test_signature_evidence_review_rolls_back_when_audit_fails(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    company = "signature-review-audit-outage"

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_approved_contract(client, company, "SIG-REVIEW-AUDIT-001")
        signed_copy = upload_signed_copy(client, contract["id"], company)
        evidence_response = client.post(
            f"/api/contracts/{contract['id']}/signatures?company_id={company}",
            json=signature_payload(signed_copy["id"]),
        )
        assert evidence_response.status_code == 201, evidence_response.text
        evidence_id = evidence_response.json()["id"]

        reviewer_email = "signature-audit-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Signature Audit Reviewer",
            "Signature-Audit-Reviewer-Password-2026", company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Signature-Audit-Reviewer-Password-2026"
        })
        assert login.status_code == 200, login.text
        headers = {
            "Authorization": "Bearer " + login.json()["access_token"],
            "Idempotency-Key": "signature-review-audit-failure-001",
        }

        monkeypatch.setattr("app.audit.write_audit", _raise_signature_audit_outage)
        response = client.post(
            f"/api/contracts/{contract['id']}/signatures/{evidence_id}/review?company_id={company}",
            headers=headers,
            json={"decision": "accepted", "review_note": "بررسی برای آزمون اختلال ممیزی"},
        )

        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated signature audit store outage" not in response.text

        with connect() as db:
            reviews = db.execute(
                "SELECT COUNT(*) AS n FROM contract_signature_reviews WHERE signature_id=?",
                (evidence_id,),
            ).fetchone()["n"]
            audit_count = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_signature'
                     AND entity_id=? AND action='contract.signature_evidence_reviewed'""",
                (company, evidence_id),
            ).fetchone()["n"]
            idempotency_count = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.signature_evidence.review'
                     AND idempotency_key=?""",
                (company, "signature-review-audit-failure-001"),
            ).fetchone()["n"]

        assert reviews == 0
        assert audit_count == 0
        assert idempotency_count == 0
