from __future__ import annotations

import base64
import io
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.database import DB_PATH
from app.document_ocr_worker import run_one_document_extraction_job
from app.main import app


pytestmark = pytest.mark.skipif(
    not all(shutil.which(name) for name in ("tesseract", "pdfinfo", "pdftoppm")),
    reason="Live OCR smoke requires Tesseract and Poppler (pdfinfo/pdftoppm).",
)


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _configure_store(monkeypatch, root: Path):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(root))


def _font(size: int):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _mixed_language_png() -> bytes:
    import arabic_reshaper
    from bidi.algorithm import get_display

    image = Image.new("RGB", (1800, 520), "white")
    draw = ImageDraw.Draw(image)
    font = _font(76)
    draw.text((70, 70), "CONTRACT NUMBER 742815", fill="black", font=font)
    persian = get_display(arabic_reshaper.reshape("قرارداد شماره ۱۲۳۴۵"))
    draw.text((70, 260), persian, fill="black", font=font)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _two_page_pdf() -> bytes:
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4)
    page.setFont("Helvetica", 48)
    page.drawString(60, 450, "CONTRACT PAGE ONE 12345")
    page.showPage()
    page.drawString(60, 450, "CONTRACT PAGE TWO 67890")
    page.save()
    return output.getvalue()


def _create_document(client, company: str, *, filename: str, source: bytes, media_type: str):
    created = client.post(
        "/api/contracts",
        json={
            "company_id": company,
            "contract_number": "OCR-LIVE-001",
            "title": "Live OCR worker integration",
        },
    )
    assert created.status_code == 201, created.text
    contract = created.json()
    uploaded = client.post(
        f"/api/contracts/{contract['id']}/documents?company_id={company}",
        files={"file": (filename, source, media_type)},
    )
    assert uploaded.status_code == 201, uploaded.text
    return contract, uploaded.json()


def _enqueue(client, contract, document, company: str, key: str, languages: str):
    queued = client.post(
        f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs?company_id={company}",
        headers={"Idempotency-Key": key},
        json={"languages": languages},
    )
    assert queued.status_code == 202, queued.text
    return queued.json()


def _detail(client, contract, document, company, job_id):
    return client.get(
        f"/api/contracts/{contract['id']}/documents/{document['id']}/extraction-jobs/{job_id}?company_id={company}"
    )


def test_live_tesseract_image_pipeline_with_farsi_and_english(monkeypatch, tmp_path):
    langs = __import__("subprocess").run(
        ["tesseract", "--list-langs"],
        capture_output=True, text=True, check=True, timeout=10,
    ).stdout.splitlines()
    installed = {line.strip() for line in langs if line.strip().isalpha()}
    if not {"eng", "fas"}.issubset(installed):
        pytest.skip("Tesseract eng/fas traineddata is not installed.")
    pytest.importorskip("arabic_reshaper", reason="Persian OCR fixture generation requires arabic-reshaper.")
    pytest.importorskip("bidi", reason="Persian OCR fixture generation requires python-bidi.")

    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-live-image-company"
    source = _mixed_language_png()
    with TestClient(app) as client:
        contract, document = _create_document(
            client, company, filename="mixed-language.png", source=source, media_type="image/png"
        )
        queued = _enqueue(
            client, contract, document, company,
            "candidate145-live-image-idempotency", "fas+eng",
        )
        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="candidate145-live-image-live",
        )
        assert result["status"] == "completed", result
        detail = _detail(client, contract, document, company, queued["id"])
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["state"] == "REVIEW_REQUIRED"
        assert body["engine_version"]
        assert body["pages_processed"] == 1
        assert body["extracted_text"].strip()
        assert "CONTRACT" in body["extracted_text"].upper()
        assert body["average_confidence"] is None or 0 <= body["average_confidence"] <= 100


def test_live_poppler_pdf_render_and_tesseract_multi_page_pipeline(monkeypatch, tmp_path):
    _configure_store(monkeypatch, tmp_path / "encrypted-store")
    company = "ocr-live-pdf-company"
    source = _two_page_pdf()
    with TestClient(app) as client:
        contract, document = _create_document(
            client, company, filename="two-page.pdf", source=source, media_type="application/pdf"
        )
        queued = _enqueue(
            client, contract, document, company,
            "candidate145-live-pdf-idempotency", "eng",
        )
        result = run_one_document_extraction_job(
            company_id=company,
            worker_id="candidate145-live-pdf-live",
        )
        assert result["status"] == "completed", result
        assert result["pages_processed"] == 2
        detail = _detail(client, contract, document, company, queued["id"])
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["state"] == "REVIEW_REQUIRED"
        assert body["pages_processed"] == 2
        assert "PAGE ONE" in body["extracted_text"].upper()
        assert "PAGE TWO" in body["extracted_text"].upper()
