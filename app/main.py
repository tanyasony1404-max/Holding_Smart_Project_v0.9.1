from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel
from .schemas import ContractCreate, ContractMetadataUpdate, ContractResponse, serialize_contract_metadata
from .idempotency import _claim_idempotency, _complete_idempotency

from .database import (\n    connect, initialize, is_postgres, TransientTransactionError,\n    DatabasePoolTimeout, close_postgres_pool,\n)
from .domain import Contract, DomainError, transition, archive_contract
from .workflow import router as workflow_router, initialize_workflow
from .commercial import router as commercial_router, initialize_commercial
from .imports import router as imports_router, initialize_imports
from .auth import router as auth_router, initialize_auth, current_actor_optional, authorize_company, auth_required
from .audit import router as audit_router, initialize_audit
from .documents import router as documents_router, initialize_documents
from .document_extraction import (
    router as document_extraction_router,
    initialize_document_extraction,
)
from .document_retention import (
    router as document_retention_router,
    initialize_document_retention,
)
from .contract_requests import router as contract_requests_router, initialize_contract_requests
from .contract_obligations import router as contract_obligations_router, initialize_contract_obligations
from .contract_assignments import router as contract_assignments_router, initialize_contract_assignments
from .contract_amendments import router as contract_amendments_router, initialize_contract_amendments
from .reports import router as reports_router
from .contract_signatures import (
    router as contract_signatures_router,
    initialize_contract_signatures,
    require_contract_signature_approval,
    require_contract_approval_stages,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        initialize()
        initialize_workflow()
        initialize_commercial()
        initialize_auth()
        initialize_audit()
        initialize_imports()
        initialize_documents()
        initialize_document_extraction()
        initialize_document_retention()
        initialize_contract_requests()
        initialize_contract_obligations()
        initialize_contract_assignments()
        initialize_contract_signatures()
        initialize_contract_amendments()
        yield
    finally:
        close_postgres_pool()


app = FastAPI(
    title="Holding Smart — Contracts & Commercial Affairs",
    version="0.1.1",
    description="نسخه آغازین API سامانه یکپارچه قراردادها و امور بازرگانی هلدینگ",
    lifespan=lifespan,
    # Interactive API consoles are development aids, not production endpoints.
    docs_url=None if auth_required() else "/docs",
    redoc_url=None if auth_required() else "/redoc",
)


@app.exception_handler(DatabasePoolTimeout)
async def database_pool_timeout_handler(_request, _exc: DatabasePoolTimeout):
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "ظرفیت اتصال پایگاه داده موقتاً تکمیل است. "
                "بعداً دوباره تلاش کنید؛ برای عملیات ثبت، همان کلید Idempotency را نگه دارید."
            ),
            "code": "database_pool_exhausted",
            "transient": True,
            "automatic_retry": False,
        },
        headers={"Retry-After": "2"},
    )


@app.exception_handler(TransientTransactionError)
async def transient_transaction_error_handler(_request, _exc: TransientTransactionError):
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "به‌دلیل تداخل هم‌زمانی در پایگاه داده، تراکنش تکمیل نشد. "
                "وضعیت عملیات را بررسی کنید و پیش از تلاش مجدد از ثبت تکراری جلوگیری کنید."
            ),
            "code": "transient_transaction_conflict",
            "transient": True,
            "automatic_retry": False,
        },
        headers={"Retry-After": "1"},
    )


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)

    # Keep the application dashboard self-hosted: scripts may only execute
    # from this origin. Development-only FastAPI docs need their CDN bootstrap.
    is_development_docs = (
        not auth_required() and request.url.path in {"/docs", "/redoc"}
    )
    if is_development_docs:
        policy = (
            "default-src 'self'; base-uri 'self'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com; "
            "connect-src 'self'"
        )
    else:
        policy = (
            "default-src 'self'; base-uri 'self'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'; "
            "script-src 'self'; script-src-attr 'none'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; frame-src 'none'"
        )

    response.headers["Content-Security-Policy"] = policy
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    )
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"

    # HSTS is sent only when the ASGI request is already HTTPS. A reverse proxy
    # must be configured to trust only its known proxy hops for this to apply.
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"

    # Business and identity APIs return tenant-specific or confidential data.
    if request.url.path == "/api" or request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    return response


app.include_router(workflow_router)
app.include_router(commercial_router)
app.include_router(imports_router)
app.include_router(auth_router)
app.include_router(audit_router)
app.include_router(documents_router)
app.include_router(document_extraction_router)
app.include_router(document_retention_router)
app.include_router(contract_requests_router)
app.include_router(contract_obligations_router)
app.include_router(contract_assignments_router)
app.include_router(contract_signatures_router)
app.include_router(contract_amendments_router)
app.include_router(reports_router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def dashboard():
    dashboard_path = Path(__file__).parent / "static" / "index.html"
    # The static dashboard already declares supplier lifecycle assets. Do not
    # inject them again here; duplicate script execution registers duplicate handlers.
    return HTMLResponse(dashboard_path.read_text(encoding="utf-8"))


@app.get("/health")
def health():
    return {"status": "ok", "service": "holding-smart-api", "auth_required": auth_required()}


@app.post("/api/contracts", response_model=ContractResponse, status_code=201)
def create_contract(
    payload: ContractCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create one draft contract; an optional idempotency key makes retries safe."""
    try:
        with connect() as db:
            # Serialize SQLite writes. PostgreSQL's unique idempotency key reservation
            # serializes concurrent requests with the same key across workers.
            if not is_postgres():
                db.execute("BEGIN IMMEDIATE")
            authorize_company(db, actor, payload.company_id, "specialist")

            operation = "contracts.create"
            replay = _claim_idempotency(
                db,
                company_id=payload.company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                payload=payload,
            )
            if replay is not None:
                return JSONResponse(
                    status_code=replay.status_code,
                    content=replay.body,
                    headers={"Idempotency-Replayed": "true"},
                )

            cursor = db.execute(
                """INSERT INTO contracts(
                       company_id, contract_number, title, contract_type,
                       counterparty_name, counterparty_registration_no,
                       responsible_person, amount_minor, currency,
                       start_date, end_date, notes
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    payload.company_id, payload.contract_number, payload.title,
                    *payload.sql_values(),
                ),
            )
            db.execute(
                """INSERT INTO contract_versions(
                       contract_id,version_number,title_snapshot,body_snapshot,
                       metadata_snapshot_json,created_by
                   ) VALUES(?,?,?,?,?,?)""",
                (
                    cursor.lastrowid, 1, payload.title, "",
                    serialize_contract_metadata(payload),
                    actor["email"] if actor else "system-bootstrap",
                ),
            )
            row = db.execute(
                "SELECT * FROM contracts WHERE id=? AND company_id=?",
                (cursor.lastrowid, payload.company_id),
            ).fetchone()
            from .audit import write_audit_fail_closed as write_audit
            try:
                write_audit(
                    db, company_id=payload.company_id, actor=actor,
                    entity_type="contract", entity_id=cursor.lastrowid,
                    action="contract.created", version_number=1,
                    details={"contract_number": payload.contract_number, "status": row["status"]},
                )
            except Exception as exc:
                raise HTTPException(
                    503,
                    "ثبت رخداد ممیزی در دسترس نیست؛ تغییرات قرارداد ذخیره نشد و عملیات بازگردانی شد",
                ) from exc
            # Persist the exact response-model shape so a replay cannot expose
            # database-only columns or differ from the initial 201 response.
            result = ContractResponse.model_validate(dict(row)).model_dump(mode="json")
            _complete_idempotency(
                db,
                company_id=payload.company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                status_code=201,
                body=result,
            )
            return result
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc) or "duplicate key value" in str(exc):
            raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
        raise


@app.patch("/api/contracts/{contract_id}/metadata", response_model=ContractResponse)
def update_contract_metadata(
    contract_id: int,
    payload: ContractMetadataUpdate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Update metadata only on the current draft, preserving version history.

    The expected version is checked under the contract row lock. A successful
    update creates a new draft version carrying forward the existing body snapshot;
    the previous version remains immutable and auditable.
    """
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, payload.company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد در شرکت موردنظر یافت نشد")

        operation = f"contracts.metadata.update:{contract_id}"
        replay = _claim_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        current_version = int(row["current_version"])
        if payload.expected_current_version != current_version:
            raise HTTPException(
                409,
                "نسخه قرارداد تغییر کرده است؛ اطلاعات را تازه‌سازی و اصلاح را دوباره انجام دهید",
            )
        if row["archive_status"] == "archived" or row["status"] == "archived":
            raise HTTPException(409, "قرارداد بایگانی‌شده قابل ویرایش نیست")
        if row["status"] != "draft":
            raise HTTPException(409, "اصلاح فراداده فقط در وضعیت پیش‌نویس مجاز است")

        current_snapshot = db.execute(
            """SELECT body_snapshot FROM contract_versions
               WHERE contract_id=? AND version_number=?""",
            (contract_id, current_version),
        ).fetchone()
        if current_snapshot is None:
            raise HTTPException(409, "نسخه جاری قرارداد موجود نیست؛ اصلاح متوقف شد")

        next_version = current_version + 1
        created_by = actor["email"] if actor and actor.get("email") else "system-bootstrap"
        try:
            db.execute(
                """INSERT INTO contract_versions(
                       contract_id,version_number,title_snapshot,body_snapshot,
                       metadata_snapshot_json,created_by
                   ) VALUES(?,?,?,?,?,?)""",
                (
                    contract_id,
                    next_version,
                    payload.title,
                    current_snapshot["body_snapshot"],
                    serialize_contract_metadata(payload),
                    created_by,
                ),
            )
            updated = db.execute(
                """UPDATE contracts
                   SET contract_number=?,title=?,contract_type=?,
                       counterparty_name=?,counterparty_registration_no=?,
                       responsible_person=?,amount_minor=?,currency=?,
                       start_date=?,end_date=?,notes=?,
                       current_version=?,approved_version=NULL,status='draft'
                   WHERE id=? AND company_id=? AND current_version=?
                     AND status='draft' AND archive_status='active'""",
                (
                    payload.contract_number,
                    payload.title,
                    *payload.sql_values(),
                    next_version,
                    contract_id,
                    payload.company_id,
                    current_version,
                ),
            )
            if updated.rowcount != 1:
                raise HTTPException(
                    409,
                    "قرارداد هم‌زمان تغییر کرده است؛ فهرست را تازه‌سازی کنید",
                )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc) or "duplicate key value" in str(exc):
                raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
            raise

        from .audit import write_audit_fail_closed as write_audit
        try:
            write_audit(
                db,
                company_id=payload.company_id,
                actor=actor,
                entity_type="contract",
                entity_id=contract_id,
                action="contract.metadata_updated",
                version_number=next_version,
                details={
                    "previous_version": current_version,
                    "new_version": next_version,
                    "updated_fields": [
                        "contract_number", "title", "contract_type",
                        "counterparty_name", "counterparty_registration_no",
                        "responsible_person", "amount_minor", "currency",
                        "start_date", "end_date", "notes",
                    ],
                },
            )
        except Exception as exc:
            raise HTTPException(
                503,
                "ثبت رخداد ممیزی در دسترس نیست؛ تغییرات قرارداد ذخیره نشد و عملیات بازگردانی شد",
            ) from exc
        raw_result = dict(
            db.execute(
                "SELECT * FROM contracts WHERE id=? AND company_id=?",
                (contract_id, payload.company_id),
            ).fetchone()
        )
        # Store exactly the same field set and serialized values returned by
        # ContractResponse; otherwise a replay can expose DB-only columns.
        result = ContractResponse.model_validate(raw_result).model_dump(mode="json")
        _complete_idempotency(
            db,
            company_id=payload.company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=200,
            body=result,
        )
        return result


@app.get("/api/contracts", response_model=list[ContractResponse])
def list_contracts(
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    status: str | None = Query(default=None, pattern="^(draft|review|approved|archived)$"),
    archive_status: str | None = Query(default=None, pattern="^(active|archived)$"),
    contract_type: str | None = Query(
        default=None,
        pattern="^(service|goods_purchase|construction|nda|amendment|other)$",
    ),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["company_id=?"]
        parameters: list[str | int] = [company_id]
        if status == "archived":
            # Backward-compatible filter: archive state is no longer lifecycle status.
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
            parameters.extend([pattern, pattern, pattern, pattern])
        where_clause = " AND ".join(filters)
        total = db.execute(
            "SELECT COUNT(*) AS total FROM contracts WHERE " + where_clause,
            parameters,
        ).fetchone()["total"]
        rows = db.execute(
            "SELECT * FROM contracts WHERE " + where_clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
            [*parameters, limit, offset],
        ).fetchall()
        response.headers["X-Total-Count"] = str(total)
        response.headers["X-Page-Limit"] = str(limit)
        response.headers["X-Page-Offset"] = str(offset)
        response.headers["X-Has-More"] = "true" if offset + len(rows) < total else "false"
        return [dict(row) for row in rows]


class ContractArchiveIdempotency(BaseModel):
    company_id: str
    contract_id: int
    current_version: int
    approved_version: int | None
    target: str = "archived"


@app.post("/api/contracts/{contract_id}/transition", response_model=ContractResponse)
def change_contract_status(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    target: str = Query(pattern="^(draft|review|approved|archived)$"),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
    expected_current_version: int | None = Query(default=None, ge=1),
):
    with connect() as db:
        # Serialize SQLite archive/version transitions; PostgreSQL uses SELECT FOR UPDATE below.
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        required_role = "manager" if target in ("approved", "archived") else "specialist"
        authorize_company(db, actor, company_id, required_role)
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        contract = Contract(
            id=row["id"],
            company_id=row["company_id"],
            contract_number=row["contract_number"],
            title=row["title"],
            status=row["status"],
            current_version=row["current_version"],
            approved_version=row["approved_version"],
            archive_status=row["archive_status"],
        )

        if target == "archived":
            # Retry-safe archive commands must identify the exact version the caller
            # evaluated. Preserve legacy behavior only when no idempotency key is used.
            if idempotency_key is not None and expected_current_version is None:
                raise HTTPException(
                    422,
                    "برای درخواست بایگانی قابل‌بازیابی، شماره نسخهٔ مورد انتظار الزامی است",
                )
            # The readiness panel and the write must refer to the same immutable version.
            # Reject a stale precondition before claiming the idempotency key.
            if (
                expected_current_version is not None
                and expected_current_version != int(row["current_version"])
            ):
                raise HTTPException(
                    409,
                    "نسخه قرارداد از زمان بررسی آمادگی بایگانی تغییر کرده است؛ شرایط را دوباره بررسی کنید",
                )
            operation = "contracts.archive"
            fingerprint = ContractArchiveIdempotency(
                company_id=company_id,
                contract_id=contract_id,
                current_version=int(row["current_version"]),
                approved_version=(
                    int(row["approved_version"]) if row["approved_version"] is not None else None
                ),
                target="archived",
            )
            replay = _claim_idempotency(
                db,
                company_id=company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                payload=fingerprint,
            )
            if replay is not None:
                return JSONResponse(
                    status_code=replay.status_code,
                    content=replay.body,
                    headers={"Idempotency-Replayed": "true"},
                )
            try:
                archive_contract(contract)
            except DomainError as exc:
                raise HTTPException(409, str(exc)) from exc
            # The database trigger repeats this guard so direct SQL cannot bypass it.
            require_contract_approval_stages(
                db, company_id, contract_id, contract.current_version
            )
            require_contract_signature_approval(
                db, company_id, contract_id, contract.current_version
            )
            archived_by = actor["email"] if actor else "development-archive"
            changed = db.execute(
                """UPDATE contracts
                   SET archive_status='archived',archived_at=CURRENT_TIMESTAMP,archived_by=?
                   WHERE id=? AND company_id=? AND archive_status='active'""",
                (archived_by, contract_id, company_id),
            )
            if changed.rowcount != 1:
                raise HTTPException(409, "وضعیت بایگانی قرارداد هم‌زمان تغییر کرده است")
            updated = db.execute(
                "SELECT * FROM contracts WHERE id=? AND company_id=?",
                (contract_id, company_id),
            ).fetchone()
            from .audit import write_audit_fail_closed as write_audit
            try:
                write_audit(
                    db, company_id=company_id, actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.archived", version_number=updated["current_version"],
                    details={
                        "lifecycle_status": updated["status"],
                        "archive_status": updated["archive_status"],
                        "approved_version": updated["approved_version"],
                    },
                )
            except Exception as exc:
                # Archiving and its governance evidence are one atomic action.
                # The surrounding transaction rolls back the archive change and
                # any idempotency reservation when the audit store is unavailable.
                raise HTTPException(
                    503,
                    "ثبت رخداد ممیزی در دسترس نیست؛ بایگانی قرارداد انجام نشد و عملیات بازگردانی شد",
                ) from exc
            result = dict(updated)
            _complete_idempotency(
                db,
                company_id=company_id,
                actor=actor,
                operation=operation,
                key=idempotency_key,
                status_code=200,
                body=ContractResponse.model_validate(result),
            )
            return result

        try:
            status, approved_version = transition(contract, target)
        except DomainError as exc:
            raise HTTPException(409, str(exc)) from exc
        db.execute(
            "UPDATE contracts SET status=?, approved_version=? WHERE id=? AND company_id=?",
            (status, approved_version, contract_id, company_id),
        )
        updated = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?",
            (contract_id, company_id),
        ).fetchone()
        from .audit import write_audit_fail_closed as write_audit
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract", entity_id=contract_id,
            action="contract.status_changed", version_number=updated["current_version"],
            details={"from": row["status"], "to": status},
        )
        return dict(updated)