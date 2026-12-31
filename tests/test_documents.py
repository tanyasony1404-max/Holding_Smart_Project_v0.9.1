from __future__ import annotations

import base64
import hashlib
import io
import stat
import zipfile
from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.auth import create_user_membership
from app import documents as documents_module
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def configure_document_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def create_contract(client, company_id="documents-company", contract_number="DOC-001"):
    response = client.post("/api/contracts", json={
        "company_id": company_id,
        "contract_number": contract_number,
        "title": "قرارداد دارای پیوست",
    })
    assert response.status_code == 201
    return response.json()



def _minimal_ooxml_package(
    extension: str,
    *,
    extra_entries=(),
    main_xml_override: bytes | None = None,
    relationship_target: str | None = None,
) -> bytes:
    if extension == ".docx":
        main_part = "word/document.xml"
        main_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        main_xml = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>'
    elif extension == ".xlsx":
        main_part = "xl/workbook.xml"
        main_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
        main_xml = b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>'
    else:
        raise ValueError(extension)
    if main_xml_override is not None:
        main_xml = main_xml_override
    target = relationship_target or main_part

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/{main_part}" ContentType="{main_type}"/>'
        '</Types>'
    ).encode("utf-8")
    relationships = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="{target}"/>'
        '</Relationships>'
    ).encode("utf-8")

    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", content_types)
        package.writestr("_rels/.rels", relationships)
        package.writestr(main_part, main_xml)
        for name, value in extra_entries:
            package.writestr(name, value)
    return stream.getvalue()


@pytest.mark.parametrize("extension", [".docx", ".xlsx"])
def test_office_upload_requires_a_real_ooxml_package(extension):
    from fastapi import HTTPException

    valid = _minimal_ooxml_package(extension)
    assert documents_module._detect_media_type(
        f"valid{extension}", "application/octet-stream", valid
    ) == documents_module.MIME_BY_EXTENSION[extension][0]
    relative_target = _minimal_ooxml_package(
        extension, relationship_target=f"./{('word/document.xml' if extension == '.docx' else 'xl/workbook.xml')}"
    )
    assert documents_module._detect_media_type(
        f"relative{extension}", "application/octet-stream", relative_target
    ) == documents_module.MIME_BY_EXTENSION[extension][0]

    generic_zip = io.BytesIO()
    with zipfile.ZipFile(generic_zip, "w") as archive:
        archive.writestr("payload.txt", "not an Office document")
    with pytest.raises(HTTPException) as invalid:
        documents_module._detect_media_type(
            f"spoofed{extension}", "application/octet-stream", generic_zip.getvalue()
        )
    assert invalid.value.status_code == 415


@pytest.mark.parametrize(
    "extension,extra_entries",
    [
        (".docx", [("word/vbaProject.bin", b"macro payload")]),
        (".xlsx", [("xl/activeX/activeX1.bin", b"activeX payload")]),
        (".docx", [("word/embeddings/oleObject1.bin", b"embedded object")]),
    ],
)
def test_office_upload_rejects_macro_and_active_content(extension, extra_entries):
    from fastapi import HTTPException

    package = _minimal_ooxml_package(extension, extra_entries=extra_entries)
    with pytest.raises(HTTPException) as rejected:
        documents_module._detect_media_type(
            f"unsafe{extension}", documents_module.MIME_BY_EXTENSION[extension][0], package
        )
    assert rejected.value.status_code == 415
    assert "محتوای فعال/ماکرو" in str(rejected.value.detail)


@pytest.mark.parametrize(
    "extension,main_xml,relationship_target",
    [
        (".docx", b"<not-a-word-document/>", "word/document.xml"),
        (".xlsx", b"<!DOCTYPE x [<!ENTITY x SYSTEM 'file:///etc/passwd'>]><workbook/>", "xl/workbook.xml"),
        (".docx", b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>', "https://example.invalid/document.xml"),
    ],
)
def test_office_package_rejects_wrong_root_dtd_and_external_main_part(
    extension, main_xml, relationship_target
):
    from fastapi import HTTPException

    package = _minimal_ooxml_package(
        extension,
        main_xml_override=main_xml,
        relationship_target=relationship_target,
    )
    with pytest.raises(HTTPException) as rejected:
        documents_module._detect_media_type(
            f"invalid{extension}", documents_module.MIME_BY_EXTENSION[extension][0], package
        )
    assert rejected.value.status_code == 415


def test_office_package_rejects_path_traversal_and_excessive_compression_ratio():
    from fastapi import HTTPException

    traversal = _minimal_ooxml_package(".docx", extra_entries=[("../outside.bin", b"x")])
    with pytest.raises(HTTPException) as path_rejected:
        documents_module._detect_media_type("traversal.docx", "application/octet-stream", traversal)
    assert path_rejected.value.status_code == 415

    compression_bomb = _minimal_ooxml_package(
        ".docx", extra_entries=[("word/media/repeated.txt", b"A" * 1024 * 1024)]
    )
    with pytest.raises(HTTPException) as ratio_rejected:
        documents_module._detect_media_type("compressed.docx", "application/octet-stream", compression_bomb)
    assert ratio_rejected.value.status_code == 415


def test_office_package_with_duplicate_member_is_rejected():
    from fastapi import HTTPException

    valid = _minimal_ooxml_package(".docx")
    stream = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(valid), "r") as source, zipfile.ZipFile(stream, "w") as target:
        for info in source.infolist():
            target.writestr(info.filename, source.read(info.filename))
        target.writestr("word/document.xml", b"<broken-duplicate/>")
    with pytest.raises(HTTPException) as rejected:
        documents_module._detect_media_type(
            "duplicate.docx", documents_module.MIME_BY_EXTENSION[".docx"][0], stream.getvalue()
        )
    assert rejected.value.status_code == 415


def test_python_docx_generated_package_passes_upload_validation():
    from docx import Document

    stream = io.BytesIO()
    document = Document()
    document.add_paragraph("قرارداد آزمایشی")
    document.save(stream)
    content = stream.getvalue()
    assert documents_module._detect_media_type(
        "generated.docx", documents_module.MIME_BY_EXTENSION[".docx"][0], content
    ) == documents_module.MIME_BY_EXTENSION[".docx"][0]


def test_batch_with_spoofed_docx_rejects_all_files_before_first_write(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    generic_zip = io.BytesIO()
    with zipfile.ZipFile(generic_zip, "w") as archive:
        archive.writestr("payload.txt", "not an Office document")

    with TestClient(app) as client:
        contract = create_contract(client, "fake-office-batch-company")
        response = client.post(
            f"/api/contracts/{contract['id']}/documents/batch?company_id=fake-office-batch-company",
            headers={"Idempotency-Key": "candidate165-office-batch-key"},
            files=[
                ("files", ("valid.pdf", b"%PDF-1.7\nvalid\n", "application/pdf")),
                (
                    "files",
                    ("misleading.docx", generic_zip.getvalue(), documents_module.MIME_BY_EXTENSION[".docx"][0]),
                ),
            ],
        )
        assert response.status_code == 415, response.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=fake-office-batch-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_fake_docx_upload_is_rejected_before_document_write(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    generic_zip = io.BytesIO()
    with zipfile.ZipFile(generic_zip, "w") as archive:
        archive.writestr("payload.txt", "not an Office document")

    with TestClient(app) as client:
        contract = create_contract(client, "fake-office-upload-company")
        response = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id=fake-office-upload-company",
            files={
                "file": (
                    "misleading.docx",
                    generic_zip.getvalue(),
                    documents_module.MIME_BY_EXTENSION[".docx"][0],
                )
            },
        )
        assert response.status_code == 415, response.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=fake-office-upload-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []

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


def test_exact_duplicate_document_preflight_is_tenant_scoped_and_read_only(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    document_bytes = b"%PDF-1.7\nbyte-identical evidence\n"

    with TestClient(app) as client:
        first_contract = create_contract(
            client, "duplicate-company", contract_number="DUP-001"
        )
        first_upload = client.post(
            f"/api/contracts/{first_contract['id']}/documents?company_id=duplicate-company",
            files={"file": ("first-copy.pdf", document_bytes, "application/pdf")},
        )
        assert first_upload.status_code == 201, first_upload.text
        first_document_id = first_upload.json()["id"]
        assert "duplicate_check" not in first_upload.json()
        with connect() as db:
            index_names = {
                row["name"] for row in db.execute("PRAGMA index_list(contract_documents)")
            }
        assert "ix_contract_documents_company_sha_created" in index_names

        second_contract = create_contract(
            client, "duplicate-company", contract_number="DUP-002"
        )
        preflight = client.post(
            "/api/companies/duplicate-company/documents/exact-duplicate-check",
            files={"file": ("second-copy.pdf", document_bytes, "application/pdf")},
        )
        assert preflight.status_code == 200, preflight.text
        assert preflight.json()["sha256"] == hashlib.sha256(document_bytes).hexdigest()
        evidence = preflight.json()["duplicate_check"]
        assert evidence["status"] == "exact_match_found"
        assert evidence["match_type"] == "sha256"
        assert evidence["match_count"] == 1
        assert evidence["matches"] == [{
            "document_id": first_document_id,
            "contract_id": first_contract["id"],
            "version_number": 1,
            "original_filename": "first-copy.pdf",
            "created_at": evidence["matches"][0]["created_at"],
        }]
        assert evidence["automatic_merge"] is False
        assert "object_key" not in evidence["matches"][0]

        # Preflight does not create metadata or encrypted objects for the second contract.
        second_list = client.get(
            f"/api/contracts/{second_contract['id']}/documents?company_id=duplicate-company"
        )
        assert second_list.status_code == 200
        assert second_list.json() == []

        # Identical bytes in a separate tenant must not reveal the first tenant's records.
        other_contract = create_contract(
            client, "other-duplicate-company", contract_number="DUP-OTHER-001"
        )
        other_preflight = client.post(
            "/api/companies/other-duplicate-company/documents/exact-duplicate-check",
            files={"file": ("other-copy.pdf", document_bytes, "application/pdf")},
        )
        assert other_preflight.status_code == 200, other_preflight.text
        other_evidence = other_preflight.json()["duplicate_check"]
        assert other_evidence["status"] == "no_exact_match_found"
        assert other_evidence["match_count"] == 0
        assert other_evidence["matches"] == []
        assert other_evidence["automatic_merge"] is False


def test_batch_document_upload_preflight_reports_exact_duplicates(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    document_bytes = b"%PDF-1.7\nsame bytes in a batch\n"
    batch_key = "candidate141-batch-key-001"

    with TestClient(app) as client:
        contract = create_contract(client, "batch-documents-company")
        contract_id = contract["id"]
        files = [
            ("files", ("first-copy.pdf", document_bytes, "application/pdf")),
            ("files", ("second-copy.pdf", document_bytes, "application/pdf")),
        ]
        first = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company",
            headers={"Idempotency-Key": batch_key},
            files=files,
        )
        assert first.status_code == 201, first.text
        body = first.json()
        assert body["total_files"] == 2
        assert body["created"] == 2
        assert body["replayed"] == 0
        assert body["failed"] == 0
        assert body["complete"] is True
        assert body["atomic"] is False
        first_ids = [item["document"]["id"] for item in body["results"]]
        assert len(set(first_ids)) == 2
        assert body["results"][0]["duplicate_check"]["match_count"] == 0
        assert body["results"][1]["duplicate_check"]["match_count"] == 1
        assert body["results"][1]["duplicate_check"]["matches"][0]["document_id"] == first_ids[0]
        assert body["results"][1]["duplicate_check"]["automatic_merge"] is False

        retry = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company",
            headers={"Idempotency-Key": batch_key},
            files=files,
        )
        assert retry.status_code == 200, retry.text
        replay = retry.json()
        assert replay["created"] == 0
        assert replay["replayed"] == 2
        assert replay["failed"] == 0
        assert [item["document"]["id"] for item in replay["results"]] == first_ids
        assert all(item["status"] == "replayed" for item in replay["results"])

        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=batch-documents-company"
        )
        assert listed.status_code == 200
        assert {item["id"] for item in listed.json()} == set(first_ids)


def test_batch_post_commit_duplicate_lookup_failure_does_not_hide_saved_document(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")

    def unavailable_duplicate_lookup(**kwargs):
        raise RuntimeError("transient database lookup failure")

    monkeypatch.setattr(
        documents_module, "_exact_duplicate_document_evidence", unavailable_duplicate_lookup
    )

    with TestClient(app) as client:
        contract = create_contract(client, "batch-post-commit-company")
        result = client.post(
            f"/api/contracts/{contract['id']}/documents/batch?company_id=batch-post-commit-company",
            headers={"Idempotency-Key": "candidate141-batch-key-004"},
            files=[("files", ("saved.pdf", b"%PDF-1.7\\nsaved\\n", "application/pdf"))],
        )
        assert result.status_code == 201, result.text
        body = result.json()
        assert body["created"] == 1
        assert body["failed"] == 0
        assert body["results"][0]["status"] == "created"
        assert body["results"][0]["duplicate_check"]["status"] == "not_checked"
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=batch-post-commit-company"
        )
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["id"] == body["results"][0]["document"]["id"]


def test_batch_upload_recovers_after_unexpected_error_with_partial_commit(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    original_persist = documents_module._persist_contract_document
    calls = {"count": 0}

    def fail_second_write_once(**kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated transient storage interruption")
        return original_persist(**kwargs)

    monkeypatch.setattr(
        documents_module, "_persist_contract_document", fail_second_write_once
    )

    files = [
        ("files", ("first.pdf", b"%PDF-1.7\\nfirst stable item\\n", "application/pdf")),
        ("files", ("second.pdf", b"%PDF-1.7\\nsecond retry item\\n", "application/pdf")),
    ]
    batch_key = "candidate141-batch-key-006"
    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_contract(client, "batch-runtime-recovery-company")
        contract_id = contract["id"]
        path = (
            f"/api/contracts/{contract_id}/documents/batch"
            "?company_id=batch-runtime-recovery-company"
        )
        first_attempt = client.post(
            path, headers={"Idempotency-Key": batch_key}, files=files
        )
        assert first_attempt.status_code == 500

        after_partial = client.get(
            f"/api/contracts/{contract_id}/documents"
            "?company_id=batch-runtime-recovery-company"
        )
        assert after_partial.status_code == 200
        assert len(after_partial.json()) == 1
        committed_id = after_partial.json()[0]["id"]

        retry = client.post(
            path, headers={"Idempotency-Key": batch_key}, files=files
        )
        assert retry.status_code == 201, retry.text
        body = retry.json()
        assert body["created"] == 1
        assert body["replayed"] == 1
        assert body["failed"] == 0
        assert body["results"][0]["status"] == "replayed"
        assert body["results"][0]["document"]["id"] == committed_id
        assert body["results"][1]["status"] == "created"

        final_list = client.get(
            f"/api/contracts/{contract_id}/documents"
            "?company_id=batch-runtime-recovery-company"
        )
        assert final_list.status_code == 200
        assert len(final_list.json()) == 2
        assert committed_id in {item["id"] for item in final_list.json()}


def test_batch_document_upload_rejects_mixed_invalid_payload_without_partial_write(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    batch_key = "candidate141-batch-key-002"

    with TestClient(app) as client:
        contract = create_contract(client, "batch-validation-company")
        contract_id = contract["id"]
        rejected = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-validation-company",
            headers={"Idempotency-Key": batch_key},
            files=[
                ("files", ("valid.pdf", b"%PDF-1.7\nvalid\n", "application/pdf")),
                ("files", ("unsupported.exe", b"MZ\x00\x01", "application/octet-stream")),
            ],
        )
        assert rejected.status_code == 415, rejected.text
        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=batch-validation-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_batch_document_upload_enforces_aggregate_byte_limit_before_writing(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    monkeypatch.setattr(documents_module, "MAX_BATCH_DOCUMENT_BYTES", 20)

    with TestClient(app) as client:
        contract = create_contract(client, "batch-byte-limit-company")
        files = [
            ("files", ("first.pdf", b"%PDF-1.7\\n1234567890\\n", "application/pdf")),
            ("files", ("second.pdf", b"%PDF-1.7\\n1234567890\\n", "application/pdf")),
        ]
        rejected = client.post(
            f"/api/contracts/{contract['id']}/documents/batch?company_id=batch-byte-limit-company",
            headers={"Idempotency-Key": "candidate141-batch-key-005"},
            files=files,
        )
        assert rejected.status_code == 413, rejected.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=batch-byte-limit-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_batch_document_upload_rejects_over_twenty_files_before_write(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")

    with TestClient(app) as client:
        contract = create_contract(client, "batch-limit-company")
        files = [
            ("files", (f"document-{index}.pdf", b"%PDF-1.7\nx\n", "application/pdf"))
            for index in range(21)
        ]
        rejected = client.post(
            f"/api/contracts/{contract['id']}/documents/batch?company_id=batch-limit-company",
            headers={"Idempotency-Key": "candidate141-batch-key-003"},
            files=files,
        )
        assert rejected.status_code == 413, rejected.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=batch-limit-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_batch_document_upload_is_idempotent_and_reports_exact_duplicates(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    document_bytes = b"%PDF-1.7\\nsame bytes in a batch\\n"
    batch_key = "candidate141-batch-key-001"

    with TestClient(app) as client:
        contract = create_contract(client, "batch-documents-company")
        contract_id = contract["id"]
        files = [
            ("files", ("first-copy.pdf", document_bytes, "application/pdf")),
            ("files", ("second-copy.pdf", document_bytes, "application/pdf")),
        ]
        preflight = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company&preflight_only=true",
            headers={"Idempotency-Key": batch_key},
            files=files,
        )
        assert preflight.status_code == 200, preflight.text
        preflight_body = preflight.json()
        assert preflight_body["preflight_only"] is True
        assert preflight_body["stored"] == 0
        assert preflight_body["atomic"] is True
        assert preflight_body["automatic_merge"] is False
        assert preflight_body["results"][0]["duplicate_check"]["match_count"] == 0
        assert preflight_body["results"][1]["batch_duplicate_of"] == 0
        assert preflight_body["results"][1]["duplicate_check"]["automatic_merge"] is False
        empty_list = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=batch-documents-company"
        )
        assert empty_list.status_code == 200
        assert empty_list.json() == []

        first = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company",
            headers={"Idempotency-Key": batch_key},
            files=files,
        )
        assert first.status_code == 201, first.text
        body = first.json()
        assert body["total_files"] == 2
        assert body["created"] == 2
        assert body["replayed"] == 0
        assert body["failed"] == 0
        assert body["complete"] is True
        assert body["atomic"] is False
        first_ids = [item["document"]["id"] for item in body["results"]]
        assert len(set(first_ids)) == 2
        assert body["results"][0]["duplicate_check"]["match_count"] == 0
        assert body["results"][1]["duplicate_check"]["match_count"] == 1
        assert body["results"][1]["duplicate_check"]["matches"][0]["document_id"] == first_ids[0]
        assert body["results"][1]["duplicate_check"]["automatic_merge"] is False

        existing_duplicate = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company&preflight_only=true",
            headers={"Idempotency-Key": batch_key},
            files=[("files", ("another-copy.pdf", document_bytes, "application/pdf"))],
        )
        assert existing_duplicate.status_code == 200, existing_duplicate.text
        assert existing_duplicate.json()["results"][0]["duplicate_check"]["match_count"] == 2
        assert existing_duplicate.json()["stored"] == 0

        retry = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company",
            headers={"Idempotency-Key": batch_key},
            files=files,
        )
        assert retry.status_code == 200, retry.text
        replay = retry.json()
        assert replay["created"] == 0
        assert replay["replayed"] == 2
        assert replay["failed"] == 0
        assert [item["document"]["id"] for item in replay["results"]] == first_ids
        assert all(item["status"] == "replayed" for item in replay["results"])

        altered_files = [
            ("files", ("first-copy.pdf", document_bytes, "application/pdf")),
            ("files", ("second-copy.pdf", b"%PDF-1.7\\ndifferent bytes\\n", "application/pdf")),
        ]
        partial_retry = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-documents-company",
            headers={"Idempotency-Key": batch_key},
            files=altered_files,
        )
        assert partial_retry.status_code == 207, partial_retry.text
        partial = partial_retry.json()
        assert partial["replayed"] == 1
        assert partial["created"] == 0
        assert partial["failed"] == 1
        assert partial["results"][0]["status"] == "replayed"
        assert partial["results"][1]["status"] == "failed"
        assert partial["results"][1]["error"]["status_code"] == 409

        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=batch-documents-company"
        )
        assert listed.status_code == 200
        assert len(listed.json()) == 2
        assert {item["id"] for item in listed.json()} == set(first_ids)


def test_batch_document_upload_validates_entire_payload_before_writing(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    batch_key = "candidate141-batch-key-002"

    with TestClient(app) as client:
        contract = create_contract(client, "batch-validation-company")
        contract_id = contract["id"]
        rejected = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id=batch-validation-company",
            headers={"Idempotency-Key": batch_key},
            files=[
                ("files", ("valid.pdf", b"%PDF-1.7\\nvalid\\n", "application/pdf")),
                ("files", ("unsupported.exe", b"MZ\\x00\\x01", "application/octet-stream")),
            ],
        )
        assert rejected.status_code == 415, rejected.text
        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id=batch-validation-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_batch_document_upload_rejects_more_than_twenty_files(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")

    with TestClient(app) as client:
        contract = create_contract(client, "batch-limit-company")
        files = [
            ("files", (f"document-{index}.pdf", b"%PDF-1.7\\nx\\n", "application/pdf"))
            for index in range(21)
        ]
        rejected = client.post(
            f"/api/contracts/{contract['id']}/documents/batch?company_id=batch-limit-company",
            headers={"Idempotency-Key": "candidate141-batch-key-003"},
            files=files,
        )
        assert rejected.status_code == 413, rejected.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=batch-limit-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def _build_document_zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def test_zip_archive_preflight_and_confirmed_import_are_idempotent(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    pdf_bytes = b"%PDF-1.7\nsame signed attachment\n"
    archive_bytes = _build_document_zip([
        ("contracts/first-copy.pdf", pdf_bytes),
        ("contracts/second-copy.pdf", pdf_bytes),
    ])
    key = "candidate142-zip-batch-key-001"

    with TestClient(app) as client:
        contract = create_contract(client, "zip-archive-company")
        existing = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-archive-company",
            files={"file": ("existing.pdf", pdf_bytes, "application/pdf")},
        )
        assert existing.status_code == 201, existing.text
        existing_id = existing.json()["id"]
        with connect() as db:
            intents_before_preview = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents"
            ).fetchone()["total"]

        preview = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-archive-company",
            headers={"Idempotency-Key": key},
            files={"archive": ("attachments.zip", archive_bytes, "application/zip")},
        )
        assert preview.status_code == 200, preview.text
        preview_body = preview.json()
        assert preview_body["preflight_only"] is True
        preview_token = preview_body["preview_token"]
        assert isinstance(preview_token, str) and preview_token
        assert preview_body["confirm_required"] is True
        assert preview_body["stored"] == 0
        assert preview_body["ready_files"] == 2
        assert preview_body["rejected_files"] == 0
        assert preview_body["results"][0]["duplicate_check"]["match_count"] == 1
        assert preview_body["results"][0]["duplicate_check"]["matches"][0]["document_id"] == existing_id
        assert preview_body["results"][1]["batch_duplicate_of"] == 0
        assert preview_body["automatic_merge"] is False
        with connect() as db:
            intents_after_preview = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents"
            ).fetchone()["total"]
        assert intents_after_preview == intents_before_preview

        before = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-archive-company"
        )
        assert before.status_code == 200
        assert [row["id"] for row in before.json()] == [existing_id]

        confirmed = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-archive-company&confirm=true",
            headers={
                "Idempotency-Key": key,
                "X-Document-Archive-Preview": preview_token,
            },
            files={"archive": ("attachments.zip", archive_bytes, "application/zip")},
        )
        assert confirmed.status_code == 201, confirmed.text
        body = confirmed.json()
        assert body["created"] == 2
        assert body["replayed"] == 0
        assert body["failed"] == 0
        assert body["atomic"] is False
        imported_ids = [item["document"]["id"] for item in body["results"]]
        assert len(set(imported_ids)) == 2
        assert body["results"][1]["duplicate_check"]["match_count"] == 2
        assert body["results"][1]["batch_duplicate_of"] == 0

        replay = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-archive-company&confirm=true",
            headers={
                "Idempotency-Key": key,
                "X-Document-Archive-Preview": preview_token,
            },
            files={"archive": ("attachments.zip", archive_bytes, "application/zip")},
        )
        assert replay.status_code == 200, replay.text
        assert replay.json()["replayed"] == 2
        assert [
            item["document"]["id"] for item in replay.json()["results"]
        ] == imported_ids

        after = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-archive-company"
        )
        assert after.status_code == 200
        assert {row["id"] for row in after.json()} == {existing_id, *imported_ids}
        assert len(after.json()) == 3


def test_zip_archive_confirmation_requires_signed_preview_bound_to_exact_request(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    archive_a = _build_document_zip([
        ("first.pdf", b"%PDF-1.7\\nfirst approved bytes\\n"),
    ])
    archive_b = _build_document_zip([
        ("first.pdf", b"%PDF-1.7\\nchanged bytes after preview\\n"),
    ])
    key = "candidate143-preview-binding-key"

    with TestClient(app) as client:
        contract = create_contract(client, "zip-preview-binding-company")
        url = (
            f"/api/contracts/{contract['id']}/documents/archive-import"
            "?company_id=zip-preview-binding-company"
        )
        without_preview = client.post(
            url + "&confirm=true",
            headers={"Idempotency-Key": key},
            files={"archive": ("approved.zip", archive_a, "application/zip")},
        )
        assert without_preview.status_code == 428, without_preview.text

        preview = client.post(
            url,
            headers={"Idempotency-Key": key},
            files={"archive": ("approved.zip", archive_a, "application/zip")},
        )
        assert preview.status_code == 200, preview.text
        preview_token = preview.json()["preview_token"]

        changed_bytes = client.post(
            url + "&confirm=true",
            headers={
                "Idempotency-Key": key,
                "X-Document-Archive-Preview": preview_token,
            },
            files={"archive": ("approved.zip", archive_b, "application/zip")},
        )
        assert changed_bytes.status_code == 409, changed_bytes.text

        changed_key = client.post(
            url + "&confirm=true",
            headers={
                "Idempotency-Key": "candidate143-different-idempotency-key",
                "X-Document-Archive-Preview": preview_token,
            },
            files={"archive": ("approved.zip", archive_a, "application/zip")},
        )
        assert changed_key.status_code == 409, changed_key.text

        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-preview-binding-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_zip_preview_token_is_bound_to_the_authenticated_actor(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    token = documents_module._create_archive_preview_token(
        company_id="zip-preview-actor-company",
        contract_id=17,
        version_number=3,
        filename="approved.zip",
        archive_sha256="a" * 64,
        archive_size_bytes=123,
        idempotency_key="candidate143-actor-binding-key",
        actor_user_id=101,
    )

    from fastapi import HTTPException

    common = {
        "company_id": "zip-preview-actor-company",
        "contract_id": 17,
        "version_number": 3,
        "filename": "approved.zip",
        "archive_sha256": "a" * 64,
        "archive_size_bytes": 123,
        "idempotency_key": "candidate143-actor-binding-key",
    }
    documents_module._verify_archive_preview_token(
        token, **common, actor_user_id=101
    )
    with pytest.raises(HTTPException) as denied:
        documents_module._verify_archive_preview_token(
            token, **common, actor_user_id=202
        )
    assert denied.value.status_code == 409

    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(HTTPException) as invalid_signature:
        documents_module._verify_archive_preview_token(
            tampered, **common, actor_user_id=101
        )
    assert invalid_signature.value.status_code == 409

    issued_at = int(documents_module.time.time())
    monkeypatch.setattr(
        documents_module.time,
        "time",
        lambda: issued_at + documents_module._ARCHIVE_PREVIEW_TTL_SECONDS + 1,
    )
    with pytest.raises(HTTPException) as expired:
        documents_module._verify_archive_preview_token(
            token, **common, actor_user_id=101
        )
    assert expired.value.status_code == 409


def test_zip_archive_with_rejected_entry_cannot_be_confirmed_or_partially_written(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    archive_bytes = _build_document_zip([
        ("valid.pdf", b"%PDF-1.7\nvalid\n"),
        ("malware.exe", b"MZ\x00\x01not-an-accepted-document"),
    ])

    with TestClient(app) as client:
        contract = create_contract(client, "zip-invalid-company")
        headers = {"Idempotency-Key": "candidate142-zip-batch-key-002"}
        preview = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-invalid-company",
            headers=headers,
            files={"archive": ("mixed.zip", archive_bytes, "application/zip")},
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["ready_files"] == 1
        assert preview.json()["rejected_files"] == 1
        assert preview.json()["stored"] == 0
        assert preview.json()["results"][1]["status"] == "rejected"
        preview_token = preview.json()["preview_token"]

        confirmed = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-invalid-company&confirm=true",
            headers={**headers, "X-Document-Archive-Preview": preview_token},
            files={"archive": ("mixed.zip", archive_bytes, "application/zip")},
        )
        assert confirmed.status_code == 422, confirmed.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-invalid-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_zip_archive_rejects_path_traversal_and_symlink_entries(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")

    traversal = _build_document_zip([
        ("../outside.pdf", b"%PDF-1.7\noutside\n"),
    ])
    symlink_buffer = io.BytesIO()
    with zipfile.ZipFile(symlink_buffer, mode="w") as archive:
        info = zipfile.ZipInfo("link.pdf")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "target.pdf")
    symlink_zip = symlink_buffer.getvalue()

    with TestClient(app) as client:
        contract = create_contract(client, "zip-unsafe-company")
        url = f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-unsafe-company"
        headers = {"Idempotency-Key": "candidate142-zip-batch-key-003"}
        for archive_bytes, filename in (
            (traversal, "traversal.zip"),
            (symlink_zip, "symlink.zip"),
        ):
            response = client.post(
                url,
                headers=headers,
                files={"archive": (filename, archive_bytes, "application/zip")},
            )
            assert response.status_code == 422, response.text

        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-unsafe-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_zip_archive_enforces_entry_count_and_expansion_ratio(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    too_many = _build_document_zip([
        (f"entry-{index}.pdf", b"%PDF-1.7\nx\n") for index in range(21)
    ])
    high_ratio = _build_document_zip([
        ("compressed.pdf", b"%PDF-1.7\n" + (b"0" * (1024 * 1024)))
    ])

    with TestClient(app) as client:
        contract = create_contract(client, "zip-limits-company")
        url = f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-limits-company"
        headers = {"Idempotency-Key": "candidate142-zip-batch-key-004"}
        count_rejected = client.post(
            url,
            headers=headers,
            files={"archive": ("many.zip", too_many, "application/zip")},
        )
        assert count_rejected.status_code == 413, count_rejected.text
        ratio_rejected = client.post(
            url,
            headers=headers,
            files={"archive": ("ratio.zip", high_ratio, "application/zip")},
        )
        assert ratio_rejected.status_code == 413, ratio_rejected.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-limits-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_zip_archive_partial_commit_recovers_with_same_key_and_same_bytes(
    monkeypatch, tmp_path
):
    from fastapi import HTTPException

    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    archive_bytes = _build_document_zip([
        ("zip-first.pdf", b"%PDF-1.7\nfirst archive item\n"),
        ("zip-second.pdf", b"%PDF-1.7\nsecond archive item\n"),
    ])
    original_persist = documents_module._persist_contract_document
    fail_second_once = {"armed": True}

    def fail_second_persist_once(**kwargs):
        if kwargs["filename"] == "zip-second.pdf" and fail_second_once["armed"]:
            fail_second_once["armed"] = False
            raise HTTPException(503, "transient archive item failure")
        return original_persist(**kwargs)

    monkeypatch.setattr(
        documents_module, "_persist_contract_document", fail_second_persist_once
    )

    with TestClient(app) as client:
        contract = create_contract(client, "zip-partial-retry-company")
        key = "candidate142-zip-partial-retry-key"
        url = (
            f"/api/contracts/{contract['id']}/documents/archive-import"
            "?company_id=zip-partial-retry-company"
        )
        payload = {"archive": ("partial-retry.zip", archive_bytes, "application/zip")}
        preview = client.post(url, headers={"Idempotency-Key": key}, files=payload)
        assert preview.status_code == 200, preview.text
        assert preview.json()["stored"] == 0
        preview_token = preview.json()["preview_token"]
        confirm_headers = {
            "Idempotency-Key": key,
            "X-Document-Archive-Preview": preview_token,
        }

        partial = client.post(
            url + "&confirm=true",
            headers=confirm_headers,
            files=payload,
        )
        assert partial.status_code == 207, partial.text
        partial_body = partial.json()
        assert partial_body["created"] == 1
        assert partial_body["replayed"] == 0
        assert partial_body["failed"] == 1
        assert partial_body["atomic"] is False
        first_id = partial_body["results"][0]["document"]["id"]
        assert partial_body["results"][1]["status"] == "failed"

        after_partial = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-partial-retry-company"
        )
        assert after_partial.status_code == 200
        assert [row["id"] for row in after_partial.json()] == [first_id]

        retry = client.post(
            url + "&confirm=true",
            headers=confirm_headers,
            files=payload,
        )
        assert retry.status_code == 201, retry.text
        retry_body = retry.json()
        assert retry_body["created"] == 1
        assert retry_body["replayed"] == 1
        assert retry_body["failed"] == 0
        assert retry_body["results"][0]["document"]["id"] == first_id
        assert retry_body["results"][0]["status"] == "replayed"
        assert retry_body["results"][1]["status"] == "created"

        final_list = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-partial-retry-company"
        )
        assert final_list.status_code == 200
        assert len(final_list.json()) == 2


def test_zip_archive_rejects_invalid_container_duplicate_paths_and_unknown_compression(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    duplicate_path = _build_document_zip([
        ("same.pdf", b"%PDF-1.7\nfirst\n"),
        ("same.pdf", b"%PDF-1.7\nsecond\n"),
    ])
    unsupported_compression = bytearray(_build_document_zip([
        ("unsupported.pdf", b"%PDF-1.7\nunsupported method\n"),
    ]))
    local_header = unsupported_compression.find(b"PK\x03\x04")
    central_header = unsupported_compression.find(b"PK\x01\x02")
    assert local_header >= 0 and central_header >= 0
    unsupported_compression[local_header + 8:local_header + 10] = (99).to_bytes(2, "little")
    unsupported_compression[central_header + 10:central_header + 12] = (99).to_bytes(2, "little")

    with TestClient(app) as client:
        contract = create_contract(client, "zip-container-validation-company")
        url = f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-container-validation-company"
        requests = [
            (b"not a zip archive", "invalid.zip", 422),
            (duplicate_path, "duplicate-path.zip", 422),
            (bytes(unsupported_compression), "unsupported-compression.zip", 422),
        ]
        for index, (archive_bytes, filename, status_code) in enumerate(requests):
            response = client.post(
                url,
                headers={"Idempotency-Key": f"candidate142-zip-invalid-key-{index:02d}"},
                files={"archive": (filename, archive_bytes, "application/zip")},
            )
            assert response.status_code == status_code, response.text

        wrong_extension = client.post(
            url,
            headers={"Idempotency-Key": "candidate142-zip-wrong-ext-001"},
            files={"archive": ("not-an-archive.pdf", b"%PDF-1.7\nnot zip\n", "application/pdf")},
        )
        assert wrong_extension.status_code == 415, wrong_extension.text

        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-container-validation-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_zip_archive_duplicate_evidence_never_crosses_company_boundaries(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    contents = b"%PDF-1.7\nsame document bytes\n"
    archive_bytes = _build_document_zip([("same.pdf", contents)])

    with TestClient(app) as client:
        first_contract = create_contract(client, "zip-tenant-a", "ZIP-A-001")
        first_upload = client.post(
            f"/api/contracts/{first_contract['id']}/documents?company_id=zip-tenant-a",
            files={"file": ("existing.pdf", contents, "application/pdf")},
        )
        assert first_upload.status_code == 201, first_upload.text

        second_contract = create_contract(client, "zip-tenant-b", "ZIP-B-001")
        second_preview = client.post(
            f"/api/contracts/{second_contract['id']}/documents/archive-import?company_id=zip-tenant-b",
            headers={"Idempotency-Key": "candidate142-zip-tenant-b-key"},
            files={"archive": ("tenant-b.zip", archive_bytes, "application/zip")},
        )
        assert second_preview.status_code == 200, second_preview.text
        item = second_preview.json()["results"][0]
        assert item["duplicate_check"]["status"] == "no_exact_match_found"
        assert item["duplicate_check"]["match_count"] == 0
        assert item["duplicate_check"]["matches"] == []
        assert second_preview.json()["stored"] == 0


def test_zip_archive_sanitizes_preview_path_and_rejects_corrupt_compressed_data(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    safe_content = b"%PDF-1.7\nvalid document\n"
    odd_name_zip = _build_document_zip([
        ("attachments/report\u202e.pdf", safe_content),
    ])

    corrupt = bytearray(_build_document_zip([
        ("corrupt.pdf", safe_content),
    ]))
    with zipfile.ZipFile(io.BytesIO(corrupt), mode="r") as archive:
        info = archive.infolist()[0]
        data_offset = (
            info.header_offset
            + 30
            + len(info.filename.encode("utf-8"))
            + len(info.extra)
        )
    corrupt[data_offset + 1] ^= 0x7F

    with TestClient(app) as client:
        contract = create_contract(client, "zip-sanitization-company")
        url = (
            f"/api/contracts/{contract['id']}/documents/archive-import"
            "?company_id=zip-sanitization-company"
        )
        safe_preview = client.post(
            url,
            headers={"Idempotency-Key": "candidate142-zip-sanitize-key"},
            files={"archive": ("odd-name.zip", odd_name_zip, "application/zip")},
        )
        assert safe_preview.status_code == 200, safe_preview.text
        path_value = safe_preview.json()["results"][0]["archive_path"]
        assert "\u202e" not in path_value
        assert "\n" not in path_value
        assert safe_preview.json()["stored"] == 0

        corrupt_preview = client.post(
            url,
            headers={"Idempotency-Key": "candidate142-zip-corrupt-key"},
            files={"archive": ("corrupt.zip", bytes(corrupt), "application/zip")},
        )
        assert corrupt_preview.status_code == 422, corrupt_preview.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-sanitization-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []



def test_zip_archive_with_spoofed_docx_is_rejected_before_any_document_write(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    fake_docx = io.BytesIO()
    with zipfile.ZipFile(fake_docx, "w") as archive:
        archive.writestr("payload.txt", "not an Office document")
    archive_bytes = _build_document_zip([
        ("valid.pdf", b"%PDF-1.7\nvalid archive member\n"),
        ("misleading.docx", fake_docx.getvalue()),
    ])

    with TestClient(app) as client:
        contract = create_contract(client, "zip-fake-office-company")
        key = "candidate166-zip-fake-office-key"
        with connect() as db:
            intents_before = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents"
            ).fetchone()["total"]
        preview = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-fake-office-company",
            headers={"Idempotency-Key": key},
            files={"archive": ("mixed-office.zip", archive_bytes, "application/zip")},
        )
        assert preview.status_code == 200, preview.text
        body = preview.json()
        assert body["stored"] == 0
        assert body["ready_files"] == 1
        assert body["rejected_files"] == 1
        assert body["results"][1]["status"] == "rejected"
        assert body["results"][1]["error_code"] == "unsupported_or_invalid_file"

        with connect() as db:
            intents_after_preview = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents"
            ).fetchone()["total"]
        assert intents_after_preview == intents_before

        confirmed = client.post(
            f"/api/contracts/{contract['id']}/documents/archive-import?company_id=zip-fake-office-company&confirm=true",
            headers={
                "Idempotency-Key": key,
                "X-Document-Archive-Preview": body["preview_token"],
            },
            files={"archive": ("mixed-office.zip", archive_bytes, "application/zip")},
        )
        assert confirmed.status_code == 422, confirmed.text
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id=zip-fake-office-company"
        )
        assert listed.status_code == 200
        assert listed.json() == []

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

def test_document_upload_commit_failure_resumes_same_intent(monkeypatch, tmp_path):
    """A database COMMIT error must not leave an encrypted object without metadata."""
    import app.documents as documents_module

    store_root = tmp_path / "encrypted-store"
    configure_document_store(monkeypatch, store_root)
    document_bytes = b"%PDF-1.7\\ncommit failure cleanup check\\n"
    original_connect = documents_module.connect

    class FailFinalCommitConnection:
        def __init__(self, connection):
            self.connection = connection
            self.fail_final_commit = False

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def execute(self, statement, parameters=None):
            if "INSERT INTO contract_documents" in statement:
                self.fail_final_commit = True
            return self.connection.execute(statement, parameters or ())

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
            if self.fail_final_commit:
                self.connection.rollback()
                raise RuntimeError("simulated final metadata COMMIT failure")
            self.connection.commit()

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_contract(client, "document-commit-failure-company")
        monkeypatch.setattr(
            documents_module,
            "connect",
            lambda: FailFinalCommitConnection(original_connect()),
        )
        idempotency_key = "upload-commit-failure-key-0001"
        response = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id=document-commit-failure-company",
            headers={"Idempotency-Key": idempotency_key},
            files={"file": ("commit-failure.pdf", document_bytes, "application/pdf")},
        )
        assert response.status_code == 503

        # Retry after the failed COMMIT acknowledgement using the same key.
        monkeypatch.setattr(documents_module, "connect", original_connect)
        replay = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id=document-commit-failure-company",
            headers={"Idempotency-Key": idempotency_key},
            files={"file": ("commit-failure.pdf", document_bytes, "application/pdf")},
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("Idempotency-Replayed") == "true"

    with connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE company_id=?",
            ("document-commit-failure-company",),
        ).fetchone()
        assert row["total"] == 1
    encrypted_objects = list(store_root.rglob("*.enc"))
    assert len(encrypted_objects) == 1
    with connect() as db:
        intent = db.execute(
            "SELECT state FROM document_write_intents WHERE company_id=?",
            ("document-commit-failure-company",),
        ).fetchone()
        assert intent is not None
        assert intent["state"] == "COMMITTED"



def _assert_generated_document_commit_failure_resumes_same_intent(
    monkeypatch, tmp_path, *, document_format: str
):
    """Generated DOCX/PDF writes must clean encrypted objects on COMMIT failure."""
    import app.documents as documents_module

    company_id = f"document-{document_format}-commit-failure"
    store_root = tmp_path / f"encrypted-store-{document_format}"
    configure_document_store(monkeypatch, store_root)
    original_connect = documents_module.connect

    # Isolate document persistence from rendering-engine differences. The route
    # still validates the native file signature and exercises its real DB/store path.
    generated_bytes = (
        b"PK\x03\x04generated-docx-fixture"
        if document_format == "docx"
        else b"%PDF-1.7\ngenerated-pdf-fixture\n%%EOF"
    )
    renderer_name = f"render_contract_{document_format}"
    monkeypatch.setattr(
        documents_module, renderer_name, lambda **_kwargs: generated_bytes
    )

    class FailFinalCommitConnection:
        def __init__(self, connection):
            self.connection = connection
            self.fail_final_commit = False

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def execute(self, statement, parameters=None):
            if "INSERT INTO contract_documents" in statement:
                self.fail_final_commit = True
            return self.connection.execute(statement, parameters or ())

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
            if self.fail_final_commit:
                self.connection.rollback()
                raise RuntimeError("simulated final metadata COMMIT failure")
            self.connection.commit()

    route = (
        "generate-docx" if document_format == "docx" else "generate-pdf"
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        template = client.post(
            "/api/templates",
            json={
                "company_id": company_id,
                "code": f"COMMIT-{document_format.upper()}",
                "name": f"Commit failure {document_format.upper()} fixture",
                "body": "متن آزمایشی قرارداد",
                "category": "خدمات",
            },
        )
        assert template.status_code == 201, template.text
        template_id = template.json()["id"]

        submitted = client.post(
            f"/api/templates/{template_id}/submit?company_id={company_id}"
        )
        assert submitted.status_code == 200, submitted.text
        approved = client.post(
            f"/api/templates/{template_id}/approve?company_id={company_id}"
        )
        assert approved.status_code == 200, approved.text
        published = client.post(
            f"/api/templates/{template_id}/publish?company_id={company_id}"
        )
        assert published.status_code == 200, published.text

        contract = client.post(
            f"/api/templates/{template_id}/contracts",
            json={
                "company_id": company_id,
                "contract_number": f"COMMIT-{document_format.upper()}-001",
                "title": f"قرارداد آزمایشی {document_format.upper()}",
                "created_by": "document-commit-regression",
            },
        )
        assert contract.status_code == 201, contract.text

        monkeypatch.setattr(
            documents_module,
            "connect",
            lambda: FailFinalCommitConnection(original_connect()),
        )
        idempotency_key = f"generated-{document_format}-commit-failure-0001"
        response = client.post(
            f"/api/contracts/{contract.json()['id']}/documents/{route}"
            f"?company_id={company_id}",
            headers={"Idempotency-Key": idempotency_key},
        )
        assert response.status_code == 503, response.text

        # Resume the same PREPARED/OBJECT_WRITTEN operation without rewriting
        # the encrypted object or allocating another document ID.
        monkeypatch.setattr(documents_module, "connect", original_connect)
        replay = client.post(
            f"/api/contracts/{contract.json()['id']}/documents/{route}"
            f"?company_id={company_id}",
            headers={"Idempotency-Key": idempotency_key},
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("Idempotency-Replayed") == "true"

    with connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS total FROM contract_documents WHERE company_id=?",
            (company_id,),
        ).fetchone()
        assert row["total"] == 1
    encrypted_objects = list(store_root.rglob("*.enc"))
    assert len(encrypted_objects) == 1
    with connect() as db:
        intent = db.execute(
            "SELECT state FROM document_write_intents WHERE company_id=?", (company_id,)
        ).fetchone()
        assert intent is not None
        assert intent["state"] == "COMMITTED"


def test_generated_docx_commit_failure_resumes_same_intent(monkeypatch, tmp_path):
    _assert_generated_document_commit_failure_resumes_same_intent(
        monkeypatch, tmp_path, document_format="docx"
    )


def test_generated_pdf_commit_failure_resumes_same_intent(monkeypatch, tmp_path):
    _assert_generated_document_commit_failure_resumes_same_intent(
        monkeypatch, tmp_path, document_format="pdf"
    )


def test_encrypted_document_store_never_overwrites_an_existing_object_key(monkeypatch, tmp_path):
    from app.documents import EncryptedDocumentStore

    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    store = EncryptedDocumentStore()
    document_id = "a" * 32
    object_key = "aa/" + document_id + ".enc"
    original = b"%PDF-1.7\\noriginal content\\n"
    replacement = b"%PDF-1.7\\nreplacement content\\n"

    first_digest = store.write(
        object_key=object_key,
        company_id="no-clobber-company",
        contract_id=101,
        version_number=1,
        document_id=document_id,
        plaintext=original,
    )
    with pytest.raises(FileExistsError):
        store.write(
            object_key=object_key,
            company_id="no-clobber-company",
            contract_id=101,
            version_number=1,
            document_id=document_id,
            plaintext=replacement,
        )

    assert store.exists(object_key)
    assert store.read(
        object_key=object_key,
        company_id="no-clobber-company",
        contract_id=101,
        version_number=1,
        document_id=document_id,
    ) == original
    assert store.ciphertext_sha256(object_key) == first_digest


def _raise_document_audit_outage(*args, **kwargs):
    raise OSError("simulated document audit store outage")


def test_document_upload_audit_failure_keeps_object_and_retries_same_intent(monkeypatch, tmp_path):
    import app.audit as audit_module

    store_root = tmp_path / "encrypted-store"
    configure_document_store(monkeypatch, store_root)
    original_audit = audit_module.write_audit
    company = "document-audit-retry-company"
    document_bytes = b"%PDF-1.7\naudit failure retry fixture\n%%EOF"
    idempotency_key = "document-audit-retry-key-0001"

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_contract(client, company)
        monkeypatch.setattr(audit_module, "write_audit", _raise_document_audit_outage)
        failed = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id={company}",
            headers={"Idempotency-Key": idempotency_key},
            files={"file": ("audit-retry.pdf", document_bytes, "application/pdf")},
        )
        assert failed.status_code == 503, failed.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in failed.json()["detail"]
        assert failed.headers.get("Retry-After") == "2"

        with connect() as db:
            intent = db.execute(
                """SELECT state,lease_owner FROM document_write_intents
                   WHERE company_id=? AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()
            documents = db.execute(
                "SELECT COUNT(*) AS n FROM contract_documents WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_document'""",
                (company,),
            ).fetchone()["n"]
        assert intent is not None
        assert intent["state"] == "OBJECT_WRITTEN"
        assert intent["lease_owner"] is None
        assert documents == 0
        assert audits == 0
        assert len(list(store_root.rglob("*.enc"))) == 1

        monkeypatch.setattr(audit_module, "write_audit", original_audit)
        replay = client.post(
            f"/api/contracts/{contract['id']}/documents?company_id={company}",
            headers={"Idempotency-Key": idempotency_key},
            files={"file": ("audit-retry.pdf", document_bytes, "application/pdf")},
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("Idempotency-Replayed") == "true"

    with connect() as db:
        intent = db.execute(
            """SELECT state FROM document_write_intents
               WHERE company_id=? AND idempotency_key=?""",
            (company, idempotency_key),
        ).fetchone()
        documents = db.execute(
            "SELECT COUNT(*) AS n FROM contract_documents WHERE company_id=?",
            (company,),
        ).fetchone()["n"]
        audits = db.execute(
            """SELECT COUNT(*) AS n FROM audit_events
               WHERE company_id=? AND entity_type='contract_document'""",
            (company,),
        ).fetchone()["n"]
    assert intent["state"] == "COMMITTED"
    assert documents == 1
    assert audits == 1
    assert len(list(store_root.rglob("*.enc"))) == 1

def test_batch_audit_failure_is_reported_per_file_and_same_key_retry_recovers(
    monkeypatch, tmp_path
):
    """A batch may partially commit, but audit-failed files stay retryable and explicit."""
    configure_document_store(monkeypatch, tmp_path / "encrypted-store")
    from app import audit as audit_module

    original_write_audit = audit_module.write_audit
    audit_calls = {"count": 0}

    def fail_first_audit_once(*args, **kwargs):
        audit_calls["count"] += 1
        if audit_calls["count"] == 1:
            raise OSError("simulated batch document audit store outage")
        return original_write_audit(*args, **kwargs)

    batch_key = "candidate-batch-audit-failure-001"
    files = [
        ("files", ("first-audit-retry.pdf", b"%PDF-1.7\\nfirst retry item\\n", "application/pdf")),
        ("files", ("second-audit-success.pdf", b"%PDF-1.7\\nsecond committed item\\n", "application/pdf")),
    ]

    with TestClient(app, raise_server_exceptions=False) as client:
        contract = create_contract(client, "batch-audit-failure-company")
        contract_id = contract["id"]
        path = (
            f"/api/contracts/{contract_id}/documents/batch"
            "?company_id=batch-audit-failure-company"
        )
        monkeypatch.setattr("app.audit.write_audit", fail_first_audit_once)
        first_attempt = client.post(
            path, headers={"Idempotency-Key": batch_key}, files=files
        )

        assert first_attempt.status_code == 207, first_attempt.text
        first_body = first_attempt.json()
        assert first_body["created"] == 1
        assert first_body["replayed"] == 0
        assert first_body["failed"] == 1
        assert first_body["complete"] is False
        assert first_body["retry_with_same_idempotency_key"] is True
        assert first_body["results"][0]["status"] == "failed"
        assert first_body["results"][0]["error"]["status_code"] == 503
        assert first_body["results"][1]["status"] == "created"

        with connect() as db:
            intent_states = {
                row["original_filename"]: row["state"]
                for row in db.execute(
                    """SELECT original_filename,state FROM document_write_intents
                       WHERE company_id=? AND operation_kind='upload'""",
                    ("batch-audit-failure-company",),
                ).fetchall()
            }
            document_count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_documents WHERE company_id=?",
                ("batch-audit-failure-company",),
            ).fetchone()["n"]
        assert intent_states["first-audit-retry.pdf"] == "OBJECT_WRITTEN"
        assert intent_states["second-audit-success.pdf"] == "COMMITTED"
        assert document_count == 1
        assert len(list((tmp_path / "encrypted-store").rglob("*.enc"))) == 2

        monkeypatch.setattr("app.audit.write_audit", original_write_audit)
        retry = client.post(path, headers={"Idempotency-Key": batch_key}, files=files)
        assert retry.status_code == 200, retry.text
        retry_body = retry.json()
        assert retry_body["created"] == 0
        assert retry_body["replayed"] == 2
        assert retry_body["failed"] == 0
        assert retry_body["complete"] is True
        assert [item["status"] for item in retry_body["results"]] == ["replayed", "replayed"]

        with connect() as db:
            final_intents = db.execute(
                """SELECT COUNT(*) AS n FROM document_write_intents
                   WHERE company_id=? AND operation_kind='upload' AND state='COMMITTED'""",
                ("batch-audit-failure-company",),
            ).fetchone()["n"]
            final_documents = db.execute(
                "SELECT COUNT(*) AS n FROM contract_documents WHERE company_id=?",
                ("batch-audit-failure-company",),
            ).fetchone()["n"]
            final_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_document'
                     AND action='contract.document_uploaded'""",
                ("batch-audit-failure-company",),
            ).fetchone()["n"]

        assert final_intents == 2
        assert final_documents == 2
        assert final_audits == 2
        assert len(list((tmp_path / "encrypted-store").rglob("*.enc"))) == 2

