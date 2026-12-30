"""PostgreSQL application-role tests for the approval-ledger insert boundary."""
from __future__ import annotations

import os
import uuid

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from fastapi.testclient import TestClient

from app.auth import (
    _bind_signed_company_context,
    create_user_membership,
    set_authenticated_user_context,
)
from app.database import connect, is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _set_application_tenant_context(db, user_id: int, company_id: str) -> None:
    set_authenticated_user_context(db, user_id)
    _bind_signed_company_context(db, {"user_id": user_id}, company_id)


def test_postgres_application_role_cannot_spoof_or_escalate_contract_approval_insert(
    monkeypatch, tmp_path
):
    """The holding_app role must not impersonate an approver or skip stage-role checks."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "approval-insert-guard"))
    suffix = uuid.uuid4().hex[:12]
    company = "pg-approval-insert-guard-" + suffix
    password = "Postgres-Approval-Insert-Guard-2026!"
    members = {
        "author": (f"approval-author-{suffix}@example.com", "manager"),
        "legal": (f"approval-legal-{suffix}@example.com", "manager"),
        "finance": (f"approval-finance-{suffix}@example.com", "manager"),
        "manager_escalation": (f"approval-manager-{suffix}@example.com", "manager"),
        "specialist": (f"approval-specialist-{suffix}@example.com", "specialist"),
        "executive": (f"approval-executive-{suffix}@example.com", "senior_manager"),
    }
    user_ids = {
        key: create_user_membership(
            email, f"Approval Guard {key}", password, company, role
        )
        for key, (email, role) in members.items()
    }

    with TestClient(app) as client:
        headers = {key: _login(client, email, password)
                   for key, (email, _) in members.items()}
        created = client.post("/api/contracts", headers=headers["author"], json={
            "company_id": company,
            "contract_number": "PG-APPROVAL-INSERT-" + suffix,
            "title": "PostgreSQL approval insert identity guard",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]
        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}",
            headers=headers["author"],
        )
        assert submitted.status_code == 200, submitted.text

        # A valid member cannot target a contract owned by another tenant.
        foreign_company = "pg-approval-insert-guard-foreign-" + suffix
        foreign_author_email = f"approval-foreign-author-{suffix}@example.com"
        foreign_author_id = create_user_membership(
            foreign_author_email, "Foreign Tenant Author", password, foreign_company, "manager"
        )
        foreign_headers = _login(client, foreign_author_email, password)
        foreign_created = client.post("/api/contracts", headers=foreign_headers, json={
            "company_id": foreign_company,
            "contract_number": "PG-APPROVAL-FOREIGN-" + suffix,
            "title": "Foreign tenant approval guard",
        })
        assert foreign_created.status_code == 201, foreign_created.text
        foreign_contract_id = foreign_created.json()["id"]
        foreign_submitted = client.post(
            f"/api/contracts/{foreign_contract_id}/submit?company_id={foreign_company}",
            headers=foreign_headers,
        )
        assert foreign_submitted.status_code == 200, foreign_submitted.text

        # A signed context cannot be bound to a tenant where the actor is not a member.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="signed user and company context"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["legal"], foreign_company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','non-member tenant context')""",
                    (foreign_contract_id, members["legal"][0]),
                )

        # A valid context for company A still cannot write to a company B contract.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="outside the authenticated company"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["legal"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','cross-tenant target')""",
                    (foreign_contract_id, members["legal"][0]),
                )

        # A valid tenant member still cannot insert approval evidence while a contract is draft.
        draft_created = client.post("/api/contracts", headers=headers["author"], json={
            "company_id": company,
            "contract_number": "PG-APPROVAL-DRAFT-" + suffix,
            "title": "Draft status approval guard",
        })
        assert draft_created.status_code == 201, draft_created.text
        draft_contract_id = draft_created.json()["id"]
        with pytest.raises(psycopg.errors.CheckViolation, match="current version in review"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["legal"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','draft contract cannot be approved')""",
                    (draft_contract_id, members["legal"][0]),
                )

        # A specialist is a valid company member but does not hold approval authority.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="role is not permitted"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["specialist"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','specialist role is insufficient')""",
                    (contract_id, members["specialist"][0]),
                )

        # No signed user/company context must not permit direct ledger writes.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="signed user and company context"):
            with connect() as db:
                db.execute("BEGIN")
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','missing identity context')""",
                    (contract_id, members["author"][0]),
                )

        # Even with a valid signed identity, a version creator cannot approve itself.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="creator cannot approve"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["author"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','creator self-approval')""",
                    (contract_id, members["author"][0]),
                )

        # The app-role connection has a valid signed tenant/user context, but
        # the caller cannot put a different person's email in the ledger.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="approver_id"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["legal"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'legal',?,'approved','forged actor')""",
                    (contract_id, "someone-else@example.com"),
                )

        # A manager cannot write a finance row before the legal approval exists.
        with pytest.raises(psycopg.errors.CheckViolation, match="prior legal approval"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["finance"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'finance',?,'approved','out of order')""",
                    (contract_id, members["finance"][0]),
                )

        legal = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=headers["legal"],
            json={"stage": "legal", "approver_id": members["legal"][0], "decision": "approved"},
        )
        assert legal.status_code == 200, legal.text
        # The same authenticated user cannot write a second approval stage directly.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="multiple stages"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["legal"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'finance',?,'approved','repeat approver')""",
                    (contract_id, members["legal"][0]),
                )

        finance = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=headers["finance"],
            json={"stage": "finance", "approver_id": members["finance"][0], "decision": "approved"},
        )
        assert finance.status_code == 200, finance.text

        # A manager cannot write the executive stage even after prior stages pass.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="role is not permitted"):
            with connect() as db:
                db.execute("BEGIN")
                _set_application_tenant_context(db, user_ids["manager_escalation"], company)
                db.execute(
                    """INSERT INTO public.contract_approvals(
                           contract_id,version_number,stage,approver_id,decision,comment
                       ) VALUES(?,1,'executive',?,'approved','role escalation')""",
                    (contract_id, members["manager_escalation"][0]),
                )

        executive = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=headers["executive"],
            json={"stage": "executive", "approver_id": members["executive"][0], "decision": "approved"},
        )
        assert executive.status_code == 200, executive.text
        assert executive.json()["status"] == "approved"
        with connect() as db:
            _set_application_tenant_context(db, user_ids["author"], company)
            rows = db.execute(
                """SELECT stage,decision,approver_id FROM public.contract_approvals
                   WHERE contract_id=? ORDER BY id""",
                (contract_id,),
            ).fetchall()
        assert [(row["stage"], row["decision"]) for row in rows] == [
            ("legal", "approved"), ("finance", "approved"), ("executive", "approved")
        ]
        assert len({row["approver_id"].lower() for row in rows}) == 3
