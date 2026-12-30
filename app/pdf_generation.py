"""Persian/Arabic PDF rendering for published-template contract drafts."""
from __future__ import annotations

import io
import lzma
import unicodedata
from pathlib import Path
from typing import Any
from importlib import import_module as _import_module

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


class PdfTextShapingDependencyError(RuntimeError):
    """Raised when a required Persian/Arabic PDF rendering distribution is absent."""

    def __init__(self, distribution: str):
        self.distribution = distribution
        super().__init__(f"Persian PDF rendering requires the {distribution} package")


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
        arabic_reshaper = _import_module("arabic_reshaper")
    except ImportError as exc:
        raise PdfTextShapingDependencyError("arabic-reshaper") from exc
    try:
        bidi_algorithm = _import_module("bidi.algorithm")
    except ImportError as exc:
        raise PdfTextShapingDependencyError("python-bidi") from exc
    return bidi_algorithm.get_display(arabic_reshaper.reshape(text), base_dir="R")


def _uses_arabic_font(char: str) -> bool:
    codepoint = ord(char)
    return (
        0x0600 <= codepoint <= 0x06FF
        or 0x0750 <= codepoint <= 0x077F
        or 0x08A0 <= codepoint <= 0x08FF
        or 0xFB50 <= codepoint <= 0xFEFF
        or codepoint in {0x061C, 0x200C, 0x200D, 0x200E, 0x200F}
    )


def _font_runs(visual_text: str) -> list[tuple[str, str]]:
    """Keep Latin identifiers in the standard PDF font; embed Arabic glyphs."""
    runs: list[tuple[str, str]] = []
    active_font = ""
    active_text = ""
    for char in visual_text:
        font = BODY_FONT if _uses_arabic_font(char) else "Helvetica"
        if font != active_font and active_text:
            runs.append((active_text, active_font))
            active_text = ""
        active_font = font
        active_text += char
    if active_text:
        runs.append((active_text, active_font))
    return runs


def _measure(text: str, size: float = BODY_SIZE) -> float:
    visual = _visual_text(text)
    return sum(
        pdfmetrics.stringWidth(segment, font, size)
        for segment, font in _font_runs(visual)
    )


def _draw_right(pdf_canvas, right_x: float, y: float, text: str, size: float) -> None:
    visual = _visual_text(text)
    runs = _font_runs(visual)
    total_width = sum(
        pdfmetrics.stringWidth(segment, font, size)
        for segment, font in runs
    )
    cursor_x = right_x - total_width
    for segment, font in runs:
        pdf_canvas.setFont(font, size)
        pdf_canvas.drawString(cursor_x, y, segment)
        cursor_x += pdfmetrics.stringWidth(segment, font, size)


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
        pdf.setFillColor(colors.HexColor("#58616B"))
        header = f"{context['template_name']} · نسخه الگو {context['template_version']}"
        _draw_right(pdf, PAGE_WIDTH - RIGHT_MARGIN, PAGE_HEIGHT - 31, header, 8)
        pdf.line(LEFT_MARGIN, 38, PAGE_WIDTH - RIGHT_MARGIN, 38)
        footer = "پیش‌نویس تولیدشده در سامانه Holding Smart — نیازمند بررسی و تأیید"
        _draw_right(pdf, PAGE_WIDTH - RIGHT_MARGIN, 24, footer, 8)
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
    _draw_right(pdf, PAGE_WIDTH - RIGHT_MARGIN, y, context["title"] or "قرارداد", 16)
    y -= 28

    metadata = f"شماره قرارداد: {context['contract_number']}"
    _draw_right(pdf, PAGE_WIDTH - RIGHT_MARGIN, y, metadata, 10)
    y -= 22

    pdf.setStrokeColor(colors.HexColor("#D9DEE4"))
    pdf.line(LEFT_MARGIN, y + 10, PAGE_WIDTH - RIGHT_MARGIN, y + 10)
    y -= 6

    for logical_line in rendered.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        for visual_line in _wrap_logical_line(logical_line, content_width):
            if y < BOTTOM_MARGIN + BODY_LEADING:
                new_page()
            pdf.setFillColor(colors.HexColor("#202A34"))
            _draw_right(pdf, PAGE_WIDTH - RIGHT_MARGIN, y, visual_line, BODY_SIZE)
            y -= BODY_LEADING
        if not logical_line:
            y -= 4

    pdf.save()
    result = buffer.getvalue()
    if not result.startswith(b"%PDF-") or not result.rstrip().endswith(b"%%EOF"):
        raise RuntimeError("ساختار PDF تولیدشده معتبر نیست")
    return result
