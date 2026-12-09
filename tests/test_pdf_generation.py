from __future__ import annotations

import base64
import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

pytest.importorskip("arabic_reshaper")
pytest.importorskip("bidi")

from app.database import DB_PATH, connect
from app.main import app

COMPANY = "pdf-generation-company"


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def configure_document_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def create_published_template(client: TestClient, body: str) -> int:
    response = client.post("/api/templates", json={
        "company_id": COMPANY,
        "code": "PDF-SERVICE-01",
        "name": "الگوی قرارداد خدمات",
        "category": "خدمات",
        "body": body,
    })
    assert response.status_code == 201, response.text
    template_id = response.json()["id"]
    for action in ("submit", "approve", "publish"):
        result = client.post(f"/api/templates/{template_id}/{action}?company_id={COMPANY}")
        assert result.status_code == 200, result.text
    return template_id


def create_contract_from_template(client: TestClient, template_id: int) -> dict:
    response = client.post(f"/api/templates/{template_id}/contracts", json={
        "company_id": COMPANY,
        "contract_number": "CTR-PDF-001",
        "title": "قرارداد خدمات پشتیبانی",
        "contract_type": "service",
        "counterparty_name": "شرکت نمونه طرف قرارداد",
        "counterparty_registration_no": "1234567890",
        "responsible_person": "مدیر قرارداد",
        "amount_minor": 15000000,
        "currency": "IRR",
        "start_date": "2026-12-01",
        "end_date": "2027-11-30",
        "notes": "یادداشت داخلی",
        "created_by": "pdf-test-author",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_render_pdf_embeds_persian_font_and_handles_mixed_rtl_text():
    from app.pdf_generation import render_contract_pdf

    contract = {
        "company_id": COMPANY,
        "contract_number": "CTR-PDF-77",
        "title": "قرارداد خدمات پشتیبانی",
        "contract_type": "service",
        "counterparty_name": "شرکت نمونه",
        "counterparty_registration_no": "REG-1",
        "responsible_person": "مسئول قرارداد",
        "amount_minor": 123456,
        "currency": "IRR",
        "start_date": "2026-12-01",
        "end_date": "2027-11-30",
        "notes": "یادداشت داخلی",
        "created_at": "2026-12-09T00:00:00Z",
    }
    template = {
        "code": "SVC-01",
        "name_snapshot": "الگوی خدمات",
        "category_snapshot": "خدمات",
        "version_number": 4,
    }
    body = (
        "شماره قرارداد CTR-PDF-77\n"
        "طرف قرارداد: شرکت نمونه\n"
        "مبلغ: 123456 IRR\n"
        "شروع: 2026-12-01 پایان: 2027-11-30\n"
        "شناسه: ABC-123 / کد پیگیری 9001\n"
    )
    generated = render_contract_pdf(
        contract=contract,
        template=template,
        body_snapshot=body,
        generated_at="2026-12-09T00:01:00+00:00",
    )
    assert generated.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(generated))
    assert len(reader.pages) == 1
    assert reader.metadata.title == "قرارداد خدمات پشتیبانی"
    fonts = reader.pages[0]["/Resources"].get_object()["/Font"].get_object()
    assert fonts
    assert any("Noto" in str(font.get_object().get("/BaseFont", "")) for font in fonts.values())
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "CTR-PDF-77" in extracted
    assert "ABC-123" in extracted

    long_pdf = render_contract_pdf(
        contract=contract,
        template=template,
        body_snapshot="\n".join(["بند تعهدات و شرایط قرارداد با شناسه CTR-PDF-77"] * 120),
        generated_at="2026-12-09T00:01:00+00:00",
    )
    assert len(PdfReader(BytesIO(long_pdf)).pages) >= 2


def test_generate_pdf_uses_exact_template_and_encrypted_document_store(monkeypatch, tmp_path):
    store_root = tmp_path / "encrypted-documents"
    configure_document_store(monkeypatch, store_root)
    template_body = (
        "این قرارداد بین {{counterparty_name}} و شرکت {{company_id}} منعقد می‌شود.\n"
        "شماره: {{contract_number}}\n"
        "عنوان: {{title}}\n"
        "مدت: از {{start_date}} تا {{end_date}}\n"
        "مبلغ: {{amount_minor}} {{currency}}"
    )

    with TestClient(app) as client:
        template_id = create_published_template(client, template_body)
        contract = create_contract_from_template(client, template_id)
        contract_id = contract["id"]
        before_versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={COMPANY}"
        ).json()
        original_body = before_versions[0]["body_snapshot"]

        generated = client.post(
            f"/api/contracts/{contract_id}/documents/generate-pdf?company_id={COMPANY}"
        )
        assert generated.status_code == 201, generated.text
        metadata = generated.json()
        assert metadata["media_type"] == "application/pdf"
        assert metadata["version_number"] == 1
        assert metadata["original_filename"].endswith("_draft.pdf")
        downloaded = client.get(
            f"/api/contracts/{contract_id}/documents/{metadata['id']}/download?company_id={COMPANY}"
        )
        assert downloaded.status_code == 200
        assert downloaded.content.startswith(b"%PDF-")
        assert metadata["sha256"] == hashlib.sha256(downloaded.content).hexdigest()

        encrypted_path = store_root / metadata["id"][:2] / f"{metadata['id']}.enc"
        encrypted_bytes = encrypted_path.read_bytes()
        assert encrypted_bytes.startswith(b"HSDOC1")
        assert b"CTR-PDF-001" not in encrypted_bytes

        reader = PdfReader(BytesIO(downloaded.content))
        extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert "CTR-PDF-001" in extracted
        assert "15000000" in extracted

        after_versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={COMPANY}"
        ).json()
        assert after_versions[0]["body_snapshot"] == original_body
        current = client.get(
            f"/api/contracts?company_id={COMPANY}&q=CTR-PDF-001"
        ).json()[0]
        assert current["status"] == "draft"
        assert current["current_version"] == 1
        assert current["approved_version"] is None

        with connect() as db:
            audit = db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE entity_type='contract_document' AND entity_id=?""",
                (metadata["id"],),
            ).fetchone()
        assert audit["action"] == "contract.document_generated"
        assert '"template_version":1' in audit["details_json"]
        assert '"format":"pdf"' in audit["details_json"]
        assert '"draft_only":true' in audit["details_json"]


def test_generate_pdf_rejects_missing_provenance_and_submitted_contracts(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        manual = client.post("/api/contracts", json={
            "company_id": COMPANY,
            "contract_number": "MANUAL-PDF-001",
            "title": "قرارداد بدون الگو",
        })
        assert manual.status_code == 201
        rejected = client.post(
            f"/api/contracts/{manual.json()['id']}/documents/generate-pdf?company_id={COMPANY}"
        )
        assert rejected.status_code == 409

        template_id = create_published_template(client, "متن قرارداد {{contract_number}}")
        contract = create_contract_from_template(client, template_id)
        submitted = client.post(
            f"/api/contracts/{contract['id']}/transition?target=review&company_id={COMPANY}"
        )
        assert submitted.status_code == 200
        rejected = client.post(
            f"/api/contracts/{contract['id']}/documents/generate-pdf?company_id={COMPANY}"
        )
        assert rejected.status_code == 409
        assert "پیش‌نویس فعال" in rejected.json()["detail"]
        assert client.get(
            f"/api/contracts/{contract['id']}/documents?company_id={COMPANY}"
        ).json() == []


def test_generate_pdf_rejects_unknown_placeholder_without_persisting(monkeypatch, tmp_path):
    store_root = tmp_path / "encrypted-documents"
    configure_document_store(monkeypatch, store_root)
    with TestClient(app) as client:
        template_id = create_published_template(
            client, "متن {{contract_number}} با نشانگر {{untrusted_expression}}"
        )
        contract = create_contract_from_template(client, template_id)
        response = client.post(
            f"/api/contracts/{contract['id']}/documents/generate-pdf?company_id={COMPANY}"
        )
        assert response.status_code == 422
        assert "untrusted_expression" in response.json()["detail"]
        assert client.get(
            f"/api/contracts/{contract['id']}/documents?company_id={COMPANY}"
        ).json() == []
        assert not list(store_root.rglob("*.enc")) if store_root.exists() else True
