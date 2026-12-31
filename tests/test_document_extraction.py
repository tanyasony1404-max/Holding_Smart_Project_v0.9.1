from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.document_extraction import (
    claim_document_extraction_job,
    complete_document_extraction_job,
    fail_document_extraction_job,
    get_approved_document_extraction_text,
)
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _configure_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def _create_document(client: TestClient, company: str):
    contract_response = client.post(
        "/api/contracts",
        json={
            "company_id": company,
            "contract_number": "OCR-001",
            "title": "قرارداد دارای سند برای OCR",
        },
    )
    assert contract_response.status_code == 201, contract_response.text
    contract = contract_response.json()
    source = b"%PDF-1.7\nConfidential source bytes\n"
    uploaded = client.post(
        f"/api/contracts/{contract['id']}/documents?company_id={company}",
        files={"file": ("contract.pdf", source, "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    return contract, uploaded.json(), source


def _enqueue(client, contract, document, company, key="ocr-idempotency-0001", languages="fas+eng"):
    return client.post(
        f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs?company_id={company}",
        headers={"Idempotency-Key": key},
        json={"languages": languages},
    )


def test_extraction_job_queue_is_company_scoped_and_idempotent(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted")
    company = "ocr-queue-" + hashlib.sha256(b"company").hexdigest()[:8]

    with TestClient(app) as client:
        contract, document, _ = _create_document(client, company)
        queued = _enqueue(client, contract, document, company)
        assert queued.status_code == 202, queued.text
        body = queued.json()
        assert body["state"] == "QUEUED"
        assert body["engine_id"] == "tesseract"
        assert body["languages"] == "fas+eng"
        assert body["source_sha256"] == document["sha256"]
        assert body["idempotent_replay"] is False
        assert "extracted_text" not in body

        replay = _enqueue(client, contract, document, company)
        assert replay.status_code == 202, replay.text
        assert replay.json()["id"] == body["id"]
        assert replay.json()["idempotent_replay"] is True

        changed_payload = _enqueue(
            client, contract, document, company,
            key="ocr-idempotency-0001", languages="eng",
        )
        assert changed_payload.status_code == 409

        listed = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs?company_id={company}"
        )
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert "extracted_text" not in listed.json()[0]

        other_company = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs?company_id=other-ocr-company"
        )
        assert other_company.status_code == 404


def test_extraction_lease_result_provenance_and_human_approval(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted")
    company = "ocr-review-" + hashlib.sha256(b"review").hexdigest()[:8]

    with TestClient(app) as client:
        contract, document, _ = _create_document(client, company)
        queued = _enqueue(client, contract, document, company)
        assert queued.status_code == 202, queued.text
        job_id = queued.json()["id"]

        claim = claim_document_extraction_job(
            company_id=company, job_id=job_id, worker_id="ocr-worker-01"
        )
        assert claim is not None
        assert claim["state"] == "RUNNING"
        assert claim["attempt_count"] == 1
        assert claim["lease_owner"] == "ocr-worker-01"

        text_value = "متن استخراج‌شده قرارداد\nSupplier obligation: deliver goods."
        completed = complete_document_extraction_job(
            company_id=company,
            job_id=job_id,
            worker_id="ocr-worker-01",
            engine_version="tesseract-test-5.3",
            extracted_text=text_value,
            pages_processed=2,
            average_confidence=91.25,
        )
        assert completed["state"] == "REVIEW_REQUIRED"
        assert completed["review_status"] == "PENDING"
        assert completed["extracted_text_sha256"] == hashlib.sha256(
            text_value.encode("utf-8")
        ).hexdigest()
        assert completed["source_sha256"] == document["sha256"]
        assert completed["engine_version"] == "tesseract-test-5.3"
        with connect() as db:
            stored = db.execute(
                """SELECT extracted_text_ciphertext FROM document_extraction_jobs
                   WHERE id=? AND company_id=?""",
                (job_id, company),
            ).fetchone()
            assert text_value.encode("utf-8") not in stored["extracted_text_ciphertext"]

        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{job_id}?company_id={company}"
        )
        assert detail.status_code == 200
        assert detail.json()["extracted_text"] == text_value

        approved = client.post(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{job_id}/review?company_id={company}",
            json={"decision": "approved", "corrected_text": text_value + "\nReviewed." , "note": "تطبیق انسانی انجام شد"},
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["review_status"] == "APPROVED"
        assert approved.json()["reviewed_text_sha256"] == hashlib.sha256(
            (text_value + "\nReviewed.").encode("utf-8")
        ).hexdigest()

        with connect() as db:
            stored_review = db.execute(
                """SELECT reviewed_text_ciphertext FROM document_extraction_jobs
                   WHERE id=? AND company_id=?""",
                (job_id, company),
            ).fetchone()
            assert (text_value + "\nReviewed.").encode("utf-8") not in stored_review["reviewed_text_ciphertext"]

        searchable = get_approved_document_extraction_text(
            company_id=company, document_id=document["id"]
        )
        assert searchable is not None
        assert searchable["reviewed_text"] == text_value + "\nReviewed."
        assert searchable["source_sha256"] == document["sha256"]

        second_review = client.post(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{job_id}/review?company_id={company}",
            json={"decision": "rejected", "note": "تغییر نظر بعدی مجاز نیست"},
        )
        assert second_review.status_code == 409

        downloaded = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/download?company_id={company}"
        )
        assert downloaded.status_code == 200
        assert downloaded.content == b"%PDF-1.7\nConfidential source bytes\n"


def test_extraction_worker_lease_reassignment_rejects_stale_worker(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted")
    company = "ocr-lease-" + hashlib.sha256(b"lease").hexdigest()[:8]

    with TestClient(app) as client:
        contract, document, _ = _create_document(client, company)
        queued = _enqueue(client, contract, document, company, key="ocr-lease-idempotency-01")
        assert queued.status_code == 202, queued.text
        job_id = queued.json()["id"]

        first = claim_document_extraction_job(
            company_id=company, job_id=job_id, worker_id="worker-old"
        )
        assert first["attempt_count"] == 1

        with connect() as db:
            db.execute(
                """UPDATE document_extraction_jobs
                   SET lease_expires_at='2000-01-01T00:00:00+00:00'
                   WHERE id=? AND company_id=?""",
                (job_id, company),
            )

        second = claim_document_extraction_job(
            company_id=company, job_id=job_id, worker_id="worker-new"
        )
        assert second["attempt_count"] == 2
        assert second["lease_owner"] == "worker-new"

        with pytest.raises(HTTPException) as stale_worker:
            complete_document_extraction_job(
                company_id=company,
                job_id=job_id,
                worker_id="worker-old",
                engine_version="tesseract-test",
                extracted_text="stale output",
                pages_processed=1,
                average_confidence=90,
            )
        assert stale_worker.value.status_code == 409

        fail_document_extraction_job(
            company_id=company,
            job_id=job_id,
            worker_id="worker-new",
            error_code="ENGINE_UNAVAILABLE",
        )
        row = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{job_id}?company_id={company}"
        )
        assert row.status_code == 200
        assert row.json()["state"] == "FAILED"
        assert row.json()["error_code"] == "ENGINE_UNAVAILABLE"


def test_extraction_provenance_identity_and_delete_are_protected(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted")
    company = "ocr-immutable-" + hashlib.sha256(b"immutable").hexdigest()[:8]

    with TestClient(app) as client:
        contract, document, _ = _create_document(client, company)
        queued = _enqueue(client, contract, document, company, key="ocr-immutable-idempotency")
        assert queued.status_code == 202, queued.text
        job_id = queued.json()["id"]

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE document_extraction_jobs SET source_sha256=? WHERE id=?",
                    ("0" * 64, job_id),
                )
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE document_extraction_jobs SET review_note=? WHERE id=?",
                    ("forged review", job_id),
                )
            with pytest.raises(Exception):
                db.execute(
                    """INSERT INTO document_extraction_jobs(
                           id,company_id,contract_id,version_number,document_id,
                           source_sha256,engine_id,languages,idempotency_key,
                           requested_by,state
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,'RUNNING')""",
                    (
                        "forged-running-job",company,contract["id"],1,
                        document["id"],document["sha256"],"tesseract","fas+eng",
                        "forged-running-key-0001","direct-sql",
                    ),
                )
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM document_extraction_jobs WHERE id=?",
                    (job_id,),
                )


def _raise_extraction_audit_outage(*args, **kwargs):
    raise OSError("simulated extraction audit store outage")


def test_extraction_job_enqueue_rolls_back_when_audit_fails(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted")
    company = "ocr-audit-outage"
    with TestClient(app, raise_server_exceptions=False) as client:
        contract, document, _ = _create_document(client, company)
        key = "ocr-queue-audit-failure-001"
        monkeypatch.setattr("app.audit.write_audit", _raise_extraction_audit_outage)
        response = _enqueue(client, contract, document, company, key=key)
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated extraction audit store outage" not in response.text
        with connect() as db:
            jobs = db.execute(
                """SELECT COUNT(*) AS n FROM document_extraction_jobs
                   WHERE company_id=? AND document_id=? AND idempotency_key=?""",
                (company, document["id"], key),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='document_extraction'
                     AND action='extraction_queued'""",
                (company,),
            ).fetchone()["n"]
        assert jobs == 0
        assert audits == 0
