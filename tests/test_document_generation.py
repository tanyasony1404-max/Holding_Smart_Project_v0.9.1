from __future__ import annotations

import base64
import hashlib
import io
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.documents import MIME_BY_EXTENSION
from app.main import app


COMPANY = "docx-generation-company"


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
        "code": "DOCX-SERVICE-01",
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
        "contract_number": "CTR-DOCX-001",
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
        "created_by": "docx-test-author",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_render_contract_docx_substitutes_allowlisted_fields_and_marks_rtl_draft():
    from app.document_generation import render_contract_docx

    contract = {
        "company_id": COMPANY,
        "contract_number": "CTR-100",
        "title": "قرارداد خدمات",
        "contract_type": "service",
        "counterparty_name": "شرکت نمونه",
        "counterparty_registration_no": "REG-1",
        "responsible_person": "مسئول قرارداد",
        "amount_minor": 123456,
        "currency": "IRR",
        "start_date": "2026-12-01",
        "end_date": "2027-11-30",
        "notes": "یادداشت",
        "created_at": "2026-12-09T00:00:00Z",
    }
    template = {
        "code": "SVC-01",
        "name_snapshot": "الگوی خدمات",
        "category_snapshot": "خدمات",
        "version_number": 4,
    }
    body = (
        "شماره {{ contract_number }}\n"
        "طرف قرارداد: {{counterparty_name}}\n"
        "مبلغ به واحد خرد: {{ amount_minor }} {{currency}}\n"
        "شروع: {{start_date}} پایان: {{end_date}}\n"
        "نسخه الگو: {{template_version}}"
    )
    generated = render_contract_docx(
        contract=contract,
        template=template,
        body_snapshot=body,
        generated_at="2026-12-09T00:01:00+00:00",
    )
    assert generated.startswith(b"PK\x03\x04")
    document = Document(io.BytesIO(generated))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    text = "\n".join(paragraphs)
    assert "شماره CTR-100" in text
    assert "شرکت نمونه" in text
    assert "123456 IRR" in text
    assert "نسخه الگو: 4" in text
    assert "{{" not in text and "}}" not in text
    assert "پیش‌نویس" in document.sections[0].footer.paragraphs[0].text
    assert "w:bidi" in document._element.xml
    assert "w:rtl" in document._element.xml


def test_render_rejects_unknown_and_malformed_placeholders():
    from app.document_generation import TemplateRenderError, render_template_text

    with pytest.raises(TemplateRenderError, match="پشتیبانی‌نشده"):
        render_template_text("متن {{unknown_field}}", {})
    with pytest.raises(TemplateRenderError, match="ناقص"):
        render_template_text("متن {{contract_number", {})


def test_generate_docx_uses_exact_published_template_and_encrypted_document_store(monkeypatch, tmp_path):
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
        assert contract["source_template_id"] == template_id
        assert contract["source_template_version"] == 1

        before_versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={COMPANY}"
        ).json()
        original_body = before_versions[0]["body_snapshot"]

        generated = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}"
        )
        assert generated.status_code == 201, generated.text
        metadata = generated.json()
        assert metadata["media_type"] == MIME_BY_EXTENSION[".docx"][0]
        assert metadata["version_number"] == 1
        assert metadata["original_filename"].endswith("_draft.docx")
        downloaded = client.get(
            f"/api/contracts/{contract_id}/documents/{metadata['id']}/download?company_id={COMPANY}"
        )
        assert downloaded.status_code == 200
        assert metadata["sha256"] == hashlib.sha256(downloaded.content).hexdigest()

        encrypted_path = store_root / metadata["id"][:2] / f"{metadata['id']}.enc"
        encrypted_bytes = encrypted_path.read_bytes()
        assert encrypted_bytes.startswith(b"HSDOC1")
        assert "شرکت نمونه طرف قرارداد".encode("utf-8") not in encrypted_bytes

        document = Document(io.BytesIO(downloaded.content))
        extracted = "\n".join(p.text for p in document.paragraphs)
        assert "CTR-DOCX-001" in extracted
        assert "شرکت نمونه طرف قرارداد" in extracted
        assert "15000000 IRR" in extracted
        assert "{{counterparty_name}}" not in extracted

        after_versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={COMPANY}"
        ).json()
        assert after_versions[0]["body_snapshot"] == original_body
        current = client.get(
            f"/api/contracts?company_id={COMPANY}&q=CTR-DOCX-001"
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
        assert '"draft_only":true' in audit["details_json"]


def test_generate_docx_rejects_contract_without_template_provenance(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        contract_response = client.post("/api/contracts", json={
            "company_id": COMPANY,
            "contract_number": "MANUAL-001",
            "title": "قرارداد بدون الگو",
        })
        assert contract_response.status_code == 201
        contract_id = contract_response.json()["id"]
        result = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}"
        )
        assert result.status_code == 409
        assert "الگوی مشخص" in result.json()["detail"]


def test_generate_docx_requires_draft_state_and_does_not_create_after_submission(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(client, "متن قرارداد {{contract_number}}")
        contract = create_contract_from_template(client, template_id)
        contract_id = contract["id"]
        submitted = client.post(
            f"/api/contracts/{contract_id}/transition?target=review&company_id={COMPANY}"
        )
        assert submitted.status_code == 200, submitted.text
        result = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}"
        )
        assert result.status_code == 409
        assert "پیش‌نویس فعال" in result.json()["detail"]
        listed = client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        )
        assert listed.status_code == 200
        assert listed.json() == []


def test_generate_docx_rejects_unknown_placeholder_without_persisting_document(monkeypatch, tmp_path):
    store_root = tmp_path / "encrypted-documents"
    configure_document_store(monkeypatch, store_root)
    with TestClient(app) as client:
        template_id = create_published_template(client, "متن {{contract_number}} با فیلد {{untrusted_expression}}")
        contract = create_contract_from_template(client, template_id)
        result = client.post(
            f"/api/contracts/{contract['id']}/documents/generate-docx?company_id={COMPANY}"
        )
        assert result.status_code == 422
        assert "untrusted_expression" in result.json()["detail"]
        listed = client.get(
            f"/api/contracts/{contract['id']}/documents?company_id={COMPANY}"
        )
        assert listed.status_code == 200
        assert listed.json() == []
        assert not list(store_root.rglob("*.enc")) if store_root.exists() else True


def test_generated_docx_uses_original_template_version_after_family_is_republished(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(
            client,
            "نسخه اول: {{contract_number}} / {{counterparty_name}}",
        )
        contract = create_contract_from_template(client, template_id)

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id={COMPANY}",
            json={"name": "الگوی خدمات نسخه دوم", "body": "نسخه دوم متفاوت", "category": "خدمات"},
        )
        assert revision.status_code == 201, revision.text
        for action in ("submit", "approve", "publish"):
            result = client.post(f"/api/templates/{template_id}/{action}?company_id={COMPANY}")
            assert result.status_code == 200, result.text

        versions = client.get(
            f"/api/templates/{template_id}/versions?company_id={COMPANY}"
        ).json()
        by_number = {row["version_number"]: row for row in versions}
        assert by_number[1]["status"] == "RETIRED"
        assert by_number[2]["status"] == "PUBLISHED"

        generated = client.post(
            f"/api/contracts/{contract['id']}/documents/generate-docx?company_id={COMPANY}"
        )
        assert generated.status_code == 201, generated.text
        metadata = generated.json()
        downloaded = client.get(
            f"/api/contracts/{contract['id']}/documents/{metadata['id']}/download?company_id={COMPANY}"
        )
        assert downloaded.status_code == 200
        document = Document(io.BytesIO(downloaded.content))
        output_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        assert "نسخه اول" in output_text
        assert "نسخه دوم متفاوت" not in output_text
        assert "CTR-DOCX-001" in output_text


def test_dashboard_exposes_docx_generation_control():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    page = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'id="generate-contract-docx" type="button"' in page
    assert "/documents/generate-docx?company_id=" in script
    assert "/documents/template-preflight?company_id=" in script
    assert "confirmContractTemplatePreflight(contractId,company,result)" in script
    assert "expected_current_version=" in script
    assert "String(preflight.contract_version)" in script
    assert "window.confirm(message)?report:null" in script
    assert "requiredness_policy" not in script  # The UI uses the API report, not a client-authored policy.
    assert "acknowledge_empty_fields=true" in script
    assert "سیاست مصوب اجباری/اختیاری بودن فیلدها برای این قالب هنوز ثبت نشده است" in script
    assert "button.disabled=true" in script


def test_generate_docx_requires_specialist_role(monkeypatch, tmp_path):
    from app.auth import create_user_membership

    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(client, "متن قرارداد {{contract_number}}")
        contract = create_contract_from_template(client, template_id)
        create_user_membership(
            "docx-reader@example.com", "DOCX Reader", "Docx-Reader-Password-2026",
            COMPANY, "user",
        )
        monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
        login = client.post("/api/auth/login", json={
            "email": "docx-reader@example.com", "password": "Docx-Reader-Password-2026",
        })
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        result = client.post(
            f"/api/contracts/{contract['id']}/documents/generate-docx?company_id={COMPANY}",
            headers=headers,
        )
        assert result.status_code == 403

def test_template_placeholder_inspection_distinguishes_empty_unknown_and_malformed_fields():
    from app.document_generation import inspect_template_placeholders

    report = inspect_template_placeholders(
        "شماره {{contract_number}}، شروع {{start_date}}، یادداشت {{notes}}",
        {
            "contract_number": "PREFLIGHT-001",
            "start_date": "",
            "notes": "   ",
        },
    )
    assert report["can_generate"] is True
    assert report["referenced_fields"] == ["contract_number", "notes", "start_date"]
    assert report["empty_fields"] == ["notes", "start_date"]
    assert report["unknown_fields"] == []
    assert report["malformed_placeholders"] is False

    unsupported = inspect_template_placeholders(
        "شماره {{contract_number}} و مقدار {{unapproved_field}}",
        {"contract_number": "PREFLIGHT-001"},
    )
    assert unsupported["can_generate"] is False
    assert unsupported["unknown_fields"] == ["unapproved_field"]

    malformed = inspect_template_placeholders(
        "شماره {{contract_number",
        {"contract_number": "PREFLIGHT-001"},
    )
    assert malformed["can_generate"] is False
    assert malformed["malformed_placeholders"] is True


def test_template_preflight_reports_empty_known_fields_without_inventing_requiredness(
    monkeypatch, tmp_path
):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    body = (
        "شماره {{contract_number}}\n"
        "طرف قرارداد {{counterparty_name}}\n"
        "شروع {{start_date}}\n"
        "مسئول {{responsible_person}}\n"
        "یادداشت {{notes}}"
    )
    with TestClient(app) as client:
        template_id = create_published_template(client, body)
        created = client.post(
            f"/api/templates/{template_id}/contracts",
            json={
                "company_id": COMPANY,
                "contract_number": "PREFLIGHT-EMPTY-001",
                "title": "قرارداد پیش‌بررسی فیلدهای خالی",
                "created_by": "preflight-test",
                "contract_type": "service",
                "counterparty_name": "",
                "counterparty_registration_no": "",
                "responsible_person": "",
                "amount_minor": None,
                "currency": "IRR",
                "start_date": None,
                "end_date": None,
                "notes": "",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        report = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert report.status_code == 200, report.text
        data = report.json()
        assert data["status"] == "warning"
        assert data["can_generate"] is True
        assert data["empty_fields"] == [
            "counterparty_name",
            "notes",
            "responsible_person",
            "start_date",
        ]
        assert data["unknown_fields"] == []
        assert data["malformed_placeholders"] is False
        assert data["requiredness_assessed"] is False
        assert data["requiredness_policy"] == "not_configured"
        assert data["empty_fields_are_blocking"] is False
        assert data["acknowledgement_required"] is True
        # The preflight is diagnostic only: no contract values or template body leak.
        assert "body_snapshot" not in data
        assert "counterparty_name" not in data
        assert "طرف قرارداد" not in str(data)

        # Empty known fields are not declared legally mandatory, but a direct API
        # caller must now acknowledge the same warning shown in the browser UI.
        blocked = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}"
        )
        assert blocked.status_code == 409, blocked.text
        assert "acknowledge_empty_fields=true" in blocked.json()["detail"]
        assert client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        ).json() == []

        generated = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}&acknowledge_empty_fields=true"
        )
        assert generated.status_code == 201, generated.text
        assert generated.json()["version_number"] == 1
        with connect() as db:
            audit = db.execute(
                """SELECT details_json FROM audit_events
                   WHERE entity_type='contract_document' AND entity_id=?""",
                (generated.json()["id"],),
            ).fetchone()
        assert '"empty_placeholder_acknowledged":true' in audit["details_json"]
        assert '"empty_placeholder_count":4' in audit["details_json"]



@pytest.mark.parametrize("endpoint,extension", [
    ("generate-docx", ".docx"),
    ("generate-pdf", ".pdf"),
])
def test_docx_and_pdf_generation_require_server_side_acknowledgement_for_empty_placeholders(
    endpoint, extension, monkeypatch, tmp_path
):
    if endpoint == "generate-pdf":
        pytest.importorskip("arabic_reshaper", reason="Persian PDF integration requires arabic-reshaper.")
        pytest.importorskip("bidi", reason="Persian PDF integration requires python-bidi.")
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(
            client, "طرف قرارداد: {{counterparty_name}}"
        )
        created = client.post(
            f"/api/templates/{template_id}/contracts",
            json={
                "company_id": COMPANY,
                "contract_number": "ACK-EMPTY-001",
                "title": "قرارداد با مقدار خالی",
                "counterparty_name": "",
                "created_by": "acknowledgement-test",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        preflight = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert preflight.status_code == 200, preflight.text
        assert preflight.json()["acknowledgement_required"] is True
        assert preflight.json()["empty_fields"] == ["counterparty_name"]

        without_acknowledgement = client.post(
            f"/api/contracts/{contract_id}/documents/{endpoint}?company_id={COMPANY}&expected_current_version=1"
        )
        assert without_acknowledgement.status_code == 409
        assert "counterparty_name" in without_acknowledgement.json()["detail"]
        assert client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        ).json() == []

        acknowledged = client.post(
            f"/api/contracts/{contract_id}/documents/{endpoint}?company_id={COMPANY}&expected_current_version=1&acknowledge_empty_fields=true"
        )
        assert acknowledged.status_code == 201, acknowledged.text
        metadata = acknowledged.json()
        assert metadata["media_type"] == MIME_BY_EXTENSION[extension][0]
        assert metadata["version_number"] == 1


@pytest.mark.parametrize("endpoint,extension", [
    ("generate-docx", ".docx"),
    ("generate-pdf", ".pdf"),
])
def test_document_generation_uses_immutable_version_metadata_snapshot_not_live_contract_row(
    endpoint, extension, monkeypatch, tmp_path
):
    if endpoint == "generate-pdf":
        pytest.importorskip("arabic_reshaper", reason="Persian PDF integration requires arabic-reshaper.")
        pytest.importorskip("bidi", reason="Persian PDF integration requires python-bidi.")
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    body = "Snapshot: {{counterparty_name}}"
    pinned_value = "SNAPSHOT-PINNED-001"
    with TestClient(app) as client:
        template_id = create_published_template(client, body)
        created = client.post(
            f"/api/templates/{template_id}/contracts",
            json={
                "company_id": COMPANY,
                "contract_number": "SNAPSHOT-001",
                "title": "Version-pinned metadata",
                "contract_type": "service",
                "counterparty_name": pinned_value,
                "counterparty_registration_no": "REG-SNAPSHOT-001",
                "responsible_person": "Snapshot owner",
                "amount_minor": 15000000,
                "currency": "IRR",
                "start_date": "2026-12-01",
                "end_date": "2027-11-30",
                "notes": "Snapshot test",
                "created_by": "snapshot-test",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        # Simulate divergence in the mutable convenience/master row. The immutable
        # version snapshot still contains the validated registration value.
        with connect() as db:
            db.execute(
                "UPDATE contracts SET counterparty_name=? WHERE id=? AND company_id=?",
                ("", contract_id, COMPANY),
            )

        preflight = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert preflight.status_code == 200, preflight.text
        assert preflight.json()["status"] == "ready"
        assert preflight.json()["empty_fields"] == []

        generated = client.post(
            f"/api/contracts/{contract_id}/documents/{endpoint}?company_id={COMPANY}&expected_current_version=1"
        )
        assert generated.status_code == 201, generated.text
        metadata = generated.json()
        downloaded = client.get(
            f"/api/contracts/{contract_id}/documents/{metadata['id']}/download?company_id={COMPANY}"
        )
        assert downloaded.status_code == 200, downloaded.text

        if extension == ".docx":
            document_text = "\n".join(
                paragraph.text for paragraph in Document(io.BytesIO(downloaded.content)).paragraphs
            )
        else:
            from pypdf import PdfReader
            document_text = "\n".join(
                page.extract_text() or "" for page in PdfReader(io.BytesIO(downloaded.content)).pages
            )
        assert pinned_value in document_text
        assert metadata["media_type"] == MIME_BY_EXTENSION[extension][0]


def test_document_preflight_and_generation_block_legacy_versions_without_metadata_snapshot(
    monkeypatch, tmp_path
):
    from app.workflow import initialize_workflow

    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(
            client, "طرف قرارداد: {{counterparty_name}}"
        )
        contract = create_contract_from_template(client, template_id)
        contract_id = contract["id"]

        # Simulate a database created before migration 040. Startup adds the
        # default '{}' but must not guess historical values.
        with connect() as db:
            db.execute("ALTER TABLE contract_versions DROP COLUMN metadata_snapshot_json")
        initialize_workflow()

        preflight = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert preflight.status_code == 409
        assert "نسخه جدید" in preflight.json()["detail"]

        for endpoint in ("generate-docx", "generate-pdf"):
            result = client.post(
                f"/api/contracts/{contract_id}/documents/{endpoint}?company_id={COMPANY}&expected_current_version=1"
            )
            assert result.status_code == 409
            assert "نسخه جدید" in result.json()["detail"]

        assert client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        ).json() == []


def test_template_preflight_blocks_unsupported_or_malformed_placeholders(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        unsupported_template = create_published_template(
            client, "شماره {{contract_number}} و {{unapproved_expression}}"
        )
        unsupported_contract = create_contract_from_template(client, unsupported_template)
        unsupported = client.get(
            f"/api/contracts/{unsupported_contract['id']}/documents/template-preflight?company_id={COMPANY}"
        )
        assert unsupported.status_code == 200, unsupported.text
        assert unsupported.json()["can_generate"] is False
        assert unsupported.json()["status"] == "blocked"
        assert unsupported.json()["unknown_fields"] == ["unapproved_expression"]

        malformed_created = client.post("/api/templates", json={
            "company_id": COMPANY,
            "code": "DOCX-MALFORMED-02",
            "name": "الگوی آزمایش جای‌نگهدار ناقص",
            "category": "خدمات",
            "body": "شماره {{contract_number و تاریخ قرارداد",
        })
        assert malformed_created.status_code == 201, malformed_created.text
        malformed_template = malformed_created.json()["id"]
        for action in ("submit", "approve", "publish"):
            transition = client.post(
                f"/api/templates/{malformed_template}/{action}?company_id={COMPANY}"
            )
            assert transition.status_code == 200, transition.text
        malformed_contract = client.post(
            f"/api/templates/{malformed_template}/contracts",
            json={
                "company_id": COMPANY,
                "contract_number": "PREFLIGHT-MALFORMED-001",
                "title": "قرارداد با جای‌نگهدار ناقص",
                "created_by": "preflight-test",
            },
        )
        assert malformed_contract.status_code == 201, malformed_contract.text
        malformed = client.get(
            f"/api/contracts/{malformed_contract.json()['id']}/documents/template-preflight?company_id={COMPANY}"
        )
        assert malformed.status_code == 200, malformed.text
        assert malformed.json()["can_generate"] is False
        assert malformed.json()["malformed_placeholders"] is True

        blocked_generation = client.post(
            f"/api/contracts/{unsupported_contract['id']}/documents/generate-docx?company_id={COMPANY}"
        )
        assert blocked_generation.status_code == 422
        assert "unapproved_expression" in blocked_generation.json()["detail"]


def test_template_preflight_requires_the_same_specialist_role_as_document_generation(monkeypatch):
    from app.auth import create_user_membership

    with TestClient(app) as client:
        template_id = create_published_template(client, "شماره {{contract_number}}")
        contract = create_contract_from_template(client, template_id)
        create_user_membership(
            "preflight-reader@example.com",
            "Preflight Reader",
            "Preflight-Reader-Password-2026",
            COMPANY,
            "user",
        )
        monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
        login = client.post(
            "/api/auth/login",
            json={
                "email": "preflight-reader@example.com",
                "password": "Preflight-Reader-Password-2026",
            },
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        result = client.get(
            f"/api/contracts/{contract['id']}/documents/template-preflight?company_id={COMPANY}",
            headers=headers,
        )
        assert result.status_code == 403

def test_document_generation_rejects_a_stale_template_preflight_version(monkeypatch, tmp_path):
    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    with TestClient(app) as client:
        template_id = create_published_template(
            client,
            "شماره {{contract_number}} / مسئول {{responsible_person}}",
        )
        contract = create_contract_from_template(client, template_id)
        contract_id = contract["id"]
        preflight = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert preflight.status_code == 200, preflight.text
        stale_version = preflight.json()["contract_version"]
        assert stale_version == 1

        updated = client.patch(
            f"/api/contracts/{contract_id}/metadata",
            json={
                "company_id": COMPANY,
                "contract_number": contract["contract_number"],
                "title": "عنوان جدید پس از پیش‌بررسی",
                "expected_current_version": stale_version,
                "contract_type": contract["contract_type"],
                "counterparty_name": contract["counterparty_name"],
                "counterparty_registration_no": contract["counterparty_registration_no"],
                "responsible_person": "مسئول جدید",
                "amount_minor": contract["amount_minor"],
                "currency": contract["currency"],
                "start_date": contract["start_date"],
                "end_date": contract["end_date"],
                "notes": contract["notes"],
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["current_version"] == 2

        stale_docx = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}&expected_current_version={stale_version}"
        )
        assert stale_docx.status_code == 409, stale_docx.text
        assert "پس از پیش‌بررسی تغییر کرده است" in stale_docx.json()["detail"]

        stale_pdf = client.post(
            f"/api/contracts/{contract_id}/documents/generate-pdf?company_id={COMPANY}&expected_current_version={stale_version}"
        )
        assert stale_pdf.status_code == 409, stale_pdf.text

        assert client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        ).json() == []

        fresh = client.get(
            f"/api/contracts/{contract_id}/documents/template-preflight?company_id={COMPANY}"
        )
        assert fresh.status_code == 200, fresh.text
        assert fresh.json()["contract_version"] == 2
        generated = client.post(
            f"/api/contracts/{contract_id}/documents/generate-docx?company_id={COMPANY}&expected_current_version=2"
        )
        assert generated.status_code == 201, generated.text


@pytest.mark.parametrize("missing_dependency", ["arabic_reshaper", "bidi"])
def test_pdf_generation_fails_closed_for_each_missing_rtl_dependency_without_side_effects(
    missing_dependency, monkeypatch, tmp_path
):
    """Each missing shaping dependency must return 503 before any durable write."""
    from types import SimpleNamespace
    from app import pdf_generation

    configure_document_store(monkeypatch, tmp_path / "encrypted-documents")
    real_import_module = pdf_generation._import_module

    with TestClient(app) as client:
        template_id = create_published_template(
            client, "طرف قرارداد: {{counterparty_name}}"
        )
        created = create_contract_from_template(client, template_id)
        contract_id = created["id"]

        def import_with_one_missing_rtl_dependency(name):
            if missing_dependency == "arabic_reshaper" and name == "arabic_reshaper":
                raise ImportError("simulated missing arabic-reshaper")
            if missing_dependency == "bidi":
                if name == "arabic_reshaper":
                    # Simulate the first dependency being installed so the import
                    # reaches the separately missing python-bidi dependency.
                    return SimpleNamespace(reshape=lambda value: value)
                if name == "bidi.algorithm":
                    raise ImportError("simulated missing python-bidi")
            return real_import_module(name)

        with connect() as db:
            intent_count_before = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents WHERE company_id=? AND contract_id=?",
                (COMPANY, contract_id),
            ).fetchone()["total"]
            audit_count_before = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='contract.document_generated'",
                (COMPANY,),
            ).fetchone()["total"]

        monkeypatch.setattr(pdf_generation, "_import_module", import_with_one_missing_rtl_dependency)
        response = client.post(
            f"/api/contracts/{contract_id}/documents/generate-pdf?company_id={COMPANY}&expected_current_version=1"
        )

        assert response.status_code == 503, response.text
        assert missing_dependency.replace("_", "-") in response.json()["detail"]
        assert "arabic-reshaper" in response.json()["detail"]
        assert "python-bidi" in response.json()["detail"]
        assert client.get(
            f"/api/contracts/{contract_id}/documents?company_id={COMPANY}"
        ).json() == []
        assert "X-Document-Write-Intent" not in response.headers

        with connect() as db:
            intent_count_after = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents WHERE company_id=? AND contract_id=?",
                (COMPANY, contract_id),
            ).fetchone()["total"]
            audit_count_after = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? AND action='contract.document_generated'",
                (COMPANY,),
            ).fetchone()["total"]
        assert intent_count_after == intent_count_before
        assert audit_count_after == audit_count_before
