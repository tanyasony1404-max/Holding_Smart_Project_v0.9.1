from __future__ import annotations

import base64
import hashlib
from pathlib import Path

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


def create_contract(client, company_id="documents-company"):
    response = client.post("/api/contracts", json={
        "company_id": company_id,
        "contract_number": "DOC-001",
        "title": "قرارداد دارای پیوست",
    })
    assert response.status_code == 201
    return response.json()


def test_document_key_accepts_unpadded_base64url(monkeypatch):
    from app.documents import _document_key

    raw_key = b"0123456789abcdef0123456789abcdef"
    unpadded = base64.urlsafe_b64encode(raw_key).decode("ascii").rstrip("=")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", unpadded)

    assert len(unpadded) == 43
    assert _document_key() == raw_key


def test_document_key_rejects_malformed_base64url(monkeypatch):
    from fastapi import HTTPException

    from app.documents import _document_key

    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", "not a valid key")
    try:
        _document_key()
    except HTTPException as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError("Malformed document key must be rejected.")


def test_encrypted_document_upload_list_download_and_tenant_scope(monkeypatch, tmp_path):
    store_root = tmp_path / "encrypted-store"
    configure_document_store(monkeypatch, store_root)
    document_bytes = b"%PDF-1.7\nSensitive contract content\n"

    with TestClient(app) as client:
        contract = create_contract(client)
        contract_id = contract["id"]

        uploaded = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=documents-company",
            files={"file": ("../../agreement.pdf", document_bytes, "application/pdf")},
        )
        assert uploaded.status_code == 201
        metadata = uploaded.json()
        assert metadata["original_filename"] == "agreement.pdf"
        assert metadata["media_type"] == "application/pdf"
        assert metadata["size_bytes"] == len(document_bytes)
        assert metadata["sha256"] == hashlib.sha256(document_bytes).hexdigest()
        assert metadata["version_number"] == 1

        object_path = store_root / metadata["id"][:2] / f"{metadata['id']}.enc"
        encrypted = object_path.read_bytes()
        assert encrypted.startswith(b"HSDOC1")
        assert document_bytes not in encrypted

        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=documents-company"
        )
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()] == [metadata["id"]]
        assert "object_key" not in listed.json()[0]

        downloaded = client.get(
            f"/api/contracts/{contract_id}/documents/{metadata['id']}/download?company_id=documents-company"
        )
        assert downloaded.status_code == 200
        assert downloaded.content == document_bytes
        assert downloaded.headers["x-content-type-options"] == "nosniff"
        assert downloaded.headers["cache-control"] == "no-store"

        wrong_company = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=another-company"
        )
        assert wrong_company.status_code == 404

        wrong_document = client.get(
            f"/api/contracts/{contract_id}/documents/{metadata['id']}/download?company_id=another-company"
        )
        assert wrong_document.status_code == 404


def test_document_upload_rejects_unsupported_type_and_oversize(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")

    with TestClient(app) as client:
        contract = create_contract(client, "document-validation-company")
        contract_id = contract["id"]

        unsupported = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=document-validation-company",
            files={"file": ("malware.exe", b"MZ\x00\x01", "application/octet-stream")},
        )
        assert unsupported.status_code == 415

        oversize = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=document-validation-company",
            files={
                "file": (
                    "oversize.pdf",
                    b"%PDF-" + (b"x" * (10 * 1024 * 1024 + 1)),
                    "application/pdf",
                )
            },
        )
        assert oversize.status_code == 413


def test_document_upload_requires_key_and_cannot_attach_to_archived_contract(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    document_bytes = b"%PDF-1.4\nsmall document\n"

    with TestClient(app) as client:
        contract = create_contract(client, "document-state-company")
        contract_id = contract["id"]

        monkeypatch.delenv("HOLDING_SMART_DOCUMENT_KEY")
        no_key = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=document-state-company",
            files={"file": ("agreement.pdf", document_bytes, "application/pdf")},
        )
        assert no_key.status_code == 503
        monkeypatch.setenv(
            "HOLDING_SMART_DOCUMENT_KEY",
            base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii"),
        )

        # Archive through the production workflow: approvals, exact-version signed copy,
        # and a distinct authenticated manager reviewing that evidence.
        submitted = client.post(
            f"/api/contracts/{contract_id}/transition?company_id=document-state-company&target=review"
        )
        assert submitted.status_code == 200, submitted.text
        for stage in ("legal", "finance", "executive"):
            approved = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id=document-state-company",
                json={"stage": stage, "approver_id": f"{stage}-documents-test", "decision": "approved"},
            )
            assert approved.status_code == 200, approved.text

        signed_copy = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=document-state-company",
            files={"file": ("signed-agreement.pdf", document_bytes, "application/pdf")},
        )
        assert signed_copy.status_code == 201, signed_copy.text
        signature = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id=document-state-company",
            json={
                "signer_name": "نماینده مجاز",
                "signer_capacity": "مدیرعامل",
                "authority_reference": "مصوبه اختیار ۰۰۱",
                "signing_method": "manual",
                "signed_at": "2026-12-08T10:00:00+01:00",
                "evidence_document_id": signed_copy.json()["id"],
            },
        )
        assert signature.status_code == 201, signature.text

        reviewer_email = "documents-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Documents Reviewer", "Documents-Reviewer-Password-2026",
            "document-state-company", "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Documents-Reviewer-Password-2026"
        })
        assert login.status_code == 200, login.text
        reviewed = client.post(
            f"/api/contracts/{contract_id}/signatures/{signature.json()['id']}/review?company_id=document-state-company",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
            json={"decision": "accepted", "review_note": "نسخه امضاشده با نسخه تأییدشده تطبیق داده شد"},
        )
        assert reviewed.status_code == 200, reviewed.text
        archived = client.post(
            f"/api/contracts/{contract_id}/transition?company_id=document-state-company&target=archived"
        )
        assert archived.status_code == 200, archived.text

        archived_upload = client.post(
            f"/api/contracts/{contract_id}/documents?company_id=document-state-company",
            files={"file": ("agreement.pdf", document_bytes, "application/pdf")},
        )
        assert archived_upload.status_code == 409

def test_document_upload_commit_failure_removes_encrypted_orphan(monkeypatch, tmp_path):
    """A database COMMIT error must not leave an encrypted object without metadata."""
    import app.documents as documents_module

    store_root = tmp_path / "encrypted-store"
    configure_document_store(monkeypatch, store_root)
    document_bytes = b"%PDF-1.7\\ncommit failure cleanup check\\n"
    original_connect = documents_module.connect

    class FailCommitConnection:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            try:
                if exc_type is None:
                    self.connection.commit()
                else:
                    self.connection.rollback()
            finally:
                self.connection.close()
            return False

        def commit(self):
            self.connection.rollback()
            raise RuntimeError("simulated database commit failure")

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_contract(client, "document-commit-failure-company")
        monkeypatch.setattr(
            documents_module,
            "connect",
            lambda: FailCommitConnection(original_connect()),
        )
        response = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id=document-commit-failure-company",
            files={"file": ("commit-failure.pdf", document_bytes, "application/pdf")},
        )
        assert response.status_code == 500

    with connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE company_id=?",
            ("document-commit-failure-company",),
        ).fetchone()
        assert row["total"] == 0
    assert not list(store_root.rglob("*.enc"))
