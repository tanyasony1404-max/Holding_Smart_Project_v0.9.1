"""Contract templates, immutable version snapshots and staged approval workflow.

When authentication is enabled, company membership and role checks are applied
server-side and the approver identity is derived from the authenticated session.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .database import connect, is_postgres
from .auth import ROLE_LEVEL, authorize_company, current_actor_optional
from .audit import write_audit
from .schemas import ContractMetadata, serialize_contract_metadata
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api", tags=["templates-and-approvals"])
APPROVAL_STAGES = ("legal", "finance", "executive")


def initialize_workflow() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS contract_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'عمومی',
            is_official INTEGER NOT NULL DEFAULT 0 CHECK(is_official IN (0,1)),
            active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
            scope TEXT NOT NULL DEFAULT 'company' CHECK(scope IN ('company','personal')),
            owner_user_id INTEGER,
            current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version > 0),
            published_version INTEGER,
            created_by TEXT NOT NULL DEFAULT 'migration:015',
            approved_by TEXT,
            published_by TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, code)
        );
        CREATE TABLE IF NOT EXISTS contract_template_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            template_id INTEGER NOT NULL REFERENCES contract_templates(id) ON DELETE RESTRICT,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            name_snapshot TEXT NOT NULL,
            body_snapshot TEXT NOT NULL,
            category_snapshot TEXT NOT NULL DEFAULT 'عمومی',
            status TEXT NOT NULL DEFAULT 'DRAFT'
                CHECK(status IN ('DRAFT','REVIEW','APPROVED','PUBLISHED','RETIRED')),
            created_by TEXT NOT NULL,
            submitted_by TEXT,
            approved_by TEXT,
            published_by TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            submitted_at TEXT,
            approved_at TEXT,
            published_at TEXT,
            UNIQUE(template_id, version_number),
            UNIQUE(company_id, template_id, version_number)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_template_versions_company_status
            ON contract_template_versions(company_id, status, template_id, version_number DESC);
        CREATE INDEX IF NOT EXISTS ix_contract_template_versions_template
            ON contract_template_versions(template_id, version_number DESC);
        CREATE TRIGGER IF NOT EXISTS prevent_template_snapshot_update_after_review
        BEFORE UPDATE OF name_snapshot, body_snapshot, category_snapshot
        ON contract_template_versions
        WHEN OLD.status <> 'DRAFT'
        BEGIN
            SELECT RAISE(ABORT, 'submitted contract template versions are immutable');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_contract_template_version_transition
        BEFORE UPDATE OF status ON contract_template_versions
        WHEN OLD.status <> NEW.status
         AND NOT (
            (OLD.status='DRAFT' AND NEW.status='REVIEW')
            OR (OLD.status='REVIEW' AND NEW.status='APPROVED')
            OR (OLD.status='APPROVED' AND NEW.status='PUBLISHED')
            OR (OLD.status='DRAFT' AND NEW.status='PUBLISHED'
                AND (SELECT scope FROM contract_templates WHERE id=OLD.template_id)='personal')
            OR (OLD.status IN ('DRAFT','REVIEW','APPROVED','PUBLISHED') AND NEW.status='RETIRED')
         )
        BEGIN
            SELECT RAISE(ABORT, 'invalid contract template version status transition');
        END;

        CREATE TRIGGER IF NOT EXISTS prevent_contract_template_version_delete
        BEFORE DELETE ON contract_template_versions
        BEGIN
            SELECT RAISE(ABORT, 'contract template version history cannot be deleted');
        END;
        CREATE TABLE IF NOT EXISTS contract_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract_id INTEGER NOT NULL REFERENCES contracts(id),
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            title_snapshot TEXT NOT NULL,
            body_snapshot TEXT NOT NULL DEFAULT '',
            metadata_snapshot_json TEXT NOT NULL DEFAULT '{}',
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(contract_id, version_number)
        );
        CREATE TABLE IF NOT EXISTS contract_approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract_id INTEGER NOT NULL REFERENCES contracts(id),
            version_number INTEGER NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN ('legal','finance','executive')),
            approver_id TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
            comment TEXT NOT NULL DEFAULT '',
            decided_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(contract_id, version_number, stage)
        );
        -- Approval decisions are an append-only governance ledger. Corrections
        -- require a new contract version and a new review cycle, not mutation.
        CREATE TRIGGER IF NOT EXISTS prevent_contract_approval_update
        BEFORE UPDATE ON contract_approvals
        BEGIN
            SELECT RAISE(ABORT, 'contract approval history is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_contract_approval_delete
        BEFORE DELETE ON contract_approvals
        BEGIN
            SELECT RAISE(ABORT, 'contract approval history is immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS prevent_version_after_archive
        BEFORE INSERT ON contract_versions
        WHEN (SELECT status FROM contracts WHERE id=NEW.contract_id) = 'archived'
        BEGIN
            SELECT RAISE(ABORT, 'archived contracts cannot receive new versions');
        END;
        """)

        version_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_versions)")
        }
        if "metadata_snapshot_json" not in version_columns:
            db.execute(
                "ALTER TABLE contract_versions ADD COLUMN metadata_snapshot_json "
                "TEXT NOT NULL DEFAULT '{}'"
            )
        # Reconstruct only the current legacy version from the current contract
        # master row. Previous historical metadata is unknown and remains '{}'.
        current_rows = db.execute(
            """SELECT c.*, v.version_number
               FROM contracts c JOIN contract_versions v
                 ON v.contract_id=c.id AND v.version_number=c.current_version
               WHERE v.metadata_snapshot_json='{}'"""
        ).fetchall()
        for current in current_rows:
            db.execute(
                """UPDATE contract_versions SET metadata_snapshot_json=?
                   WHERE contract_id=? AND version_number=?
                     AND metadata_snapshot_json='{}'""",
                (
                    serialize_contract_metadata(dict(current)),
                    current["id"],
                    current["version_number"],
                ),
            )

        existing_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contract_templates)")
        }
        legacy_scope_upgrade = "scope" not in existing_columns
        upgrades = {
            "category": "TEXT NOT NULL DEFAULT 'عمومی'",
            "scope": "TEXT NOT NULL DEFAULT 'company'",
            "owner_user_id": "INTEGER",
            "current_version": "INTEGER NOT NULL DEFAULT 1",
            "published_version": "INTEGER",
            "created_by": "TEXT NOT NULL DEFAULT 'migration:015'",
            "approved_by": "TEXT",
            "published_by": "TEXT",
        }
        for column, definition in upgrades.items():
            if column not in existing_columns:
                db.execute(f"ALTER TABLE contract_templates ADD COLUMN {column} {definition}")
        if legacy_scope_upgrade:
            # Previous is_official was a user-provided checkbox, not proof of governance.
            db.execute("UPDATE contract_templates SET is_official=0, scope='company'")
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contract_templates_company_category_active "
            "ON contract_templates(company_id, category, active, name)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS ix_contract_templates_company_scope_owner "
            "ON contract_templates(company_id, scope, owner_user_id, active)"
        )
        db.executescript("""
        CREATE TRIGGER IF NOT EXISTS validate_contract_template_scope_owner_insert
        BEFORE INSERT ON contract_templates
        WHEN NOT (
            (NEW.scope='company' AND NEW.owner_user_id IS NULL)
            OR (NEW.scope='personal' AND NEW.owner_user_id IS NOT NULL)
        )
        BEGIN
            SELECT RAISE(ABORT, 'contract template scope/owner mismatch');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_contract_template_scope_owner_update
        BEFORE UPDATE OF scope,owner_user_id ON contract_templates
        WHEN NOT (
            (NEW.scope='company' AND NEW.owner_user_id IS NULL)
            OR (NEW.scope='personal' AND NEW.owner_user_id IS NOT NULL)
        )
        BEGIN
            SELECT RAISE(ABORT, 'contract template scope/owner mismatch');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_contract_template_published_pointer_insert
        BEFORE INSERT ON contract_templates
        WHEN NEW.published_version IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM contract_template_versions v
            WHERE v.template_id=NEW.id
              AND v.version_number=NEW.published_version
              AND v.status='PUBLISHED'
        )
        BEGIN
            SELECT RAISE(ABORT, 'published template pointer must reference a published version');
        END;

        CREATE TRIGGER IF NOT EXISTS validate_contract_template_published_pointer_update
        BEFORE UPDATE OF published_version ON contract_templates
        WHEN NEW.published_version IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM contract_template_versions v
            WHERE v.template_id=NEW.id
              AND v.version_number=NEW.published_version
              AND v.status='PUBLISHED'
        )
        BEGIN
            SELECT RAISE(ABORT, 'published template pointer must reference a published version');
        END;
        """)

        contract_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(contracts)")
        }
        if "source_template_id" not in contract_columns:
            db.execute("ALTER TABLE contracts ADD COLUMN source_template_id INTEGER")
        if "source_template_version" not in contract_columns:
            db.execute("ALTER TABLE contracts ADD COLUMN source_template_version INTEGER")

        # Preserve every legacy template as an unpublished first version.
        db.execute(
            """INSERT INTO contract_template_versions(
                   company_id,template_id,version_number,name_snapshot,body_snapshot,
                   category_snapshot,status,created_by
               )
               SELECT t.company_id,t.id,t.current_version,t.name,t.body,t.category,
                      'DRAFT',t.created_by
               FROM contract_templates t
               WHERE NOT EXISTS (
                   SELECT 1 FROM contract_template_versions v
                   WHERE v.template_id=t.id AND v.version_number=t.current_version
               )"""
        )
        # Never promote a legacy checkbox to an official publication.
        db.execute(
            """UPDATE contract_templates
               SET published_version=NULL,is_official=0,scope='company'
               WHERE NOT EXISTS (
                   SELECT 1 FROM contract_template_versions v
                   WHERE v.template_id=contract_templates.id
                     AND v.version_number=contract_templates.current_version
                     AND v.status='PUBLISHED'
               )"""
        )


class TemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    category: str = Field(default="عمومی", min_length=1, max_length=80)
    scope: Literal["company", "personal"] = "company"

    @field_validator("code", "name", "body", "category")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("این فیلد نمی‌تواند خالی باشد")
        return normalized

    @field_validator("category")
    @classmethod
    def normalize_category(cls, value: str) -> str:
        return " ".join(value.split())


class TemplateRevisionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    category: str = Field(default="عمومی", min_length=1, max_length=80)

    @field_validator("name", "body", "category")
    @classmethod
    def normalize_revision_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("این فیلد نمی‌تواند خالی باشد")
        return normalized




class TemplateTransitionCommand(BaseModel):
    """Stable request fingerprint for a version-scoped template lifecycle action."""

    company_id: str = Field(min_length=1, max_length=80)
    template_id: int = Field(gt=0)
    version_number: int = Field(gt=0)
    action: Literal["submit", "approve", "publish", "retire"]


class ContractFromTemplate(ContractMetadata):
    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    created_by: str = Field(min_length=1, max_length=120)


class VersionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1)
    created_by: str = Field(min_length=1, max_length=120)


class ApprovalDecision(BaseModel):
    stage: str
    approver_id: str = Field(min_length=1, max_length=120)
    decision: str
    comment: str = Field(default="", max_length=4000)


class ContractSubmitIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    version_number: int = Field(gt=0)


class ContractApprovalIdempotency(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_id: int = Field(gt=0)
    version_number: int = Field(gt=0)
    stage: Literal["legal", "finance", "executive"]
    approver_id: str = Field(min_length=1, max_length=120)
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=4000)


def _template_actor_identity(actor: dict | None, fallback: str = "anonymous-development") -> str:
    return str(actor["email"]) if actor and actor.get("email") else fallback


def _template_for_company(
    db, template_id: int, company_id: str, *, lock: bool = False,
    include_inactive: bool = False,
):
    active_filter = "" if include_inactive else " AND active=1"
    return db.execute(
        "SELECT * FROM contract_templates WHERE id=? AND company_id=?" +
        active_filter + (" FOR UPDATE" if lock and is_postgres() else ""),
        (template_id, company_id),
    ).fetchone()


def _template_owner_required(template, actor: dict | None) -> None:
    if template["scope"] == "personal":
        if actor is None or template["owner_user_id"] is None:
            raise HTTPException(404, "الگوی شخصی یافت نشد")
        if int(actor["user_id"]) != int(template["owner_user_id"]):
            raise HTTPException(404, "الگوی شخصی یافت نشد")



def _template_catalog_is_privileged(db, actor: dict | None, company_id: str) -> bool:
    # Unauthenticated requests are allowed only by the explicit local-development
    # compatibility mode. Production/PostgreSQL requests require a verified actor.
    if actor is None:
        return True
    memberships = db.execute(
        "SELECT role FROM company_memberships WHERE user_id=? AND company_id=?",
        (actor["user_id"], company_id),
    ).fetchall()
    highest_role = max(
        (ROLE_LEVEL.get(row["role"], -1) for row in memberships),
        default=-1,
    )
    return highest_role >= ROLE_LEVEL["specialist"]


def _template_with_status(db, template_id: int):
    return db.execute(
        """SELECT t.*,v.status AS current_version_status,
                  v.created_by AS current_version_created_by,
                  p.name_snapshot AS published_name,
                  p.category_snapshot AS published_category
           FROM contract_templates t
           LEFT JOIN contract_template_versions v
             ON v.template_id=t.id AND v.version_number=t.current_version
           LEFT JOIN contract_template_versions p
             ON p.template_id=t.id AND p.version_number=t.published_version
                AND p.status='PUBLISHED'
           WHERE t.id=?""",
        (template_id,),
    ).fetchone()


@router.post("/templates", status_code=201)
def create_template(
    payload: TemplateCreate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create the first immutable template draft with safe response replay."""
    if payload.scope == "personal" and actor is None:
        raise HTTPException(401, "برای ایجاد الگوی شخصی ابتدا وارد شوید")
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            authorize_company(db, actor, payload.company_id, "specialist")

            operation = "templates.create"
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

            created_by = _template_actor_identity(actor)
            owner_user_id = (
                int(actor["user_id"])
                if actor and payload.scope == "personal"
                else None
            )
            cur = db.execute(
                """INSERT INTO contract_templates(
                       company_id,code,name,body,category,is_official,scope,
                       owner_user_id,current_version,published_version,created_by
                   ) VALUES(?,?,?,?,?,0,?,?,1,NULL,?)""",
                (
                    payload.company_id, payload.code, payload.name, payload.body,
                    payload.category, payload.scope, owner_user_id, created_by,
                ),
            )
            template_id = int(cur.lastrowid)
            db.execute(
                """INSERT INTO contract_template_versions(
                       company_id,template_id,version_number,name_snapshot,
                       body_snapshot,category_snapshot,status,created_by
                   ) VALUES(?,?,1,?,?,?,'DRAFT',?)""",
                (
                    payload.company_id, template_id, payload.name, payload.body,
                    payload.category, created_by,
                ),
            )
            write_audit(
                db, company_id=payload.company_id, actor=actor,
                entity_type="contract_template", entity_id=template_id,
                action="template.created",
                details={
                    "code": payload.code, "category": payload.category,
                    "scope": payload.scope, "version": 1, "status": "DRAFT",
                },
            )
            result = dict(_template_with_status(db, template_id))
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
            raise HTTPException(409, "کد الگو در این شرکت تکراری است") from exc
        raise


@router.get("/templates")
def list_templates(
    response: Response,
    company_id: str = Query(min_length=1, max_length=80),
    category: str | None = Query(default=None, min_length=1, max_length=80),
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=1000000),
    actor: dict | None = Depends(current_actor_optional),
):
    """List a bounded, tenant-scoped catalog page without changing the array API.

    Specialists may inspect current working versions. Ordinary members receive
    only official, published company templates and their exact immutable
    published snapshot. Personal templates remain owner-only.
    """
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        filters = ["t.company_id=?", "t.active=1"]
        parameters: list[object] = [company_id]
        if actor is None:
            filters.append("t.scope='company'")
        else:
            filters.append("(t.scope='company' OR (t.scope='personal' AND t.owner_user_id=?))")
            parameters.append(int(actor["user_id"]))

        privileged_catalog = _template_catalog_is_privileged(db, actor, company_id)
        if not privileged_catalog:
            filters.append(
                "((t.scope='company' AND t.is_official=1 AND t.published_version IS NOT NULL) "
                "OR (t.scope='personal' AND t.owner_user_id=? AND t.published_version IS NOT NULL))"
            )
            parameters.append(int(actor["user_id"]))

        if category is not None:
            category_column = "t.category" if privileged_catalog else "p.category_snapshot"
            filters.append(category_column + "=?")
            parameters.append(category.strip())

        order_by = (
            "t.category,t.name,t.id"
            if privileged_catalog
            else "p.category_snapshot,p.name_snapshot,t.id"
        )
        from_clause = (
            " FROM contract_templates t "
            "LEFT JOIN contract_template_versions p "
            "ON p.template_id=t.id AND p.version_number=t.published_version "
            "AND p.status='PUBLISHED' "
            "WHERE " + " AND ".join(filters)
        )
        total_row = db.execute(
            "SELECT COUNT(*) AS total" + from_clause,
            parameters,
        ).fetchone()
        total_count = int(total_row["total"])

        rows = db.execute(
            """SELECT t.*,v.status AS current_version_status,
                      v.created_by AS current_version_created_by,
                      p.name_snapshot AS published_name,
                      p.body_snapshot AS published_body,
                      p.category_snapshot AS published_category
               FROM contract_templates t
               LEFT JOIN contract_template_versions v
                 ON v.template_id=t.id AND v.version_number=t.current_version
               LEFT JOIN contract_template_versions p
                 ON p.template_id=t.id AND p.version_number=t.published_version
                    AND p.status='PUBLISHED'
               WHERE """ + " AND ".join(filters) + " ORDER BY " + order_by +
            " LIMIT ? OFFSET ?",
            [*parameters, limit, offset],
        ).fetchall()

        has_more = offset + len(rows) < total_count
        response.headers["X-Total-Count"] = str(total_count)
        response.headers["X-Page-Limit"] = str(limit)
        response.headers["X-Page-Offset"] = str(offset)
        response.headers["X-Has-More"] = "true" if has_more else "false"

        # Reads that expose unpublished or in-review working catalog metadata
        # are auditable. Ordinary published-snapshot reads do not create noisy
        # audit events; no template body or user-supplied search text is logged.
        if actor is not None and privileged_catalog:
            write_audit(
                db,
                company_id=company_id,
                actor=actor,
                entity_type="contract_template_catalog",
                entity_id="list",
                action="template.catalog_read",
                details={
                    "category": category.strip() if category is not None else None,
                    "limit": limit,
                    "offset": offset,
                    "result_count": len(rows),
                    "total_count": total_count,
                    "has_more": has_more,
                    "includes_working_versions": True,
                },
            )

        if privileged_catalog:
            return [dict(row) for row in rows]

        # Ordinary members receive the exact immutable published snapshot. Draft
        # fields, status and current-version authorship must not leak via t.*.
        visible = []
        for row in rows:
            item = dict(row)
            item["name"] = item["published_name"]
            item["body"] = item["published_body"]
            item["category"] = item["published_category"]
            item["current_version"] = item["published_version"]
            item["current_version_status"] = "PUBLISHED"
            item["current_version_created_by"] = None
            item["approved_by"] = None
            item["published_by"] = None
            # published_body is intentionally retained: it is the public content
            # of the published snapshot and is used by amendment template prefill.
            visible.append(item)
        return visible


@router.post("/templates/{template_id}/revisions", status_code=201)
def create_template_revision(
    template_id: int,
    payload: TemplateRevisionCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create one immutable template revision with safe response replay."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")

        # Read and lock the template even when it has since been retired. A
        # committed retry must remain replayable after the source changes state.
        template = db.execute(
            "SELECT * FROM contract_templates WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (template_id, company_id),
        ).fetchone()
        if template is None:
            raise HTTPException(404, "الگو یافت نشد")
        _template_owner_required(template, actor)

        operation = f"templates.revision.create:{template_id}"
        replay = _claim_idempotency(
            db,
            company_id=company_id,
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

        if template["active"] != 1:
            raise HTTPException(404, "الگو در چرخه فعال قرار ندارد")

        current = db.execute(
            "SELECT * FROM contract_template_versions WHERE template_id=? AND version_number=?",
            (template_id, template["current_version"]),
        ).fetchone()
        if current is None or current["status"] != "PUBLISHED":
            raise HTTPException(409, "تا زمانی که نسخه جاری منتشر نشده، نسخه جدید دیگری ایجاد نمی‌شود")

        number = int(template["current_version"]) + 1
        created_by = _template_actor_identity(actor)
        db.execute(
            """INSERT INTO contract_template_versions(
                   company_id,template_id,version_number,name_snapshot,body_snapshot,
                   category_snapshot,status,created_by
               ) VALUES(?,?,?,?,?,?,'DRAFT',?)""",
            (
                company_id, template_id, number, payload.name, payload.body,
                payload.category, created_by,
            ),
        )
        db.execute(
            """UPDATE contract_templates
               SET name=?,body=?,category=?,current_version=?,approved_by=NULL,published_by=NULL
               WHERE id=? AND company_id=?""",
            (payload.name, payload.body, payload.category, number, template_id, company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_template", entity_id=template_id,
            action="template.revision_created", version_number=number,
            details={"status": "DRAFT"},
        )
        result = dict(db.execute(
            "SELECT * FROM contract_template_versions WHERE template_id=? AND version_number=?",
            (template_id, number),
        ).fetchone())
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=201,
            body=result,
        )
        return result


@router.get("/templates/{template_id}/versions")
def list_template_versions(
    template_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        template = _template_for_company(db, template_id, company_id)
        if template is None:
            raise HTTPException(404, "الگو یافت نشد")
        _template_owner_required(template, actor)
        privileged_catalog = _template_catalog_is_privileged(db, actor, company_id)
        personal_owner = (
            template["scope"] == "personal"
            and actor is not None
            and template["owner_user_id"] is not None
            and int(template["owner_user_id"]) == int(actor["user_id"])
        )
        version_filter = ""
        if not privileged_catalog and not personal_owner:
            # Ordinary members may inspect only versions that were actually
            # published. DRAFT/REVIEW/APPROVED metadata remains specialist-only.
            version_filter = (
                " AND status IN ('PUBLISHED','RETIRED') AND published_at IS NOT NULL"
            )
        rows = db.execute(
            """SELECT id,template_id,version_number,name_snapshot,category_snapshot,
                      status,created_by,created_at,submitted_by,submitted_at,
                      approved_by,approved_at,published_by,published_at
               FROM contract_template_versions
               WHERE company_id=? AND template_id=?""" + version_filter +
            " ORDER BY version_number DESC",
            (company_id,template_id),
        ).fetchall()
        return [dict(row) for row in rows]



def _claim_template_transition(
    db,
    *,
    company_id: str,
    actor: dict | None,
    template_id: int,
    version_number: int,
    action: Literal["submit", "approve", "publish", "retire"],
    key: str | None,
):
    command = TemplateTransitionCommand(
        company_id=company_id,
        template_id=template_id,
        version_number=version_number,
        action=action,
    )
    return _claim_idempotency(
        db,
        company_id=company_id,
        actor=actor,
        operation=f"templates.transition.{action}:{template_id}",
        key=key,
        payload=command,
    )


def _complete_template_transition(
    db,
    *,
    company_id: str,
    actor: dict | None,
    template_id: int,
    action: Literal["submit", "approve", "publish", "retire"],
    key: str | None,
    body,
):
    _complete_idempotency(
        db,
        company_id=company_id,
        actor=actor,
        operation=f"templates.transition.{action}:{template_id}",
        key=key,
        status_code=200,
        body=body,
    )


def _template_transition_replay_response(replay):
    if replay is None:
        return None
    return JSONResponse(
        status_code=replay.status_code,
        content=replay.body,
        headers={"Idempotency-Replayed": "true"},
    )


@router.post("/templates/{template_id}/submit")
def submit_template_for_review(
    template_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        template = _template_for_company(
            db, template_id, company_id, lock=True, include_inactive=True
        )
        if template is None or (template["active"] != 1 and idempotency_key is None):
            raise HTTPException(404, "الگو یافت نشد")
        _template_owner_required(template, actor)
        if template["scope"] != "company":
            raise HTTPException(409, "الگوی شخصی برای استفاده مالک منتشر می‌شود و مسیر تأیید شرکتی ندارد")
        if idempotency_key is not None and version_number is None:
            raise HTTPException(422, "برای درخواست قابل‌بازیابی، شماره نسخه الزامی است")
        target_version = int(version_number or template["current_version"])
        version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=?""",
            (company_id, template_id, target_version),
        ).fetchone()
        if version is None:
            raise HTTPException(404, "نسخه الگو یافت نشد")
        replay = _claim_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            version_number=target_version, action="submit", key=idempotency_key,
        )
        replay_response = _template_transition_replay_response(replay)
        if replay_response is not None:
            return replay_response
        if template["active"] != 1:
            raise HTTPException(409, "الگوی غیرفعال قابل ارسال برای بررسی نیست")
        if target_version != int(template["current_version"]):
            raise HTTPException(409, "فقط نسخه جاری الگو قابل ارسال برای بررسی است")
        if version["status"] != "DRAFT":
            raise HTTPException(409, "فقط نسخه پیش‌نویس قابل ارسال برای بررسی است")
        submitted_by = _template_actor_identity(actor, "development-specialist")
        db.execute(
            """UPDATE contract_template_versions
               SET status='REVIEW',submitted_by=?,submitted_at=CURRENT_TIMESTAMP
               WHERE company_id=? AND template_id=? AND version_number=? AND status='DRAFT'""",
            (submitted_by,company_id,template_id,target_version),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_template", entity_id=template_id,
            action="template.submitted", version_number=target_version,
            details={"scope":template["scope"],"status":"REVIEW"},
        )
        result = dict(_template_with_status(db,template_id))
        _complete_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            action="submit", key=idempotency_key, body=result,
        )
        return result


@router.post("/templates/{template_id}/approve")
def approve_template_version(
    template_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "manager")
        template = _template_for_company(
            db, template_id, company_id, lock=True, include_inactive=True
        )
        if template is None or (template["active"] != 1 and idempotency_key is None):
            raise HTTPException(404, "الگو یافت نشد")
        if template["scope"] != "company":
            raise HTTPException(409, "نسخه شخصی نیازمند تأیید مدیر شرکت نیست")
        if idempotency_key is not None and version_number is None:
            raise HTTPException(422, "برای درخواست قابل‌بازیابی، شماره نسخه الزامی است")
        target_version = int(version_number or template["current_version"])
        version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=?""",
            (company_id,template_id,target_version),
        ).fetchone()
        if version is None:
            raise HTTPException(404, "نسخه الگو یافت نشد")
        approved_by = _template_actor_identity(actor, "development-manager")
        if actor is not None and approved_by == version["created_by"]:
            raise HTTPException(403, "ایجادکننده نسخه مجاز به تأیید همان نسخه نیست")
        replay = _claim_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            version_number=target_version, action="approve", key=idempotency_key,
        )
        replay_response = _template_transition_replay_response(replay)
        if replay_response is not None:
            return replay_response
        if template["active"] != 1:
            raise HTTPException(409, "الگوی غیرفعال قابل تأیید نیست")
        if target_version != int(template["current_version"]):
            raise HTTPException(409, "فقط نسخه جاری الگو قابل تأیید است")
        if version["status"] != "REVIEW":
            raise HTTPException(409, "فقط نسخه در حال بررسی قابل تأیید است")
        db.execute(
            """UPDATE contract_template_versions
               SET status='APPROVED',approved_by=?,approved_at=CURRENT_TIMESTAMP
               WHERE company_id=? AND template_id=? AND version_number=? AND status='REVIEW'""",
            (approved_by,company_id,template_id,target_version),
        )
        db.execute(
            "UPDATE contract_templates SET approved_by=? WHERE id=? AND company_id=?",
            (approved_by,template_id,company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_template", entity_id=template_id,
            action="template.approved", version_number=target_version,
            details={"status":"APPROVED"},
        )
        result = dict(_template_with_status(db,template_id))
        _complete_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            action="approve", key=idempotency_key, body=result,
        )
        return result


@router.post("/templates/{template_id}/publish")
def publish_template_version(
    template_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        # Establish the tenant RLS context before reading the template row.
        authorize_company(db, actor, company_id, "user")
        template = _template_for_company(
            db, template_id, company_id, lock=True, include_inactive=True
        )
        if template is None or (template["active"] != 1 and idempotency_key is None):
            raise HTTPException(404, "الگو یافت نشد")
        if idempotency_key is not None and version_number is None:
            raise HTTPException(422, "برای درخواست قابل‌بازیابی، شماره نسخه الزامی است")
        target_version = int(version_number or template["current_version"])
        version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=?""",
            (company_id,template_id,target_version),
        ).fetchone()
        if version is None:
            raise HTTPException(404, "نسخه الگو یافت نشد")
        if template["scope"] == "personal":
            authorize_company(db, actor, company_id, "specialist")
            _template_owner_required(template, actor)
            publisher = _template_actor_identity(actor, "development-personal-owner")
            official = 0
        else:
            authorize_company(db, actor, company_id, "senior_manager")
            publisher = _template_actor_identity(actor, "development-senior-manager")
            if publisher == version["created_by"] or publisher == version["approved_by"]:
                raise HTTPException(403, "انتشار باید توسط مدیر ارشد مستقل از ایجادکننده و تأییدکننده انجام شود")
            official = 1
        replay = _claim_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            version_number=target_version, action="publish", key=idempotency_key,
        )
        replay_response = _template_transition_replay_response(replay)
        if replay_response is not None:
            return replay_response
        if template["active"] != 1:
            raise HTTPException(409, "الگوی غیرفعال قابل انتشار نیست")
        if target_version != int(template["current_version"]):
            raise HTTPException(409, "فقط نسخه جاری الگو قابل انتشار است")
        if version["status"] == "DRAFT" and template["scope"] == "personal":
            new_status = "PUBLISHED"
        elif version["status"] == "APPROVED" and template["scope"] == "company":
            new_status = "PUBLISHED"
        elif template["scope"] == "personal":
            raise HTTPException(409, "فقط پیش‌نویس شخصی قابل انتشار است")
        else:
            raise HTTPException(409, "انتشار قالب شرکتی فقط پس از تأیید مدیر مجاز است")
        db.execute(
            """UPDATE contract_template_versions
               SET status='RETIRED'
               WHERE template_id=? AND company_id=? AND status='PUBLISHED'
                 AND version_number<>?""",
            (template_id,company_id,target_version),
        )
        db.execute(
            """UPDATE contract_template_versions
               SET status=?,published_by=?,published_at=CURRENT_TIMESTAMP
               WHERE template_id=? AND company_id=? AND version_number=?""",
            (new_status,publisher,template_id,company_id,target_version),
        )
        db.execute(
            """UPDATE contract_templates
               SET published_version=?,is_official=?,published_by=?
               WHERE id=? AND company_id=?""",
            (target_version,official,publisher,template_id,company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_template", entity_id=template_id,
            action="template.published", version_number=target_version,
            details={"scope":template["scope"],"official":bool(official)},
        )
        result = dict(_template_with_status(db,template_id))
        _complete_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            action="publish", key=idempotency_key, body=result,
        )
        return result


@router.post("/templates/{template_id}/retire")
def retire_template(
    template_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "senior_manager")
        template = _template_for_company(
            db, template_id, company_id, lock=True, include_inactive=True
        )
        if template is None or (template["active"] != 1 and idempotency_key is None):
            raise HTTPException(404, "الگو یافت نشد")
        if idempotency_key is not None and version_number is None:
            raise HTTPException(422, "برای درخواست قابل‌بازیابی، شماره نسخه الزامی است")
        target_version = int(version_number or template["current_version"])
        version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=?""",
            (company_id,template_id,target_version),
        ).fetchone()
        if version is None:
            raise HTTPException(404, "نسخه الگو یافت نشد")
        replay = _claim_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            version_number=target_version, action="retire", key=idempotency_key,
        )
        replay_response = _template_transition_replay_response(replay)
        if replay_response is not None:
            return replay_response
        if template["active"] != 1:
            raise HTTPException(409, "الگو قبلاً از چرخه فعال خارج شده است")
        if target_version != int(template["current_version"]):
            raise HTTPException(409, "برای خروج الگو از چرخه فعال، نسخه جاری را مشخص کنید")
        db.execute(
            """UPDATE contract_template_versions
               SET status='RETIRED'
               WHERE template_id=? AND company_id=?
                 AND status IN ('DRAFT','REVIEW','APPROVED','PUBLISHED')""",
            (template_id,company_id),
        )
        db.execute(
            """UPDATE contract_templates
               SET active=0,is_official=0,published_version=NULL
               WHERE id=? AND company_id=?""",
            (template_id,company_id),
        )
        write_audit(
            db, company_id=company_id, actor=actor,
            entity_type="contract_template", entity_id=template_id,
            action="template.retired", version_number=target_version,
            details={"scope":template["scope"]},
        )
        result = {"template_id":template_id,"active":False,"retired":True}
        _complete_template_transition(
            db, company_id=company_id, actor=actor, template_id=template_id,
            action="retire", key=idempotency_key, body=result,
        )
        return result


@router.post("/templates/{template_id}/contracts", status_code=201)
def create_from_template(
    template_id: int,
    payload: ContractFromTemplate,
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create a contract from an immutable published template snapshot.

    Idempotency reservation, contract, version snapshot, audit event and stored
    response share one transaction. Template locking serializes creation with
    publication so the contract always records one coherent published version.
    """
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, payload.company_id, "specialist")

        operation = f"contracts.template.create:{template_id}"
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

        template = _template_for_company(
            db, template_id, payload.company_id, lock=True
        )
        if template is None:
            raise HTTPException(404, "الگوی فعال در شرکت موردنظر یافت نشد")
        _template_owner_required(template, actor)
        published_version = template["published_version"]
        if published_version is None:
            raise HTTPException(409, "ابتدا باید نسخه تأیید و منتشرشده الگو انتخاب شود")

        version = db.execute(
            """SELECT * FROM contract_template_versions
               WHERE company_id=? AND template_id=? AND version_number=? AND status='PUBLISHED'""",
            (payload.company_id, template_id, published_version),
        ).fetchone()
        if version is None:
            raise HTTPException(409, "نسخه منتشرشده الگو در دسترس نیست")

        try:
            cur = db.execute(
                """INSERT INTO contracts(
                       company_id, contract_number, title, contract_type,
                       counterparty_name, counterparty_registration_no,
                       responsible_person, amount_minor, currency,
                       start_date, end_date, notes,source_template_id,source_template_version
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    payload.company_id, payload.contract_number, payload.title,
                    *payload.sql_values(), template_id, published_version,
                ),
            )
            contract_id = int(cur.lastrowid)
            created_by = _template_actor_identity(actor, payload.created_by)
            db.execute(
                """INSERT INTO contract_versions(
                       contract_id,version_number,title_snapshot,body_snapshot,
                       metadata_snapshot_json,created_by
                   ) VALUES(?,?,?,?,?,?)""",
                (
                    contract_id, 1, payload.title, version["body_snapshot"],
                    serialize_contract_metadata(payload), created_by,
                ),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc) or "duplicate key value" in str(exc):
                raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
            raise

        write_audit(
            db, company_id=payload.company_id, actor=actor,
            entity_type="contract", entity_id=contract_id,
            action="contract.created_from_template", version_number=1,
            details={
                "contract_number": payload.contract_number,
                "template_id": template_id,
                "template_version": published_version,
            },
        )
        result = dict(
            db.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone()
        )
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


@router.get("/contracts/{contract_id}/versions")
def list_versions(contract_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?", (contract_id, company_id)
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        rows = db.execute(
            "SELECT * FROM contract_versions WHERE contract_id=? ORDER BY version_number DESC",
            (contract_id,),
        ).fetchall()
        return [dict(row) for row in rows]


@router.post("/contracts/{contract_id}/versions", status_code=201)
def add_version(
    contract_id: int,
    payload: VersionCreate,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Create one immutable contract version, safely replaying uncertain responses."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")

        operation = f"contracts.version.create:{contract_id}"
        # Lock the contract row before claiming the key so concurrent requests
        # cannot allocate the same version number or lose the original response.
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        if row["archive_status"] == "archived" or row["status"] == "archived":
            raise HTTPException(409, "قرارداد بایگانی‌شده قابل ویرایش نیست")
        number = row["current_version"] + 1
        db.execute(
            """INSERT INTO contract_versions(
                   contract_id,version_number,title_snapshot,body_snapshot,
                   metadata_snapshot_json,created_by
               ) VALUES(?,?,?,?,?,?)""",
            (
                contract_id, number, payload.title, payload.body,
                serialize_contract_metadata(dict(row)),
                actor["email"] if actor else payload.created_by,
            ),
        )
        db.execute(
            "UPDATE contracts SET title=?,current_version=?,approved_version=NULL,status='draft' WHERE id=?",
            (payload.title, number, contract_id),
        )
        write_audit(db, company_id=row["company_id"], actor=actor,
                    entity_type="contract", entity_id=contract_id,
                    action="contract.version_created", version_number=number,
                    details={"title": payload.title})
        result = dict(db.execute(
            "SELECT * FROM contract_versions WHERE contract_id=? AND version_number=?",
            (contract_id, number),
        ).fetchone())
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=201, body=result,
        )
        return result


@router.post("/contracts/{contract_id}/submit")
def submit_for_approval(
    contract_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        authorize_company(db, actor, company_id, "specialist")
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")

        target_version = int(version_number or row["current_version"])
        version_row = db.execute(
            "SELECT version_number FROM contract_versions WHERE contract_id=? AND version_number=?",
            (contract_id, target_version),
        ).fetchone()
        if version_row is None:
            raise HTTPException(404, "نسخه قرارداد یافت نشد")

        operation = "contracts.submit_for_approval"
        fingerprint = ContractSubmitIdempotency(
            company_id=company_id, contract_id=contract_id,
            version_number=target_version,
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if target_version != int(row["current_version"]):
            raise HTTPException(409, "فقط نسخه جاری قرارداد قابل ارسال برای تأیید است")
        if row["status"] != "draft":
            raise HTTPException(409, "فقط پیش‌نویس قابل ارسال برای تأیید است")
        rejected = db.execute(
            "SELECT 1 FROM contract_approvals WHERE contract_id=? AND version_number=? AND decision='rejected'",
            (contract_id, target_version),
        ).fetchone()
        if rejected:
            raise HTTPException(409, "پس از رد قرارداد، برای ارسال مجدد باید نسخه جدید ایجاد شود")
        db.execute("UPDATE contracts SET status='review' WHERE id=?", (contract_id,))
        write_audit(
            db, company_id=row["company_id"], actor=actor,
            entity_type="contract", entity_id=contract_id,
            action="contract.submitted", version_number=target_version,
            details={"status": "review"},
        )
        result = {
            "contract_id": contract_id, "version": target_version,
            "required_stages": list(APPROVAL_STAGES), "status": "review",
        }
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result


@router.post("/contracts/{contract_id}/approvals")
def record_approval(
    contract_id: int,
    payload: ApprovalDecision,
    company_id: str = Query(min_length=1, max_length=80),
    version_number: int | None = Query(default=None, ge=1),
    actor: dict | None = Depends(current_actor_optional),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    if payload.stage not in APPROVAL_STAGES or payload.decision not in ("approved", "rejected"):
        raise HTTPException(422, "مرحله یا تصمیم تأیید نامعتبر است")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        required_role = "senior_manager" if payload.stage == "executive" else "manager"
        authorize_company(db, actor, company_id, required_role)
        row = db.execute(
            "SELECT * FROM contracts WHERE id=? AND company_id=?" +
            (" FOR UPDATE" if is_postgres() else ""),
            (contract_id, company_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")

        target_version = int(version_number or row["current_version"])
        version_row = db.execute(
            "SELECT created_by FROM contract_versions WHERE contract_id=? AND version_number=?",
            (contract_id, target_version),
        ).fetchone()
        if version_row is None:
            raise HTTPException(404, "نسخه قرارداد یافت نشد")
        approver_identity = actor["email"] if actor else payload.approver_id
        operation = "contracts.approval.record"
        fingerprint = ContractApprovalIdempotency(
            company_id=company_id, contract_id=contract_id,
            version_number=target_version, stage=payload.stage,
            approver_id=approver_identity, decision=payload.decision,
            comment=payload.comment,
        )
        replay = _claim_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, payload=fingerprint,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code, content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )
        if target_version != int(row["current_version"]):
            raise HTTPException(409, "فقط نسخه جاری قرارداد قابل تأیید است")
        if row["status"] != "review":
            raise HTTPException(409, "قرارداد در وضعیت بررسی نیست")
        prior = db.execute(
            "SELECT stage,decision,approver_id FROM contract_approvals WHERE contract_id=? AND version_number=?",
            (contract_id, target_version),
        ).fetchall()
        decisions = {item["stage"]: item["decision"] for item in prior}
        if actor is not None:
            if version_row and version_row["created_by"].strip().lower() == actor["email"].strip().lower():
                raise HTTPException(403, "ایجادکننده نسخه مجاز به تأیید همان نسخه نیست")
            if any(item["approver_id"].strip().lower() == actor["email"].strip().lower() for item in prior):
                raise HTTPException(409, "هر مرحله تأیید باید توسط کاربر مجزایی انجام شود")
        expected = next((stage for stage in APPROVAL_STAGES if stage not in decisions), None)
        if payload.stage != expected:
            raise HTTPException(409, f"مرحله بعدی مورد انتظار: {expected}")
        db.execute(
            """INSERT INTO contract_approvals(contract_id,version_number,stage,approver_id,decision,comment)
               VALUES(?,?,?,?,?,?)""",
            (contract_id, target_version, payload.stage, approver_identity, payload.decision, payload.comment),
        )
        write_audit(
            db, company_id=row["company_id"], actor=actor,
            entity_type="contract", entity_id=contract_id,
            action="contract.approval_recorded", version_number=target_version,
            details={"stage": payload.stage, "decision": payload.decision},
        )
        if payload.decision == "rejected":
            db.execute("UPDATE contracts SET status='draft',approved_version=NULL WHERE id=?", (contract_id,))
            result = {"status": "draft", "decision": "rejected", "stage": payload.stage}
        else:
            decisions[payload.stage] = "approved"
            if all(decisions.get(stage) == "approved" for stage in APPROVAL_STAGES):
                db.execute(
                    "UPDATE contracts SET status='approved',approved_version=? WHERE id=?",
                    (target_version, contract_id),
                )
                result = {"status": "approved", "approved_version": target_version}
            else:
                next_stage = next(
                    stage for stage in APPROVAL_STAGES if stage not in decisions
                )
                result = {
                    "status": "review", "approved_stage": payload.stage,
                    "next_stage": next_stage,
                }
        _complete_idempotency(
            db, company_id=company_id, actor=actor, operation=operation,
            key=idempotency_key, status_code=200, body=result,
        )
        return result


@router.get("/contracts/{contract_id}/approvals")
def list_approvals(contract_id: int, company_id: str, actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        contract = db.execute(
            "SELECT id FROM contracts WHERE id=? AND company_id=?", (contract_id, company_id)
        ).fetchone()
        if contract is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        rows = db.execute(
            "SELECT * FROM contract_approvals WHERE contract_id=? ORDER BY version_number, id",
            (contract_id,),
        ).fetchall()
        return [dict(row) for row in rows]
