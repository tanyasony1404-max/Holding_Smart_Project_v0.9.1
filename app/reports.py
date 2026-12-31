"""Bounded, company-scoped CSV exports for core holding operations.

Exports intentionally contain register metadata only. Contract content, document
bytes, authentication secrets and audit-chain payloads are not part of these files.
"""
from __future__ import annotations

import csv
import unicodedata
from datetime import date
from io import StringIO
from typing import Any, Iterable, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from .auth import authorize_company, current_actor_optional
from .database import connect
from .contract_obligations import _decorate_obligation
from .audit import write_audit_fail_closed as write_audit

router = APIRouter(prefix="/api/reports", tags=["reports"])
MAX_EXPORT_ROWS = 20_000


def _csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formulas, including those hidden by Unicode prefixes."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)

    text = str(value)
    formula_prefixes = ("=", "+", "-", "@")

    # Excel may ignore leading Unicode separators and control/format characters
    # when deciding whether a cell begins with a formula. Walk those characters
    # explicitly instead of relying on str.lstrip's small ASCII character set.
    index = 0
    while index < len(text):
        char = text[index]
        category = unicodedata.category(char)
        if char.isspace() or category in {"Cc", "Cf", "Zs", "Zl", "Zp"}:
            index += 1
            continue
        break

    # Only add a text marker when a formula character follows the ignored
    # prefix. Preserve the legacy handling of fields beginning with tab/CR/LF.
    if text[index:index + 1] in formula_prefixes or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def _csv_response(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    filename: str,
) -> Response:
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([_csv_cell(value) for value in headers])
    for row in rows:
        writer.writerow([_csv_cell(value) for value in row])
    # UTF-8 BOM is deliberate: it makes Persian column labels readable in Excel.
    content = "\ufeff" + output.getvalue()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _enforce_export_size(count: int, limit: int) -> None:
    if count > limit:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "REPORT_ROW_LIMIT_EXCEEDED",
                "message": "تعداد ردیف‌ها از سقف خروجی بیشتر است؛ فیلترهای محدودتری انتخاب کنید.",
                "max_rows": limit,
            },
        )


@router.get("/contracts.csv", response_class=Response)
def export_contract_register(
    company_id: str = Query(min_length=1, max_length=80),
    status: str | None = Query(default=None, pattern="^(draft|review|approved|archived)$"),
    archive_status: str | None = Query(default=None, pattern="^(active|archived)$"),
    contract_type: str | None = Query(
        default=None,
        pattern="^(service|goods_purchase|construction|nda|amendment|other)$",
    ),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=10_000, ge=1, le=MAX_EXPORT_ROWS),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["company_id=?"]
        parameters: list[Any] = [company_id]
        if status == "archived":
            filters.append("(archive_status='archived' OR status='archived')")
        elif status:
            filters.append("status=?")
            parameters.append(status)
        if archive_status:
            filters.append("archive_status=?")
            parameters.append(archive_status)
        if contract_type:
            filters.append("contract_type=?")
            parameters.append(contract_type)
        if q and q.strip():
            pattern = "%" + q.strip().lower() + "%"
            filters.append(
                "(LOWER(contract_number) LIKE ? OR LOWER(title) LIKE ? "
                "OR LOWER(counterparty_name) LIKE ? OR LOWER(counterparty_registration_no) LIKE ?)"
            )
            parameters.extend([pattern] * 4)
        parameters.append(limit + 1)
        records = db.execute(
            """SELECT id,contract_number,title,contract_type,counterparty_name,
                      counterparty_registration_no,responsible_person,amount_minor,currency,
                      start_date,end_date,status,current_version,approved_version,
                      archive_status,created_at,archived_at,archived_by
               FROM contracts WHERE """ + " AND ".join(filters) +
            " ORDER BY id DESC LIMIT ?",
            parameters,
        ).fetchall()
        _enforce_export_size(len(records), limit)
        headers = (
            "شناسه", "شماره قرارداد", "عنوان", "نوع", "طرف قرارداد", "شناسه طرف قرارداد",
            "مسئول پیگیری", "مبلغ به واحد خرد", "واحد پول", "تاریخ شروع", "تاریخ پایان",
            "وضعیت گردش کار", "نسخه جاری", "نسخه تأییدشده", "وضعیت بایگانی", "زمان ثبت",
            "زمان بایگانی", "بایگانی‌کننده",
        )
        response = _csv_response(headers, (tuple(row) for row in records), "contracts.csv")
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="report",
            entity_id="contracts", action="report.exported",
            details={
                "row_count": len(records), "limit": limit, "status": status,
                "archive_status": archive_status, "contract_type": contract_type,
                "search_used": bool(q and q.strip()),
            },
        )
    return response


@router.get("/purchase-orders.csv", response_class=Response)
def export_purchase_order_register(
    company_id: str = Query(min_length=1, max_length=80),
    status: str | None = Query(default=None, pattern="^(draft|issued|received|cancelled)$"),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=10_000, ge=1, le=MAX_EXPORT_ROWS),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["p.company_id=?"]
        parameters: list[Any] = [company_id]
        if status:
            filters.append("p.status=?")
            parameters.append(status)
        if q and q.strip():
            pattern = "%" + q.strip().lower() + "%"
            filters.append("(LOWER(p.po_number) LIKE ? OR LOWER(s.name) LIKE ?)")
            parameters.extend([pattern, pattern])
        parameters.append(limit + 1)
        records = db.execute(
            """SELECT p.po_number,s.supplier_code,s.name AS supplier_name,
                      p.status,p.amount_minor,p.currency,
                      COALESCE((SELECT SUM(r.amount_minor) FROM purchase_order_receipts r
                                WHERE r.order_id=p.id),0) AS received_amount_minor,
                      COALESCE((SELECT SUM(x.amount_minor)
                                FROM purchase_order_returns x
                                JOIN purchase_order_receipts r ON r.id=x.receipt_id
                                WHERE r.order_id=p.id),0) AS returned_amount_minor,
                      p.created_at
               FROM purchase_orders p
               JOIN suppliers s ON s.id=p.supplier_id AND s.company_id=p.company_id
               WHERE """ + " AND ".join(filters) +
            " ORDER BY p.id DESC LIMIT ?",
            parameters,
        ).fetchall()
        _enforce_export_size(len(records), limit)
        headers = (
            "شماره سفارش", "کد تأمین‌کننده", "تأمین‌کننده", "وضعیت", "مبلغ سفارش به واحد خرد",
            "واحد پول", "مبلغ رسیدشده به واحد خرد", "مبلغ مرجوعی به واحد خرد", "زمان ثبت",
        )
        response = _csv_response(headers, (tuple(row) for row in records), "purchase-orders.csv")
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="report",
            entity_id="purchase-orders", action="report.exported",
            details={"row_count": len(records), "limit": limit, "status": status,
                     "search_used": bool(q and q.strip())},
        )
    return response


@router.get("/contract-obligations.csv", response_class=Response)
def export_contract_obligation_register(
    company_id: str = Query(min_length=1, max_length=80),
    status: str | None = Query(default=None, pattern="^(open|in_progress|completed|waived)$"),
    due_from: date | None = None,
    due_to: date | None = None,
    overdue_only: bool = False,
    reminder_due_only: bool = False,
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=10_000, ge=1, le=MAX_EXPORT_ROWS),
    actor: dict | None = Depends(current_actor_optional),
):
    if due_from and due_to and due_from > due_to:
        raise HTTPException(status_code=422, detail="بازه سررسید نامعتبر است")
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["o.company_id=?"]
        parameters: list[Any] = [company_id]
        if status:
            filters.append("o.status=?")
            parameters.append(status)
        if due_from:
            filters.append("o.due_date>=?")
            parameters.append(due_from.isoformat())
        if due_to:
            filters.append("o.due_date<=?")
            parameters.append(due_to.isoformat())
        if overdue_only:
            filters.append("o.due_date<?")
            parameters.append(date.today().isoformat())
            filters.append("o.status IN ('open','in_progress')")
        if reminder_due_only:
            today = date.today().isoformat()
            filters.append("o.status IN ('open','in_progress')")
            filters.append("o.reminder_date IS NOT NULL")
            filters.append("o.reminder_date<=?")
            parameters.append(today)
            filters.append("o.due_date>?")
            parameters.append(today)
        if q and q.strip():
            pattern = "%" + q.strip().lower() + "%"
            filters.append(
                "(LOWER(o.title) LIKE ? OR LOWER(o.responsible_person) LIKE ? "
                "OR LOWER(c.contract_number) LIKE ? OR LOWER(c.title) LIKE ?)"
            )
            parameters.extend([pattern] * 4)
        parameters.append(limit + 1)
        records = db.execute(
            """SELECT o.*,c.contract_number,c.title AS contract_title
               FROM contract_obligations o
               JOIN contracts c ON c.id=o.contract_id AND c.company_id=o.company_id
               WHERE """ + " AND ".join(filters) +
            " ORDER BY o.due_date ASC,o.id ASC LIMIT ?",
            parameters,
        ).fetchall()
        _enforce_export_size(len(records), limit)
        decorated = [_decorate_obligation(row) for row in records]
        headers = (
            "شناسه", "شماره قرارداد", "عنوان قرارداد", "عنوان تعهد", "نوع تعهد", "شرح",
            "مسئول", "سررسید", "تاریخ یادآوری", "وضعیت اجرا", "وضعیت زمانی", "روز تا سررسید",
            "یادداشت نتیجه", "زمان ثبت", "زمان بروزرسانی",
        )
        keys = (
            "id", "contract_number", "contract_title", "title", "obligation_type", "description",
            "responsible_person", "due_date", "reminder_date", "status", "due_state",
            "days_to_due", "resolution_note", "created_at", "updated_at",
        )
        response = _csv_response(
            headers, ([row.get(key) for key in keys] for row in decorated),
            "contract-obligations.csv",
        )
        write_audit(
            db, company_id=company_id, actor=actor, entity_type="report",
            entity_id="contract-obligations", action="report.exported",
            details={"row_count": len(records), "limit": limit, "status": status,
                     "overdue_only": overdue_only, "reminder_due_only": reminder_due_only,
                     "search_used": bool(q and q.strip()),
                     "due_from": due_from.isoformat() if due_from else None,
                     "due_to": due_to.isoformat() if due_to else None},
        )
    return response
