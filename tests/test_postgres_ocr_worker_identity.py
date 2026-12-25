from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from app.auth import create_user_membership
from app.database import connect, is_postgres


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL OCR identity tests require DATABASE_URL.",
)


def test_postgres_ocr_worker_uses_exclusive_active_identity_and_database_email(monkeypatch):
    from app.auth import canonical_document_ocr_worker_actor

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-ocr-worker-identity-" + uuid.uuid4().hex[:8]
    suffix = uuid.uuid4().hex[:8]
    email = f"ocr-service-{suffix}@example.com"
    password = "OCR-Service-Identity-Password-2026"
    user_id = create_user_membership(
        email, "OCR Service", password, company, "document_ocr_worker"
    )
    with connect() as db:
        actor = canonical_document_ocr_worker_actor(
            db, {"user_id": user_id, "email": "environment-value@untrusted.invalid"}, company
        )
        assert actor["user_id"] == user_id
        assert actor["email"] == email
    assert create_user_membership(email, "OCR Service", password, company, "user") == user_id
    with connect() as db:
        with pytest.raises(HTTPException) as denied:
            canonical_document_ocr_worker_actor(db, {"user_id": user_id, "email": email}, company)
        assert denied.value.status_code == 403


def test_postgres_ocr_worker_identity_migration_and_acl():
    with connect() as db:
        rows = db.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        names = [row["version"] for row in rows]
        assert names[-2:] == [
            "046_document_ocr_worker_service_identity.sql",
            "047_ocr_worker_identity_resolution.sql",
        ]
        identity = db.execute(
            """SELECT pg_get_userbyid(p.proowner) AS owner
               FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
               WHERE n.nspname='holding_private'
                 AND p.proname='current_authenticated_user_email'"""
        ).fetchone()
        assert identity["owner"] == "holding_auth_lookup"
        privileges = db.execute(
            """SELECT
                 has_table_privilege('holding_auth_lookup','public.auth_users','SELECT') AS lookup_can_select_users,
                 has_table_privilege('holding_app','public.auth_users','SELECT') AS app_can_select_users,
                 has_function_privilege('holding_app','holding_private.current_authenticated_user_email()','EXECUTE') AS app_can_resolve_worker_email,
                 EXISTS (
                   SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                   CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) acl
                   WHERE n.nspname='holding_private'
                     AND p.proname='current_authenticated_user_email'
                     AND acl.grantee=0 AND acl.privilege_type='EXECUTE'
                 ) AS public_can_resolve_worker_email"""
        ).fetchone()
        assert privileges["lookup_can_select_users"] is True
        assert privileges["app_can_select_users"] is False
        assert privileges["app_can_resolve_worker_email"] is True
        assert privileges["public_can_resolve_worker_email"] is False
