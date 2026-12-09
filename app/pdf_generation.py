"""Persian/Arabic PDF rendering for published-template contract drafts."""
from __future__ import annotations

import io
import lzma
import unicodedata
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .document_generation import TemplateRenderError, render_template_text, template_context

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = 52
RIGHT_MARGIN = 52
TOP_MARGIN = 58
BOTTOM_MARGIN = 56
BODY_FONT = "HoldingSmartNotoArabic"
BODY_SIZE = 11
BODY_LEADING = 18


def _register_font() -> None:
    if BODY_FONT in pdfmetrics.getRegisteredFontNames():
        return
    packaged_font = (
        Path(__file__).resolve().parent
        / "assets"
        / "fonts"
        / "NotoKufiArabic-Regular.ttf.lzma"
    )
    if not packaged_font.is_file():
        raise RuntimeError("فونت تعبیه‌شده فارسی در بسته نصب موجود نیست")
    try:
        font_data = lzma.decompress(packaged_font.read_bytes())
    except (OSError, lzma.LZMAError) as exc:
        raise RuntimeError("فایل فونت فارسی بسته نصب معتبر نیست") from exc
    pdfmetrics.registerFont(TTFont(BODY_FONT, io.BytesIO(font_data), subfontIndex=0))


def _has_rtl(text: str) -> bool:
    return any(unicodedata.bidirectional(char) in {"R", "AL", "AN"} for char in text)


def _visual_text(text: str) -> str:
    """Shape Arabic/Persian and apply the Unicode bidirectional algorithm."""
    if not _has_rtl(text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError as exc:
        raise RuntimeError("وابستگی‌های شکل‌دهی و راست‌به‌چپ PDF نصب نشده‌اند") from exc
    return get_display(arabic_reshaper.reshape(text), base_dir="R")


def _measure(text: str, size: float = BODY_SIZE) -> float:
    return pdfmetrics.stringWidth(_visual_text(text), BODY_FONT, size)


def _split_long_token(token: str, max_width: float, size: float) -> list[str]:
    pieces: list[str] = []
    current = ""
    for char in token:
        candidate = current + char
        if current and _measure(candidate, size) > max_width:
            pieces.append(current)
            current = char
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces or [""]


def _wrap_logical_line(text: str, max_width: float, size: float = BODY_SIZE) -> list[str]:
    """Wrap logical text before shaping, never split already-reordered glyphs."""
    if not text:
        return [""]
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        if _measure(word, size) > max_width:
            if current:
                lines.append(current)
                current = ""
            chunks = _split_long_token(word, max_width, size)
            lines.extend(chunks[:-1])
            current = chunks[-1]
            continue
        candidate = f"{current} {word}" if current else word
        if current and _measure(candidate, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def render_contract_pdf(
    *,
    contract: dict[str, Any],
    template: dict[str, Any],
    body_snapshot: str,
    generated_at: str | None = None,
) -> bytes:
    """Render a searchable A4 PDF with embedded Persian/Arabic font."""
    _register_font()
    context = template_context(contract, template, generated_at=generated_at)
    rendered = render_template_text(body_snapshot, context)

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=1, invariant=1)
    pdf.setTitle(context["title"] or "قرارداد")
    pdf.setAuthor("Holding Smart")
    pdf.setSubject(
        f"Contract {context['contract_number']} from template "
        f"{context['template_code']} v{context['template_version']}"
    )
    pdf.setKeywords("contract,draft,holding-smart")

    content_width = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN
    y = PAGE_HEIGHT - TOP_MARGIN
    page_number = 1

    def draw_page_chrome() -> None:
        pdf.saveState()
        pdf.setStrokeColor(colors.HexColor("#C8CDD3"))
        pdf.setLineWidth(0.5)
        pdf.line(LEFT_MARGIN, PAGE_HEIGHT - 40, PAGE_WIDTH - RIGHT_MARGIN, PAGE_HEIGHT - 40)
        pdf.setFont(BODY_FONT, 8)
        pdf.setFillColor(colors.HexColor("#58616B"))
        header = f"{context['template_name']} · نسخه الگو {context['template_version']}"
        pdf.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, PAGE_HEIGHT - 31, _visual_text(header))
        pdf.line(LEFT_MARGIN, 38, PAGE_WIDTH - RIGHT_MARGIN, 38)
        footer = "پیش‌نویس تولیدشده در سامانه Holding Smart — نیازمند بررسی و تأیید"
        pdf.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, 24, _visual_text(footer))
        pdf.setFont("Helvetica", 8)
        pdf.drawString(LEFT_MARGIN, 24, str(page_number))
        pdf.restoreState()

    def new_page() -> None:
        nonlocal y, page_number
        pdf.showPage()
        page_number += 1
        y = PAGE_HEIGHT - TOP_MARGIN
        draw_page_chrome()

    draw_page_chrome()
    pdf.setFillColor(colors.HexColor("#17212B"))
    pdf.setFont(BODY_FONT, 16)
    pdf.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        y,
        _visual_text(context["title"] or "قرارداد"),
    )
    y -= 28

    pdf.setFont(BODY_FONT, 10)
    metadata = f"شماره قرارداد: {context['contract_number']}"
    pdf.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, y, _visual_text(metadata))
    y -= 22

    pdf.setStrokeColor(colors.HexColor("#D9DEE4"))
    pdf.line(LEFT_MARGIN, y + 10, PAGE_WIDTH - RIGHT_MARGIN, y + 10)
    y -= 6

    for logical_line in rendered.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        for visual_line in _wrap_logical_line(logical_line, content_width):
            if y < BOTTOM_MARGIN + BODY_LEADING:
                new_page()
            pdf.setFillColor(colors.HexColor("#202A34"))
            pdf.setFont(BODY_FONT, BODY_SIZE)
            pdf.drawRightString(
                PAGE_WIDTH - RIGHT_MARGIN,
                y,
                _visual_text(visual_line),
            )
            y -= BODY_LEADING
        if not logical_line:
            y -= 4

    pdf.save()
    result = buffer.getvalue()
    if not result.startswith(b"%PDF-") or not result.rstrip().endswith(b"%%EOF"):
        raise RuntimeError("ساختار PDF تولیدشده معتبر نیست")
    return result
