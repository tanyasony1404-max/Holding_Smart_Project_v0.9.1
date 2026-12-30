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
    from fastapi.testclient import TestClient

    from app.auth import authenticate_token, canonical_document_ocr_worker_actor
    from app.main import app

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-ocr-worker-identity-" + uuid.uuid4().hex[:8]
    suffix = uuid.uuid4().hex[:8]
    email = f"ocr-service-{suffix}@example.com"
    password = "OCR-Service-Identity-Password-2026"
    user_id = create_user_membership(
        email, "OCR Service", password, company, "document_ocr_worker"
    )
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        actor = authenticate_token(token)
        assert actor is not None
        actor["email"] = "environment-value@untrusted.invalid"
        with connect() as db:
            canonical = canonical_document_ocr_worker_actor(db, actor, company)
            assert canonical["user_id"] == user_id
            assert canonical["email"] == email
            assert canonical["token_hash"] == actor["token_hash"]
        assert create_user_membership(email, "OCR Service", password, company, "user") == user_id
        with connect() as db:
            with pytest.raises(HTTPException) as denied:
                canonical_document_ocr_worker_actor(db, actor, company)
            assert denied.value.status_code == 403

        # Revocation must be observed by a still-running worker's next operation.
        assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        with connect() as db:
            with pytest.raises(HTTPException) as revoked:
                canonical_document_ocr_worker_actor(db, actor, company)
            assert revoked.value.status_code == 401


def test_postgres_ocr_worker_identity_migration_and_acl():
    with connect() as db:
        rows = db.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        names = [row["version"] for row in rows]
        assert names[-3:] == [
            "046_document_ocr_worker_service_identity.sql",
            "047_ocr_worker_identity_resolution.sql",
            "048_contract_signature_review_identity_guard.sql",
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
