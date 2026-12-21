"""Deterministic DOCX rendering from immutable published contract templates."""
from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt


MAX_TEMPLATE_BODY_CHARS = 1_000_000
PLACEHOLDER_RE = re.compile(r"{{\s*([a-z][a-z0-9_]*)\s*}}")
KNOWN_FIELDS = frozenset(
    {
        "company_id",
        "contract_number",
        "title",
        "contract_type",
        "contract_type_label",
        "counterparty_name",
        "counterparty_registration_no",
        "responsible_person",
        "amount_minor",
        "currency",
        "start_date",
        "end_date",
        "notes",
        "template_code",
        "template_name",
        "template_category",
        "template_version",
        "created_at",
        "generated_at",
    }
)
CONTRACT_TYPE_LABELS = {
    "service": "خدمات",
    "goods_purchase": "خرید کالا و تجهیزات",
    "construction": "پیمانکاری / اجرایی",
    "nda": "محرمانگی",
    "amendment": "الحاقیه / اصلاحیه",
    "other": "سایر",
}


class TemplateRenderError(ValueError):
    """A template contains unsupported or malformed placeholders."""


def template_context(
    contract: dict[str, Any], template: dict[str, Any], *, generated_at: str | None = None
) -> dict[str, str]:
    """Build a finite, explicit text context. No attribute access or expressions."""
    contract_type = str(contract.get("contract_type") or "other")
    amount = contract.get("amount_minor")
    fields: dict[str, Any] = {
        "company_id": contract.get("company_id"),
        "contract_number": contract.get("contract_number"),
        "title": contract.get("title"),
        "contract_type": contract_type,
        "contract_type_label": CONTRACT_TYPE_LABELS.get(contract_type, "سایر"),
        "counterparty_name": contract.get("counterparty_name"),
        "counterparty_registration_no": contract.get("counterparty_registration_no"),
        "responsible_person": contract.get("responsible_person"),
        "amount_minor": amount,
        "currency": contract.get("currency"),
        "start_date": contract.get("start_date"),
        "end_date": contract.get("end_date"),
        "notes": contract.get("notes"),
        "template_code": template.get("code"),
        "template_name": template.get("name_snapshot"),
        "template_category": template.get("category_snapshot"),
        "template_version": template.get("version_number"),
        "created_at": contract.get("created_at"),
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return {key: "" if value is None else str(value) for key, value in fields.items()}


def inspect_template_placeholders(body: str, context: dict[str, str]) -> dict[str, Any]:
    """Inspect placeholder substitution without deciding contractual requiredness.

    The result contains field identifiers only; it never returns contract values or
    template body text. Empty known values remain renderable for backwards
    compatibility, but are surfaced to the caller as a warning.
    """
    if len(body) > MAX_TEMPLATE_BODY_CHARS:
        return {
            "can_generate": False,
            "referenced_fields": [],
            "empty_fields": [],
            "unknown_fields": [],
            "malformed_placeholders": False,
            "error": "متن الگو از سقف مجاز تولید سند بیشتر است",
        }

    referenced = {match.group(1) for match in PLACEHOLDER_RE.finditer(body)}
    unknown = sorted(referenced - KNOWN_FIELDS)
    empty = sorted(
        field
        for field in (referenced & KNOWN_FIELDS)
        if not str(context.get(field, "") or "").strip()
    )
    # Remove all syntactically complete placeholders before checking for stray
    # braces; unknown names are reported separately from malformed syntax.
    residual = PLACEHOLDER_RE.sub("", body)
    malformed = "{{" in residual or "}}" in residual

    return {
        "can_generate": not unknown and not malformed,
        "referenced_fields": sorted(referenced),
        "empty_fields": empty,
        "unknown_fields": unknown,
        "malformed_placeholders": malformed,
        "error": None,
    }


def render_template_text(body: str, context: dict[str, str]) -> str:
    inspection = inspect_template_placeholders(body, context)
    if inspection["error"]:
        raise TemplateRenderError(inspection["error"])

    unknown = inspection["unknown_fields"]
    if unknown:
        raise TemplateRenderError(
            "فیلدهای جایگزین پشتیبانی‌نشده در الگو وجود دارد: " + ", ".join(unknown)
        )

    if inspection["malformed_placeholders"]:
        raise TemplateRenderError("ساختار یکی از نشانگرهای جایگزینی الگو ناقص است")

    # Empty known fields intentionally render as blank until an approved,
    # versioned required/optional policy exists for this exact template family.
    return PLACEHOLDER_RE.sub(lambda match: context.get(match.group(1), ""), body)


def _set_run_rtl(run, *, size_pt: int = 11, bold: bool | None = None) -> None:
    run.font.name = "Arial"
    run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attribute in ("ascii", "hAnsi", "eastAsia", "cs"):
        r_fonts.set(qn(f"w:{attribute}"), "Arial")
    rtl = r_pr.find(qn("w:rtl"))
    if rtl is None:
        rtl = OxmlElement("w:rtl")
        r_pr.append(rtl)
    rtl.set(qn("w:val"), "1")
    language = r_pr.find(qn("w:lang"))
    if language is None:
        language = OxmlElement("w:lang")
        r_pr.append(language)
    language.set(qn("w:val"), "fa-IR")
    language.set(qn("w:bidi"), "fa-IR")


def _set_paragraph_rtl(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = p_pr.find(qn("w:bidi"))
    if bidi is None:
        bidi = OxmlElement("w:bidi")
        p_pr.append(bidi)
    bidi.set(qn("w:val"), "1")


def render_contract_docx(
    *,
    contract: dict[str, Any],
    template: dict[str, Any],
    body_snapshot: str,
    generated_at: str | None = None,
) -> bytes:
    """Render a right-to-left Word draft without modifying source records."""
    context = template_context(contract, template, generated_at=generated_at)
    rendered = render_template_text(body_snapshot, context)

    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.85)
    section.right_margin = Inches(0.85)

    normal_style = document.styles["Normal"]
    normal_style.font.name = "Arial"
    normal_style.font.size = Pt(11)
    normal_r_pr = normal_style.element.get_or_add_rPr()
    normal_fonts = normal_r_pr.rFonts
    if normal_fonts is None:
        normal_fonts = OxmlElement("w:rFonts")
        normal_r_pr.insert(0, normal_fonts)
    for attribute in ("ascii", "hAnsi", "eastAsia", "cs"):
        normal_fonts.set(qn(f"w:{attribute}"), "Arial")

    title = document.add_paragraph()
    title.style = document.styles["Title"]
    _set_paragraph_rtl(title)
    title_run = title.add_run(context["title"])
    _set_run_rtl(title_run, size_pt=16, bold=True)

    metadata = document.add_paragraph()
    _set_paragraph_rtl(metadata)
    meta_run = metadata.add_run(f"شماره قرارداد: {context['contract_number']}")
    _set_run_rtl(meta_run, size_pt=10, bold=True)

    # One template line becomes one Word paragraph. Empty lines remain empty
    # paragraphs, preserving the user's deliberate section spacing.
    normalized = rendered.replace("\r\n", "\n").replace("\r", "\n")
    for line in normalized.split("\n"):
        paragraph = document.add_paragraph()
        _set_paragraph_rtl(paragraph)
        paragraph.paragraph_format.space_after = Pt(6)
        run = paragraph.add_run(line)
        _set_run_rtl(run)

    header = section.header.paragraphs[0]
    _set_paragraph_rtl(header)
    header_run = header.add_run(
        f"{context['template_name']} · نسخه الگو {context['template_version']}"
    )
    _set_run_rtl(header_run, size_pt=8)

    footer = section.footer.paragraphs[0]
    _set_paragraph_rtl(footer)
    footer_run = footer.add_run(
        "پیش‌نویس تولیدشده در سامانه Holding Smart — نیازمند طی مراحل بررسی و تأیید"
    )
    _set_run_rtl(footer_run, size_pt=8)

    properties = document.core_properties
    properties.title = context["title"]
    properties.subject = (
        f"Contract {context['contract_number']} from template "
        f"{context['template_code']} v{context['template_version']}"
    )
    properties.author = "Holding Smart"
    properties.keywords = "contract,draft,holding-smart"

    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
