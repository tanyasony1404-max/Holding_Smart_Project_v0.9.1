from __future__ import annotations

import base64
import io
import subprocess
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.database import DB_PATH, connect
from app.document_ocr_worker import OCRWorkerConfig, run_one_document_extraction_job
from app.main import app
from app import document_ocr_worker as worker


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _configure_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def _create_contract_document(client, company: str, *, filename: str, content: bytes, mime: str):
    contract_response = client.post(
        "/api/contracts",
        json={
            "company_id": company,
            "contract_number": "OCR-WORKER-001",
            "title": "قرارداد آزمون worker OCR",
        },
    )
    assert contract_response.status_code == 201, contract_response.text
    contract = contract_response.json()
    uploaded = client.post(
        f"/api/contracts/{contract['id']}/documents?company_id={company}",
        files={"file": (filename, content, mime)},
    )
    assert uploaded.status_code == 201, uploaded.text
    return contract, uploaded.json()


def _enqueue(client, contract, document, company, key="ocr-worker-idempotency-0001", language="fas+eng"):
    response = client.post(
        f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs?company_id={company}",
        headers={"Idempotency-Key": key},
        json={"languages": language},
    )
    assert response.status_code == 202, response.text
    return response.json()


def _make_png() -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (320, 120), "white")
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _completed(args, stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(args=args, returncode=returncode, stdout=stdout, stderr=stderr)


def _fake_engine(monkeypatch, *, tsv=None, languages="eng\nfas\nosd\n"):
    tesseract_commands = []
    png = _make_png()

    def fake_which(name):
        return {
            "fake-tesseract": "/fake/bin/tesseract",
            "fake-pdfinfo": "/fake/bin/pdfinfo",
            "fake-pdftoppm": "/fake/bin/pdftoppm",
        }.get(name)

    def fake_run(command, **kwargs):
        command = list(command)
        if command[-1] == "--version":
            return _completed(command, stdout="tesseract 5.4.1\n")
        if command[-1] == "--list-langs":
            return _completed(command, stdout="List of available languages (3):\n" + languages)
        if command[0].endswith("pdfinfo"):
            return _completed(
                command,
                stdout=(
                    "Pages:          2\n"
                    "Page    1 size: 612 x 792 pts (letter)\n"
                    "Page    2 size: 612 x 792 pts (letter)\n"
                ),
            )
        if command[0].endswith("pdftoppm"):
            prefix = Path(command[-1])
            Path(str(prefix) + ".png").write_bytes(png)
            return _completed(command)
        if command[-1] == "tsv":
            tesseract_commands.append(command)
            output = tsv or (
                "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t10\t10\t60\t20\t93.5\tقرارداد\n"
                "5\t1\t1\t1\t1\t2\t75\t10\t55\t20\t85.5\tتأمین\n"
            )
            return _completed(command, stdout=output)
        raise AssertionError(f"Unexpected subprocess command: {command!r}")

    monkeypatch.setattr(worker.shutil, "which", fake_which)
    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    return tesseract_commands


def test_image_ocr_worker_rechecks_source_and_records_encrypted_reviewable_result(
    monkeypatch, tmp_path
):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-image-company"
    with TestClient(app) as client:
        contract, document = _create_contract_document(
            client, company, filename="scan.png", content=_make_png(), mime="image/png"
        )
        queued = _enqueue(client, contract, document, company)
        commands = _fake_engine(monkeypatch)

        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-image-01",
            config=OCRWorkerConfig(tesseract_path="fake-tesseract"),
        )
        assert result == {"status": "completed", "job_id": queued["id"], "pages_processed": 1}
        assert len(commands) == 1
        assert commands[0][-1] == "tsv"
        assert "--psm" in commands[0]

        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{queued['id']}?company_id={company}"
        )
        assert detail.status_code == 200
        body = detail.json()
        assert body["state"] == "REVIEW_REQUIRED"
        assert body["review_status"] == "PENDING"
        assert body["engine_version"] == "5.4.1"
        assert body["pages_processed"] == 1
        assert body["average_confidence"] == pytest.approx(89.5)
        assert "قرارداد تأمین" in body["extracted_text"]

        with connect() as db:
            persisted = db.execute(
                """SELECT extracted_text_ciphertext FROM document_extraction_jobs
                   WHERE id=? AND company_id=?""",
                (queued["id"], company),
            ).fetchone()
            assert "قرارداد تأمین".encode("utf-8") not in persisted["extracted_text_ciphertext"]

        downloaded = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/download?company_id={company}"
        )
        assert downloaded.status_code == 200
        assert downloaded.content == _make_png()


def test_pdf_worker_renders_pages_with_poppler_and_records_page_count(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-pdf-company"
    source = b"%PDF-1.7\nminimal fixture for mocked Poppler renderer\n"
    with TestClient(app) as client:
        contract, document = _create_contract_document(
            client, company, filename="scan.pdf", content=source, mime="application/pdf"
        )
        queued = _enqueue(
            client, contract, document, company,
            key="ocr-worker-pdf-idempotency-0001",
        )
        commands = _fake_engine(monkeypatch)

        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-pdf-01",
            config=OCRWorkerConfig(
                tesseract_path="fake-tesseract",
                pdfinfo_path="fake-pdfinfo",
                pdftoppm_path="fake-pdftoppm",
            ),
        )
        assert result["status"] == "completed"
        assert result["job_id"] == queued["id"]
        assert result["pages_processed"] == 2
        assert len(commands) == 2

        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{queued['id']}?company_id={company}"
        )
        assert detail.status_code == 200
        assert detail.json()["pages_processed"] == 2
        assert detail.json()["state"] == "REVIEW_REQUIRED"

        downloaded = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/download?company_id={company}"
        )
        assert downloaded.content == source


def test_worker_fails_closed_when_required_persian_language_pack_is_missing(
    monkeypatch, tmp_path
):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-language-company"
    with TestClient(app) as client:
        contract, document = _create_contract_document(
            client, company, filename="scan.png", content=_make_png(), mime="image/png"
        )
        queued = _enqueue(
            client, contract, document, company,
            key="ocr-worker-language-idempotency-01",
            language="fas+eng",
        )
        _fake_engine(monkeypatch, languages="eng\nosd\n")
        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-language-01",
            config=OCRWorkerConfig(tesseract_path="fake-tesseract"),
        )
        assert result["status"] == "failed"
        assert result["error_code"] == "LANGUAGE_PACK_MISSING"

        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{queued['id']}?company_id={company}"
        )
        assert detail.status_code == 200
        assert detail.json()["state"] == "FAILED"
        assert detail.json()["error_code"] == "LANGUAGE_PACK_MISSING"


def test_pdf_page_limit_stops_before_rendering(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-page-limit-company"
    source = b"%PDF-1.7\nminimal fixture\n"
    with TestClient(app) as client:
        contract, document = _create_contract_document(
            client, company, filename="large.pdf", content=source, mime="application/pdf"
        )
        queued = _enqueue(
            client, contract, document, company,
            key="ocr-worker-page-limit-idempotency-01",
        )
        calls = []

        def fake_which(name):
            return {
                "fake-tesseract": "/fake/bin/tesseract",
                "fake-pdfinfo": "/fake/bin/pdfinfo",
                "fake-pdftoppm": "/fake/bin/pdftoppm",
            }.get(name)

        def fake_run(command, **kwargs):
            command = list(command)
            calls.append(command)
            if command[-1] == "--version":
                return _completed(command, stdout="tesseract 5.4.1\n")
            if command[-1] == "--list-langs":
                return _completed(command, stdout="List of available languages (2):\neng\nfas\n")
            if command[0].endswith("pdfinfo"):
                return _completed(
                    command,
                    stdout=(
                        "Pages: 3\n"
                        "Page    1 size: 612 x 792 pts\n"
                        "Page    2 size: 612 x 792 pts\n"
                        "Page    3 size: 612 x 792 pts\n"
                    ),
                )
            raise AssertionError("PDF page limit must stop before pdftoppm/Tesseract.")

        monkeypatch.setattr(worker.shutil, "which", fake_which)
        monkeypatch.setattr(worker.subprocess, "run", fake_run)
        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-page-limit-01",
            config=OCRWorkerConfig(
                tesseract_path="fake-tesseract",
                pdfinfo_path="fake-pdfinfo",
                pdftoppm_path="fake-pdftoppm",
                max_pdf_pages=2,
            ),
        )
        assert result["status"] == "failed"
        assert result["error_code"] == "PAGE_LIMIT_EXCEEDED"
        assert all(not command[0].endswith("pdftoppm") for command in calls)

        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{queued['id']}?company_id={company}"
        )
        assert detail.status_code == 200
        assert detail.json()["state"] == "FAILED"
        assert detail.json()["error_code"] == "PAGE_LIMIT_EXCEEDED"


def test_worker_records_external_process_timeout(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-timeout-company"
    with TestClient(app) as client:
        contract, document = _create_document_for_timeout(client, company)
        queued = _enqueue(
            client, contract, document, company,
            key="ocr-worker-timeout-idempotency-01",
        )

        def fake_which(name):
            return "/fake/bin/tesseract" if name == "fake-tesseract" else None

        def fake_run(command, **kwargs):
            command = list(command)
            if command[-1] == "--version":
                return _completed(command, stdout="tesseract 5.4.1\n")
            if command[-1] == "--list-langs":
                return _completed(command, stdout="List of available languages (2):\neng\nfas\n")
            if command[-1] == "tsv":
                raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 1))
            raise AssertionError(command)

        monkeypatch.setattr(worker.shutil, "which", fake_which)
        monkeypatch.setattr(worker.subprocess, "run", fake_run)
        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-timeout-01",
            config=OCRWorkerConfig(tesseract_path="fake-tesseract"),
        )
        assert result["status"] == "failed"
        assert result["error_code"] == "OCR_TIMEOUT"
        detail = client.get(
            f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{queued['id']}?company_id={company}"
        )
        assert detail.json()["error_code"] == "OCR_TIMEOUT"


def _create_document_for_timeout(client, company):
    return _create_contract_document(
        client, company, filename="timeout.png", content=_make_png(), mime="image/png"
    )

def test_pdf_worker_rejects_encrypted_pdf_before_rendering(monkeypatch, tmp_path):
    source = tmp_path / "encrypted.pdf"
    source.write_bytes(b"%PDF-1.7\\nfixture\\n")
    calls = []

    def fake_run(command, **kwargs):
        command = list(command)
        calls.append(command)
        assert command[0] == "/fake/bin/pdfinfo", "encrypted PDF must be rejected before rendering"
        return _completed(
            command,
            stdout=(
                "Pages: 1\\n"
                "Encrypted: yes\\n"
                "Page 1 size: 612 x 792 pts (letter)\\n"
            ),
        )

    monkeypatch.setattr(worker, "_run_command", fake_run)
    with pytest.raises(worker.WorkerFailure) as raised:
        worker._extract_pdf(
            source,
            tesseract="/fake/bin/tesseract",
            pdfinfo="/fake/bin/pdfinfo",
            pdftoppm="/fake/bin/pdftoppm",
            languages="fas+eng",
            config=OCRWorkerConfig(),
            temp_dir=tmp_path,
            renew_lease=lambda: True,
        )

    assert raised.value.error_code == "UNSUPPORTED_FORMAT"
    assert len(calls) == 1


def test_ocr_worker_requires_exclusive_active_service_identity_and_canonical_email(monkeypatch):
    from app.auth import (
        authenticate_token,
        authorize_company,
        canonical_document_ocr_worker_actor,
        create_user_membership,
    )

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "ocr-worker-identity-boundary"
    with TestClient(app) as client:
        service_id = create_user_membership(
            "ocr-service@example.com", "OCR Service", "OCR-Service-Strong-2026!",
            company, "document_ocr_worker",
        )
        specialist_id = create_user_membership(
            "ocr-specialist@example.com", "OCR Specialist", "OCR-Specialist-Strong-2026!",
            company, "specialist",
        )
        mixed_id = create_user_membership(
            "ocr-mixed@example.com", "OCR Mixed", "OCR-Mixed-Strong-2026!",
            company, "document_ocr_worker",
        )
        assert create_user_membership(
            "ocr-mixed@example.com", "OCR Mixed", "OCR-Mixed-Strong-2026!",
            company, "user",
        ) == mixed_id
        inactive_id = create_user_membership(
            "ocr-inactive@example.com", "OCR Inactive", "OCR-Inactive-Strong-2026!",
            company, "document_ocr_worker",
        )

        def login_actor(email, password):
            response = client.post("/api/auth/login", json={"email": email, "password": password})
            assert response.status_code == 200, response.text
            actor = authenticate_token(response.json()["access_token"])
            assert actor is not None
            return actor

        service_actor = login_actor("ocr-service@example.com", "OCR-Service-Strong-2026!")
        specialist_actor = login_actor("ocr-specialist@example.com", "OCR-Specialist-Strong-2026!")
        mixed_actor = login_actor("ocr-mixed@example.com", "OCR-Mixed-Strong-2026!")
        inactive_actor = login_actor("ocr-inactive@example.com", "OCR-Inactive-Strong-2026!")

        with connect() as db:
            with pytest.raises(HTTPException) as missing_actor:
                canonical_document_ocr_worker_actor(db, None, company)
            assert missing_actor.value.status_code == 401

            with pytest.raises(HTTPException) as missing_session:
                canonical_document_ocr_worker_actor(
                    db, {"user_id": service_id, "email": "ocr-service@example.com"}, company
                )
            assert missing_session.value.status_code == 401

            with pytest.raises(HTTPException) as no_general_access:
                authorize_company(
                    db, {"user_id": service_id}, company, minimum_role="user"
                )
            assert no_general_access.value.status_code == 403

            service_actor["email"] = "spoofed@untrusted.invalid"
            canonical = canonical_document_ocr_worker_actor(db, service_actor, company)
            assert canonical["user_id"] == service_id
            assert canonical["email"] == "ocr-service@example.com"
            assert canonical["token_hash"] == service_actor["token_hash"]

            with pytest.raises(HTTPException) as specialist_denied:
                canonical_document_ocr_worker_actor(db, specialist_actor, company)
            assert specialist_denied.value.status_code == 403

            with pytest.raises(HTTPException) as mixed_denied:
                canonical_document_ocr_worker_actor(db, mixed_actor, company)
            assert mixed_denied.value.status_code == 403

            db.execute("UPDATE auth_users SET is_active=0 WHERE id=?", (inactive_id,))
            db.commit()
            with pytest.raises(HTTPException) as inactive_denied:
                canonical_document_ocr_worker_actor(db, inactive_actor, company)
            assert inactive_denied.value.status_code == 401


def test_ocr_worker_writes_audit_with_database_identity_and_denies_specialist(monkeypatch, tmp_path):
    from app.auth import authenticate_token, create_user_membership
    from app.document_extraction import (
        claim_document_extraction_job,
        complete_document_extraction_job,
    )

    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-worker-canonical-audit"
    with TestClient(app) as client:
        contract, document = _create_contract_document(
            client, company, filename="audit.png", content=_make_png(), mime="image/png"
        )
        queued = _enqueue(
            client, contract, document, company, key="ocr-worker-canonical-audit-0001"
        )
        service_email = "ocr-canonical-service@example.com"
        service_id = create_user_membership(
            service_email, "OCR Canonical Service", "OCR-Canonical-Service-2026!",
            company, "document_ocr_worker",
        )
        specialist_id = create_user_membership(
            "ocr-ordinary-specialist@example.com", "Ordinary Specialist",
            "OCR-Ordinary-Specialist-2026!", company, "specialist",
        )
        service_login = client.post(
            "/api/auth/login",
            json={"email": service_email, "password": "OCR-Canonical-Service-2026!"},
        )
        assert service_login.status_code == 200, service_login.text
        forged_actor = authenticate_token(service_login.json()["access_token"])
        assert forged_actor is not None
        forged_actor["email"] = "forged-environment-label@untrusted.invalid"

        specialist_login = client.post(
            "/api/auth/login",
            json={
                "email": "ocr-ordinary-specialist@example.com",
                "password": "OCR-Ordinary-Specialist-2026!",
            },
        )
        assert specialist_login.status_code == 200, specialist_login.text
        specialist_actor = authenticate_token(specialist_login.json()["access_token"])
        assert specialist_actor is not None

        with pytest.raises(HTTPException) as denied:
            claim_document_extraction_job(
                company_id=company,
                worker_id="ocr-worker-denied-01",
                job_id=queued["id"],
                actor=specialist_actor,
            )
        assert denied.value.status_code == 403

        claimed = claim_document_extraction_job(
            company_id=company,
            worker_id="ocr-worker-canonical-01",
            job_id=queued["id"],
            actor=forged_actor,
        )
        assert claimed is not None
        completed = complete_document_extraction_job(
            company_id=company,
            job_id=queued["id"],
            worker_id="ocr-worker-canonical-01",
            engine_version="test-engine-1",
            extracted_text="متن OCR برای آزمون انتساب ممیزی",
            pages_processed=1,
            average_confidence=98.0,
            actor=forged_actor,
        )
        assert completed["state"] == "REVIEW_REQUIRED"

        with connect() as db:
            events = db.execute(
                """SELECT action,actor_id FROM audit_events
                   WHERE company_id=? AND entity_type='document_extraction' AND entity_id=?
                     AND action IN ('extraction_claimed','extraction_completed')
                   ORDER BY id""",
                (company, queued["id"]),
            ).fetchall()
        assert {row["action"]: row["actor_id"] for row in events} == {
            "extraction_claimed": service_email,
            "extraction_completed": service_email,
        }


def test_ocr_worker_rechecks_session_revocation_and_expiry_on_each_operation(monkeypatch):
    import time

    from app.auth import (
        authenticate_token,
        canonical_document_ocr_worker_actor,
        create_user_membership,
    )

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "ocr-worker-session-revalidation"
    email = "ocr-session-service@example.com"
    password = "OCR-Session-Service-Password-2026!"
    with TestClient(app) as client:
        create_user_membership(
            email, "OCR Session Service", password, company, "document_ocr_worker"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        actor = authenticate_token(token)
        assert actor is not None

        with connect() as db:
            accepted = canonical_document_ocr_worker_actor(db, actor, company)
            assert accepted["email"] == email

        logout = client.post(
            "/api/auth/logout", headers={"Authorization": f"Bearer {token}"}
        )
        assert logout.status_code == 200, logout.text
        with connect() as db:
            with pytest.raises(HTTPException) as revoked:
                canonical_document_ocr_worker_actor(db, actor, company)
            assert revoked.value.status_code == 401

        second_login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert second_login.status_code == 200, second_login.text
        second_actor = authenticate_token(second_login.json()["access_token"])
        assert second_actor is not None
        with connect() as db:
            db.execute(
                "UPDATE auth_sessions SET expires_at=? WHERE token_hash=?",
                (int(time.time()) - 1, second_actor["token_hash"]),
            )
            db.commit()
            with pytest.raises(HTTPException) as expired:
                canonical_document_ocr_worker_actor(db, second_actor, company)
            assert expired.value.status_code == 401


@pytest.mark.parametrize(("status_code", "status"), [(401, "auth_lost"), (403, "access_denied")])
def test_worker_distinguishes_authentication_loss_from_role_denial_before_claim(
    monkeypatch, status_code, status
):
    from fastapi import HTTPException

    def reject_claim(**_kwargs):
        raise HTTPException(status_code=status_code, detail="denied")

    monkeypatch.setattr(worker, "canonical_document_ocr_worker_actor", lambda _db, actor, _company: actor)
    monkeypatch.setattr(worker, "claim_document_extraction_job", reject_claim)
    result = run_one_document_extraction_job(
        company_id="company-auth-test", worker_id="ocr-worker-auth-01", actor={"user_id": 7}
    )
    assert result["status"] == status
    assert "job_id" not in result


@pytest.mark.parametrize(("status_code", "status"), [(401, "auth_lost"), (403, "access_denied")])
def test_worker_does_not_write_job_failure_after_authentication_or_role_rejection(
    monkeypatch, status_code, status
):
    from fastapi import HTTPException

    claimed = {"id": "job-auth-test", "languages": "fas+eng", "media_type": "image/png"}
    monkeypatch.setattr(worker, "canonical_document_ocr_worker_actor", lambda _db, actor, _company: actor)
    monkeypatch.setattr(worker, "claim_document_extraction_job", lambda **_kwargs: claimed)

    def reject_source(**_kwargs):
        raise HTTPException(status_code=status_code, detail="denied")

    failure_writes = []
    monkeypatch.setattr(worker, "_load_source_document", reject_source)
    monkeypatch.setattr(worker, "fail_document_extraction_job", lambda **kwargs: failure_writes.append(kwargs))
    result = run_one_document_extraction_job(
        company_id="company-auth-test", worker_id="ocr-worker-auth-01", actor={"user_id": 7}
    )
    assert result == {"status": status, "job_id": "job-auth-test"}
    assert failure_writes == []
