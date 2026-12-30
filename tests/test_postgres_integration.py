"""PostgreSQL-backed end-to-end smoke test (runs only in the PostgreSQL CI job)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from docx import Document
from pypdf import PdfReader
from fastapi.testclient import TestClient

from app import commercial as commercial_module
from app.auth import create_user_membership, set_authenticated_user_context
from app.database import connect, is_postgres, TransientTransactionError
from app.main import app
from scripts.pg_maintenance import create_encrypted_backup, restore_encrypted_backup


pytestmark = pytest.mark.skipif(
    not is_postgres(),
    reason="PostgreSQL integration tests require DATABASE_URL.",
)


def _set_signed_business_context(db, company_id: str, user_id: int) -> None:
    issued_at = str(int(time.time()))
    signature = hmac.new(
        os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
        f"{company_id}:{user_id}:{issued_at}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    for setting, value in (
        ("holding.company_id", company_id),
        ("holding.user_id", str(user_id)),
        ("holding.issued_at", issued_at),
        ("holding.signature", signature),
    ):
        db.execute("SELECT set_config(?, ?, true)", (setting, value))


def test_postgres_migrations_and_contract_commercial_audit_flow(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path))
    company = "pg-ci-" + uuid.uuid4().hex[:12]
    email = "manager-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Integration-Password-2026"

    with TestClient(app) as client:
        # Bootstrap applies the versioned schema before the runtime-only app starts.
        with connect() as db:
            versions = db.execute(
                "SELECT version,checksum_sha256 FROM schema_migrations ORDER BY version"
            ).fetchall()
            migration_names = [row["version"] for row in versions]
            assert migration_names[:22] == [
                "001_initial_schema.sql",
                "002_tenant_row_level_security.sql",
                "003_signed_tenant_rls_context.sql",
                "004_purchase_order_items.sql",
                "005_receipt_return_item_allocations.sql",
                "006_identity_and_session_rls.sql",
                "007_single_award_per_quotation.sql",
                "008_encrypted_contract_documents.sql",
                "009_warehouse_receiving_inventory.sql",
                "010_login_attempt_throttling.sql",
                "011_revoke_own_sessions.sql",
                "012_audit_hash_chain.sql",
                "013_contract_template_categories.sql",
                "014_contract_master_data.sql",
                "015_contract_requests.sql",
                "016_contract_request_contract_link.sql",
                "017_template_publication_governance.sql",
                "018_contract_obligations.sql",
                "019_contract_archive_state.sql",
                "020_contract_signature_evidence.sql",
                "021_contract_signature_review_gate.sql",
                "022_contract_amendments.sql",
            ]
            assert migration_names == sorted(migration_names)
            assert len(migration_names) == 48
            assert migration_names[-6:] == [
                "043_contract_document_hash_lookup.sql",
                "044_controlled_supplier_csv_import.sql",
                "045_document_extraction_provenance_queue.sql",
                "046_document_ocr_worker_service_identity.sql",
                "047_ocr_worker_identity_resolution.sql",
                "048_contract_signature_review_identity_guard.sql",
            ]
            assert "043_contract_document_hash_lookup.sql" in migration_names
            assert "044_controlled_supplier_csv_import.sql" in migration_names
            assert "045_document_extraction_provenance_queue.sql" in migration_names
            document_hash_index = db.execute(
                """SELECT to_regclass('public.ix_contract_documents_company_sha_created')
                   AS index_name"""
            ).fetchone()
            assert document_hash_index["index_name"] == "ix_contract_documents_company_sha_created"
            contract_columns = {
                row["column_name"] for row in db.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='contracts'"""
                ).fetchall()
            }
            assert {
                "contract_type", "counterparty_name", "counterparty_registration_no",
                "responsible_person", "amount_minor", "currency", "start_date",
                "end_date", "notes", "source_template_id", "source_template_version",
                "archive_status", "archived_at", "archived_by",
            }.issubset(contract_columns)

            rfq_columns = {
                row["column_name"] for row in db.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='rfqs'"""
                ).fetchall()
            }
            assert "contract_id" in rfq_columns
            rfq_contract_fk = db.execute(
                """SELECT EXISTS(
                       SELECT 1 FROM pg_constraint
                       WHERE conname='fk_rfq_company_contract'
                         AND contype='f'
                   ) AS present"""
            ).fetchone()
            assert rfq_contract_fk["present"] is True

            receipt_quality_columns = {
                row["column_name"] for row in db.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='purchase_order_receipt_items'"""
                ).fetchall()
            }
            assert {
                "quality_status", "quality_note", "quality_inspected_by", "quality_inspected_at"
            }.issubset(receipt_quality_columns)
            return_quality_trigger = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_trigger t
                       JOIN pg_class c ON c.oid=t.tgrelid
                       WHERE c.relname='purchase_order_return_items'
                         AND t.tgname='trg_validate_purchase_order_return_quality_disposition'
                         AND NOT t.tgisinternal
                   ) AS present"""
            ).fetchone()
            assert return_quality_trigger["present"] is True

            protected_tables = db.execute(
                """SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity
                   FROM pg_class c
                   JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname='public' AND c.relname IN (
                     'contracts','contract_templates','contract_versions','contract_approvals',
                     'suppliers','rfqs','rfq_invitations','quotations','purchase_orders',
                     'purchase_order_receipts','purchase_order_returns','audit_events',
                     'purchase_order_items','purchase_order_receipt_items',
                     'purchase_order_return_items','auth_users',
                     'company_memberships','auth_sessions','contract_documents','warehouses',
                     'contract_requests','contract_template_versions','contract_obligations',
                     'contract_signatures','contract_signature_reviews','stock_units',
                     'stock_items','stock_item_units','stock_transfers','stock_transfer_items',
                     'document_write_intents'
                   )
                   ORDER BY c.relname"""
            ).fetchall()
            assert len(protected_tables) == 31
            assert all(row["relrowsecurity"] and row["relforcerowsecurity"] for row in protected_tables)
            intent_columns = {
                row["column_name"] for row in db.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='public' AND table_name='contract_documents'"""
                ).fetchall()
            }
            assert "intent_id" in intent_columns
            intent_trigger = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_trigger t
                       JOIN pg_class c ON c.oid=t.tgrelid
                       WHERE c.relname='document_write_intents'
                         AND t.tgname='trg_document_write_intents_guard_update'
                         AND NOT t.tgisinternal
                   ) AS present"""
            ).fetchone()
            assert intent_trigger["present"] is True
            document_intent_trigger = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_trigger t
                       JOIN pg_class c ON c.oid=t.tgrelid
                       WHERE c.relname='contract_documents'
                         AND t.tgname='trg_contract_documents_intent_match'
                         AND NOT t.tgisinternal
                   ) AS present"""
            ).fetchone()
            assert document_intent_trigger["present"] is True
            intent_policy = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_policies
                       WHERE schemaname='public' AND tablename='document_write_intents'
                         AND policyname='tenant_scope_document_write_intents'
                   ) AS present"""
            ).fetchone()
            assert intent_policy["present"] is True
            intent_privileges = db.execute(
                """SELECT
                     has_table_privilege(current_user,'document_write_intents','SELECT') AS can_select,
                     has_table_privilege(current_user,'document_write_intents','INSERT') AS can_insert,
                     has_table_privilege(current_user,'document_write_intents','UPDATE') AS can_update,
                     has_table_privilege(current_user,'document_write_intents','DELETE') AS can_delete"""
            ).fetchone()
            assert intent_privileges["can_select"] is True
            assert intent_privileges["can_insert"] is True
            assert intent_privileges["can_update"] is True
            assert intent_privileges["can_delete"] is False
            extraction_table = db.execute(
                """SELECT c.relrowsecurity,c.relforcerowsecurity
                   FROM pg_class c
                   WHERE c.oid='public.document_extraction_jobs'::regclass"""
            ).fetchone()
            assert extraction_table["relrowsecurity"] is True
            assert extraction_table["relforcerowsecurity"] is True
            extraction_policy = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_policies
                       WHERE schemaname='public' AND tablename='document_extraction_jobs'
                         AND policyname='tenant_scope_document_extraction_jobs'
                   ) AS present"""
            ).fetchone()
            assert extraction_policy["present"] is True
            extraction_trigger = db.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM pg_trigger t
                       JOIN pg_class c ON c.oid=t.tgrelid
                       WHERE c.relname='document_extraction_jobs'
                         AND t.tgname='trg_document_extraction_job_guard'
                         AND NOT t.tgisinternal
                   ) AS present"""
            ).fetchone()
            assert extraction_trigger["present"] is True
            extraction_privileges = db.execute(
                """SELECT
                     has_table_privilege(current_user,'document_extraction_jobs','SELECT') AS can_select,
                     has_table_privilege(current_user,'document_extraction_jobs','INSERT') AS can_insert,
                     has_table_privilege(current_user,'document_extraction_jobs','UPDATE') AS can_update,
                     has_table_privilege(current_user,'document_extraction_jobs','DELETE') AS can_delete"""
            ).fetchone()
            assert extraction_privileges["can_select"] is True
            assert extraction_privileges["can_insert"] is True
            assert extraction_privileges["can_update"] is True
            assert extraction_privileges["can_delete"] is False
            throttle_privileges = db.execute(
                """SELECT
                     has_table_privilege(current_user,'auth_login_throttle','SELECT') AS can_select,
                     has_table_privilege(current_user,'auth_login_throttle','INSERT') AS can_insert,
                     has_table_privilege(current_user,'auth_login_throttle','UPDATE') AS can_update,
                     has_table_privilege(current_user,'auth_login_throttle','DELETE') AS can_delete"""
            ).fetchone()
            assert all(throttle_privileges[name] for name in (
                "can_select", "can_insert", "can_update", "can_delete"
            ))
            own_session_revoke = db.execute(
                """SELECT has_function_privilege(
                       current_user,
                       'holding_private.revoke_user_sessions(bigint,bigint)',
                       'EXECUTE'
                   ) AS can_revoke_own_sessions"""
            ).fetchone()
            assert own_session_revoke["can_revoke_own_sessions"] is True
            password_change_privileges = db.execute(
                """SELECT
                     has_function_privilege(
                       current_user,
                       'holding_private.lock_user_for_session_issue(bigint,text)',
                       'EXECUTE'
                     ) AS can_lock_account_for_login,
                     has_function_privilege(
                       current_user,
                       'holding_private.change_own_password_and_revoke_sessions(bigint,text,text,text,bigint,bigint)',
                       'EXECUTE'
                     ) AS can_change_own_password,
                     has_column_privilege(
                       current_user,'public.auth_users','password_hash','UPDATE'
                     ) AS can_update_password_hash_directly,
                     has_column_privilege(
                       'holding_auth_lookup','public.auth_users','password_hash','UPDATE'
                     ) AS lookup_role_can_update_password_hash"""
            ).fetchone()
            assert password_change_privileges["can_lock_account_for_login"] is True
            assert password_change_privileges["can_change_own_password"] is True
            assert password_change_privileges["can_update_password_hash_directly"] is False
            assert password_change_privileges["lookup_role_can_update_password_hash"] is True
            managed_session_privileges = db.execute(
                """SELECT
                     has_table_privilege(current_user,'auth_sessions','SELECT') AS can_read_sessions,
                     has_table_privilege(current_user,'auth_sessions','UPDATE') AS can_update_sessions,
                     has_function_privilege(
                       current_user,
                       'holding_private.list_company_member_sessions(text)',
                       'EXECUTE'
                     ) AS can_list_company_members,
                     has_function_privilege(
                       current_user,
                       'holding_private.revoke_company_member_sessions(text,bigint,bigint)',
                       'EXECUTE'
                     ) AS can_revoke_company_member_sessions"""
            ).fetchone()
            assert managed_session_privileges["can_read_sessions"] is False
            assert managed_session_privileges["can_update_sessions"] is False
            assert managed_session_privileges["can_list_company_members"] is True
            assert managed_session_privileges["can_revoke_company_member_sessions"] is True

            # The no-login SECURITY DEFINER owner receives only the three
            # columns required to validate assigned obligation ownership.
            assignee_lookup_privileges = db.execute(
                """SELECT
                     has_table_privilege(
                       'holding_auth_lookup','public.contract_obligations','SELECT'
                     ) AS can_read_whole_table,
                     has_column_privilege(
                       'holding_auth_lookup','public.contract_obligations','company_id','SELECT'
                     ) AS can_read_company,
                     has_column_privilege(
                       'holding_auth_lookup','public.contract_obligations','assigned_user_id','SELECT'
                     ) AS can_read_assignee,
                     has_column_privilege(
                       'holding_auth_lookup','public.contract_obligations','status','SELECT'
                     ) AS can_read_status,
                     has_column_privilege(
                       'holding_auth_lookup','public.contract_obligations','title','SELECT'
                     ) AS can_read_title"""
            ).fetchone()
            assert assignee_lookup_privileges["can_read_whole_table"] is False
            assert assignee_lookup_privileges["can_read_company"] is True
            assert assignee_lookup_privileges["can_read_assignee"] is True
            assert assignee_lookup_privileges["can_read_status"] is True
            assert assignee_lookup_privileges["can_read_title"] is False


        # The isolated provisioner can only read/create account rows; it cannot change/delete them.
        with connect(os.environ["DATABASE_PROVISIONER_URL"]) as provisioner_db:
            provisioner_role = provisioner_db.execute(
                """SELECT r.rolsuper,r.rolbypassrls,
                          has_schema_privilege(current_user,'public','CREATE') AS can_create
                   FROM pg_roles r WHERE r.rolname=current_user"""
            ).fetchone()
            assert provisioner_role["rolsuper"] is False
            assert provisioner_role["rolbypassrls"] is True
            assert provisioner_role["can_create"] is False
            provisioner_privileges = provisioner_db.execute(
                """SELECT
                     has_table_privilege(current_user,'auth_users','SELECT') AS read_users,
                     has_table_privilege(current_user,'auth_users','INSERT') AS insert_users,
                     has_table_privilege(current_user,'auth_users','UPDATE') AS update_users,
                     has_table_privilege(current_user,'auth_users','DELETE') AS delete_users,
                     has_table_privilege(current_user,'company_memberships','INSERT') AS insert_memberships,
                     has_table_privilege(current_user,'auth_sessions','SELECT') AS read_sessions"""
            ).fetchone()
            assert provisioner_privileges["read_users"] is True
            assert provisioner_privileges["insert_users"] is True
            assert provisioner_privileges["update_users"] is False
            assert provisioner_privileges["delete_users"] is False
            assert provisioner_privileges["insert_memberships"] is True
            assert provisioner_privileges["read_sessions"] is False
            sequence_access = provisioner_db.execute(
                """SELECT has_sequence_privilege(
                       current_user,'public.auth_users_id_seq','USAGE'
                   ) AS can_insert_identity"""
            ).fetchone()
            assert sequence_access["can_insert_identity"] is True

        create_user_membership(email, "PostgreSQL CI Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        request_payload = {
            "company_id": company,
            "department": "ÙØ§Ø­Ø¯ Ø¢Ø²ÙÙÙ",
            "requester_name": "Ø¯Ø±Ø®ÙØ§Ø³ØªâÚ©ÙÙØ¯Ù PostgreSQL",
            "contract_type": "service",
            "subject": "Ø¯Ø±Ø®ÙØ§Ø³Øª Ø®Ø¯ÙØ§Øª Ù¾Ø´ØªÛØ¨Ø§ÙÛ",
            "justification": "ØªØ£ÙÛÙ ÙÛØ§Ø² Ø¹ÙÙÛØ§ØªÛ",
            "proposed_counterparty_name": "Ø´Ø±Ú©Øª Ù¾ÛØ´ÙÙØ§Ø¯Û",
            "amount_minor": 950000,
            "currency": "IRR",
            "priority": "high",
            "conflict_of_interest": "not_declared",
        }
        contract_request = client.post(
            "/api/contract-requests", headers=headers, json=request_payload
        )
        assert contract_request.status_code == 201
        request_row = contract_request.json()
        assert request_row["status"] == "submitted"
        assert request_row["request_number"].startswith("CR-")
        start_review = client.post(
            f"/api/contract-requests/{request_row['id']}/start-review?company_id={company}",
            headers=headers,
        )
        assert start_review.status_code == 200
        approved_request = client.post(
            f"/api/contract-requests/{request_row['id']}/decision?company_id={company}",
            headers=headers,
            json={"decision": "approved", "comment": "Ø¨Ø±Ø±Ø³Û Ø§ÙÙÛÙ Ø§ÙØ¬Ø§Ù Ø´Ø¯"},
        )
        assert approved_request.status_code == 200
        assert approved_request.json()["status"] == "approved"
        filtered_requests = client.get(
            f"/api/contract-requests?company_id={company}&status=approved",
            headers=headers,
        )
        assert [item["id"] for item in filtered_requests.json()] == [request_row["id"]]

        template = client.post("/api/templates", headers=headers, json={
            "company_id": company,
            "code": "PG-REQUEST-TEMPLATE",
            "name": "Ø§ÙÚ¯ÙÛ Ø¯Ø±Ø®ÙØ§Ø³Øª PostgreSQL",
            "category": "Ø®Ø¯ÙØ§Øª",
            "scope": "company",
            "body": "ÙØªÙ Ø§ÙÚ¯ÙÛ ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø§ÛØ¬Ø§Ø¯Ø´Ø¯Ù Ø§Ø² Ø¯Ø±Ø®ÙØ§Ø³Øª",
        })
        assert template.status_code == 201
        template_id = template.json()["id"]
        assert client.post(
            f"/api/templates/{template_id}/submit?company_id={company}",
            headers=headers,
        ).status_code == 200
        template_approver_email = "request-template-approver-" + uuid.uuid4().hex[:10] + "@example.com"
        template_approver_password = "Request-Template-Approver-2026"
        create_user_membership(template_approver_email, "Request Template Approver",
                               template_approver_password, company, "manager")
        template_approver_login = client.post("/api/auth/login", json={
            "email": template_approver_email, "password": template_approver_password
        })
        assert template_approver_login.status_code == 200
        template_approver_headers = {"Authorization":"Bearer "+template_approver_login.json()["access_token"]}
        assert client.post(
            f"/api/templates/{template_id}/approve?company_id={company}",
            headers=template_approver_headers,
        ).status_code == 200
        template_publisher_email = "request-template-publisher-" + uuid.uuid4().hex[:10] + "@example.com"
        template_publisher_password = "Request-Template-Publisher-2026"
        create_user_membership(template_publisher_email, "Request Template Publisher",
                               template_publisher_password, company, "senior_manager")
        template_publisher_login = client.post("/api/auth/login", json={
            "email": template_publisher_email, "password": template_publisher_password
        })
        assert template_publisher_login.status_code == 200
        template_publisher_headers = {"Authorization":"Bearer "+template_publisher_login.json()["access_token"]}
        published_template = client.post(
            f"/api/templates/{template_id}/publish?company_id={company}",
            headers=template_publisher_headers,
        )
        assert published_template.status_code == 200, published_template.text
        request_conversion = client.post(
            f"/api/contract-requests/{request_row['id']}/create-contract?company_id={company}",
            headers=headers,
            json={
                "template_id": template.json()["id"],
                "contract_number": "PG-REQUEST-CONTRACT-001",
                "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø­Ø§ØµÙ Ø§Ø² Ø¯Ø±Ø®ÙØ§Ø³Øª PostgreSQL",
            },
        )
        assert request_conversion.status_code == 201
        converted_contract = request_conversion.json()["contract"]
        assert converted_contract["contract_type"] == "service"
        assert converted_contract["counterparty_name"] == "Ø´Ø±Ú©Øª Ù¾ÛØ´ÙÙØ§Ø¯Û"
        assert converted_contract["amount_minor"] == 950000
        assert request_conversion.json()["request"]["contract_id"] == converted_contract["id"]
        assert converted_contract["source_template_id"] == template_id
        assert converted_contract["source_template_version"] == 1

        # The native commercial workflow can reference the same-company contract.
        # The relationship is optional and is inherited by the awarded PO via its RFQ.
        commercial_supplier = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "PG-LINK-" + uuid.uuid4().hex[:8],
                "name": "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ù¾ÛÙÙØ¯ PostgreSQL",
            },
        )
        assert commercial_supplier.status_code == 201, commercial_supplier.text
        linked_rfq = client.post(
            "/api/commercial/rfqs",
            headers=headers,
            json={
                "company_id": company,
                "rfq_number": "PG-RFQ-LINK-" + uuid.uuid4().hex[:8],
                "title": "Ø§Ø³ØªØ¹ÙØ§Ù ÙØ±ØªØ¨Ø· Ø¨Ø§ ÙØ±Ø§Ø±Ø¯Ø§Ø¯ PostgreSQL",
                "contract_id": converted_contract["id"],
                "supplier_ids": [commercial_supplier.json()["id"]],
            },
        )
        assert linked_rfq.status_code == 201, linked_rfq.text
        assert linked_rfq.json()["contract_id"] == converted_contract["id"]
        linked_quote = client.post(
            f"/api/commercial/rfqs/{linked_rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={
                "supplier_id": commercial_supplier.json()["id"],
                "amount_minor": 125000,
                "currency": "IRR",
                "delivery_days": 5,
            },
        )
        assert linked_quote.status_code == 201, linked_quote.text
        linked_order = client.post(
            "/api/commercial/purchase-orders",
            headers=headers,
            json={
                "company_id": company,
                "po_number": "PG-PO-LINK-" + uuid.uuid4().hex[:8],
                "quotation_id": linked_quote.json()["id"],
                "award_reason": "ØªØ·Ø¨ÛÙ ÙÛØ§Ø² ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ù Ø´Ø±Ø§ÛØ· ØªØ¬Ø§Ø±Û ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù",
            },
        )
        assert linked_order.status_code == 201, linked_order.text
        assert linked_order.json()["contract_id"] == converted_contract["id"]
        linked_order_register = client.get(
            f"/api/commercial/purchase-orders?company_id={company}",
            headers=headers,
        )
        assert linked_order_register.status_code == 200
        assert any(
            item["id"] == linked_order.json()["id"]
            and item["contract_number"] == converted_contract["contract_number"]
            for item in linked_order_register.json()
        )
        contract_trace = client.get(
            f"/api/commercial/contracts/{converted_contract['id']}/procurement-trace?company_id={company}",
            headers=headers,
        )
        assert contract_trace.status_code == 200, contract_trace.text
        assert contract_trace.json()["rfq_count"] == 1
        assert contract_trace.json()["purchase_order_count"] == 1
        assert contract_trace.json()["purchase_orders"][0]["po_number"] == linked_order.json()["po_number"]
        assert contract_trace.json()["purchase_orders"][0]["supplier_name"] == "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ù¾ÛÙÙØ¯ PostgreSQL"
        wrong_company_trace = client.get(
            f"/api/commercial/contracts/{converted_contract['id']}/procurement-trace?company_id=pg-other-{uuid.uuid4().hex[:6]}",
            headers=headers,
        )
        # Authorization is evaluated before contract lookup; a non-member is denied.
        assert wrong_company_trace.status_code == 403

        # Preflight reads the exact published template snapshot under the
        # same PostgreSQL tenant/company authorization as document generation.
        preflight = client.get(
            f"/api/contracts/{converted_contract['id']}/documents/template-preflight?company_id={company}",
            headers=headers,
        )
        assert preflight.status_code == 200, preflight.text
        assert preflight.json()["can_generate"] is True
        assert preflight.json()["requiredness_assessed"] is False
        assert preflight.json()["status"] == "ready"
        expected_contract_version = preflight.json()["contract_version"]
        wrong_company_preflight = client.get(
            f"/api/contracts/{converted_contract['id']}/documents/template-preflight?company_id=pg-other-{uuid.uuid4().hex[:6]}",
            headers=headers,
        )
        assert wrong_company_preflight.status_code == 403

        # Generate a Word draft from the exact published template snapshot and
        # exercise the PostgreSQL tenant context plus encrypted document store.
        generated_docx = client.post(
            f"/api/contracts/{converted_contract['id']}/documents/generate-docx?company_id={company}&expected_current_version={expected_contract_version}",
            headers=headers,
        )
        assert generated_docx.status_code == 201, generated_docx.text
        generated_metadata = generated_docx.json()
        assert generated_metadata["media_type"] == (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert generated_metadata["version_number"] == 1
        generated_download = client.get(
            f"/api/contracts/{converted_contract['id']}/documents/{generated_metadata['id']}/download?company_id={company}",
            headers=headers,
        )
        assert generated_download.status_code == 200
        generated_word = Document(io.BytesIO(generated_download.content))
        generated_text = "\n".join(paragraph.text for paragraph in generated_word.paragraphs)
        assert "PG-REQUEST-CONTRACT-001" in generated_text
        assert "ÙØªÙ Ø§ÙÚ¯ÙÛ ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø§ÛØ¬Ø§Ø¯Ø´Ø¯Ù Ø§Ø² Ø¯Ø±Ø®ÙØ§Ø³Øª" in generated_text
        assert "Ù¾ÛØ´âÙÙÛØ³" in generated_word.sections[0].footer.paragraphs[0].text

        generated_pdf = client.post(
            f"/api/contracts/{converted_contract['id']}/documents/generate-pdf?company_id={company}&expected_current_version={expected_contract_version}",
            headers=headers,
        )
        assert generated_pdf.status_code == 201, generated_pdf.text
        generated_pdf_metadata = generated_pdf.json()
        assert generated_pdf_metadata["media_type"] == "application/pdf"
        assert generated_pdf_metadata["version_number"] == 1
        generated_pdf_download = client.get(
            f"/api/contracts/{converted_contract['id']}/documents/{generated_pdf_metadata['id']}/download?company_id={company}",
            headers=headers,
        )
        assert generated_pdf_download.status_code == 200
        assert generated_pdf_download.content.startswith(b"%PDF-")
        assert generated_pdf_metadata["sha256"] == hashlib.sha256(generated_pdf_download.content).hexdigest()
        generated_pdf_reader = PdfReader(io.BytesIO(generated_pdf_download.content))
        generated_pdf_text = "\n".join(page.extract_text() or "" for page in generated_pdf_reader.pages)
        assert "PG-REQUEST-CONTRACT-001" in generated_pdf_text
        assert "Holding Smart" in generated_pdf_text

        assert client.post(
            f"/api/contract-requests/{request_row['id']}/create-contract?company_id={company}",
            headers=headers,
            json={
                "template_id": template.json()["id"],
                "contract_number": "PG-REQUEST-CONTRACT-DUP",
                "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ ØªÚ©Ø±Ø§Ø±Û",
            },
        ).status_code == 409

        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-CONTRACT-001",
            "title": "PostgreSQL Integration Contract",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        document_bytes = b"%PDF-1.7\\nPostgreSQL CI attachment\\n"
        document_upload = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers,
            files={"file": ("agreement.pdf", document_bytes, "application/pdf")},
        )
        assert document_upload.status_code == 201
        document = document_upload.json()
        assert document["sha256"] == hashlib.sha256(document_bytes).hexdigest()
        assert document["version_number"] == 1

        exact_duplicate_preflight = client.post(
            f"/api/companies/{company}/documents/exact-duplicate-check",
            headers=headers,
            files={"file": ("duplicate-agreement.pdf", document_bytes, "application/pdf")},
        )
        assert exact_duplicate_preflight.status_code == 200, exact_duplicate_preflight.text
        duplicate_evidence = exact_duplicate_preflight.json()["duplicate_check"]
        assert duplicate_evidence["status"] == "exact_match_found"
        assert duplicate_evidence["match_type"] == "sha256"
        assert duplicate_evidence["match_count"] == 1
        assert duplicate_evidence["matches"][0]["document_id"] == document["id"]
        assert duplicate_evidence["automatic_merge"] is False

        document_list = client.get(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers,
        )
        assert document_list.status_code == 200
        assert [row["id"] for row in document_list.json()] == [document["id"]]

        batch_bytes = b"%PDF-1.7\\nPostgreSQL batch attachment\\n"
        batch_key = "postgres-candidate141-batch-key"
        batch_files = [
            ("files", ("batch-first.pdf", batch_bytes, "application/pdf")),
            ("files", ("batch-second.pdf", batch_bytes, "application/pdf")),
        ]
        batch_preflight = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id={company}&preflight_only=true",
            headers={**headers, "Idempotency-Key": batch_key},
            files=batch_files,
        )
        assert batch_preflight.status_code == 200, batch_preflight.text
        assert batch_preflight.json()["stored"] == 0
        assert batch_preflight.json()["results"][1]["batch_duplicate_of"] == 0

        batch_upload = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id={company}",
            headers={**headers, "Idempotency-Key": batch_key},
            files=batch_files,
        )
        assert batch_upload.status_code == 201, batch_upload.text
        batch_result = batch_upload.json()
        assert batch_result["created"] == 2
        assert batch_result["failed"] == 0
        batch_document_ids = [item["document"]["id"] for item in batch_result["results"]]
        assert len(set(batch_document_ids)) == 2
        assert batch_result["results"][1]["duplicate_check"]["match_count"] == 1

        batch_replay = client.post(
            f"/api/contracts/{contract_id}/documents/batch?company_id={company}",
            headers={**headers, "Idempotency-Key": batch_key},
            files=batch_files,
        )
        assert batch_replay.status_code == 200, batch_replay.text
        assert batch_replay.json()["replayed"] == 2
        assert [
            item["document"]["id"] for item in batch_replay.json()["results"]
        ] == batch_document_ids

        all_documents = client.get(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers,
        )
        assert all_documents.status_code == 200
        assert len(all_documents.json()) == 3
        assert {item["id"] for item in all_documents.json()} == {
            document["id"], *batch_document_ids
        }

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("attachments/pg-zip-first.pdf", document_bytes)
            archive.writestr("attachments/pg-zip-second.pdf", document_bytes)
        zip_archive_bytes = zip_buffer.getvalue()
        zip_key = "postgres-candidate142-zip-import-key"

        with connect() as db:
            zip_intents_before = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents WHERE company_id=?",
                (company,),
            ).fetchone()["total"]

        zip_preview = client.post(
            f"/api/contracts/{contract_id}/documents/archive-import?company_id={company}",
            headers={**headers, "Idempotency-Key": zip_key},
            files={"archive": ("postgres-documents.zip", zip_archive_bytes, "application/zip")},
        )
        assert zip_preview.status_code == 200, zip_preview.text
        zip_preview_body = zip_preview.json()
        assert zip_preview_body["preflight_only"] is True
        zip_preview_token = zip_preview_body["preview_token"]
        assert isinstance(zip_preview_token, str) and zip_preview_token
        assert zip_preview_body["stored"] == 0
        assert zip_preview_body["ready_files"] == 2
        assert zip_preview_body["results"][0]["duplicate_check"]["match_count"] == 1
        assert zip_preview_body["results"][1]["batch_duplicate_of"] == 0
        with connect() as db:
            zip_intents_after = db.execute(
                "SELECT COUNT(*) AS total FROM document_write_intents WHERE company_id=?",
                (company,),
            ).fetchone()["total"]
        assert zip_intents_after == zip_intents_before

        zip_confirmed = client.post(
            f"/api/contracts/{contract_id}/documents/archive-import?company_id={company}&confirm=true",
            headers={
                **headers,
                "Idempotency-Key": zip_key,
                "X-Document-Archive-Preview": zip_preview_token,
            },
            files={"archive": ("postgres-documents.zip", zip_archive_bytes, "application/zip")},
        )
        assert zip_confirmed.status_code == 201, zip_confirmed.text
        zip_import_body = zip_confirmed.json()
        assert zip_import_body["created"] == 2
        assert zip_import_body["failed"] == 0
        zip_document_ids = [item["document"]["id"] for item in zip_import_body["results"]]
        assert len(set(zip_document_ids)) == 2

        zip_replay = client.post(
            f"/api/contracts/{contract_id}/documents/archive-import?company_id={company}&confirm=true",
            headers={
                **headers,
                "Idempotency-Key": zip_key,
                "X-Document-Archive-Preview": zip_preview_token,
            },
            files={"archive": ("postgres-documents.zip", zip_archive_bytes, "application/zip")},
        )
        assert zip_replay.status_code == 200, zip_replay.text
        assert zip_replay.json()["replayed"] == 2
        assert [
            item["document"]["id"] for item in zip_replay.json()["results"]
        ] == zip_document_ids

        all_documents_after_zip = client.get(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers,
        )
        assert all_documents_after_zip.status_code == 200
        assert len(all_documents_after_zip.json()) == 5
        assert {item["id"] for item in all_documents_after_zip.json()} == {
            document["id"], *batch_document_ids, *zip_document_ids
        }

        encrypted_path = Path(os.environ["HOLDING_SMART_DOCUMENT_ROOT"]) / (
            document["id"][:2] + "/" + document["id"] + ".enc"
        )
        encrypted_bytes = encrypted_path.read_bytes()
        assert encrypted_bytes.startswith(b"HSDOC1")
        assert document_bytes not in encrypted_bytes

        document_download = client.get(
            f"/api/contracts/{contract_id}/documents/{document['id']}/download?company_id={company}",
            headers=headers,
        )
        assert document_download.status_code == 200
        assert document_download.content == document_bytes

        other_company = company + "-other"
        create_user_membership(
            email, "PostgreSQL CI Manager", password, other_company, "manager"
        )
        other_contract = client.post("/api/contracts", headers=headers, json={
            "company_id": other_company,
            "contract_number": "PG-CONTRACT-OTHER",
            "title": "Other tenant contract",
        })
        assert other_contract.status_code == 201

        cross_tenant_zip_preflight = client.post(
            f"/api/contracts/{other_contract.json()['id']}/documents/archive-import?company_id={other_company}",
            headers={**headers, "Idempotency-Key": "postgres-candidate142-tenant-b-zip-key"},
            files={"archive": ("other-tenant.zip", zip_archive_bytes, "application/zip")},
        )
        assert cross_tenant_zip_preflight.status_code == 200, cross_tenant_zip_preflight.text
        tenant_b_zip_item = cross_tenant_zip_preflight.json()["results"][0]
        assert tenant_b_zip_item["duplicate_check"]["status"] == "no_exact_match_found"
        assert tenant_b_zip_item["duplicate_check"]["match_count"] == 0
        assert tenant_b_zip_item["duplicate_check"]["matches"] == []
        assert cross_tenant_zip_preflight.json()["stored"] == 0

        cross_tenant_duplicate_preflight = client.post(
            f"/api/companies/{other_company}/documents/exact-duplicate-check",
            headers=headers,
            files={"file": ("other-tenant-copy.pdf", document_bytes, "application/pdf")},
        )
        assert cross_tenant_duplicate_preflight.status_code == 200, cross_tenant_duplicate_preflight.text
        other_duplicate_evidence = cross_tenant_duplicate_preflight.json()["duplicate_check"]
        assert other_duplicate_evidence["status"] == "no_exact_match_found"
        assert other_duplicate_evidence["match_count"] == 0
        assert other_duplicate_evidence["matches"] == []
        assert other_duplicate_evidence["automatic_merge"] is False

        cross_tenant_document = client.get(
            f"/api/contracts/{contract_id}/documents?company_id={other_company}",
            headers=headers,
        )
        assert cross_tenant_document.status_code == 404

        cross_tenant_requests = client.get(
            f"/api/contract-requests?company_id={other_company}",
            headers=headers,
        )
        assert cross_tenant_requests.status_code == 200
        assert cross_tenant_requests.json() == []

        # Query the base tables across the two registered tenants.
        # The runtime connection is neither superuser nor table owner and has no DDL rights.
        with connect() as db:
            role = db.execute(
                """SELECT r.rolsuper,r.rolbypassrls,
                          has_schema_privilege(current_user,'public','CREATE') AS can_create
                   FROM pg_roles r WHERE r.rolname=current_user"""
            ).fetchone()
            assert role["rolsuper"] is False
            assert role["rolbypassrls"] is False
            assert role["can_create"] is False
            owner = db.execute(
                "SELECT tableowner FROM pg_tables WHERE schemaname='public' AND tablename='contracts'"
            ).fetchone()
            assert owner["tableowner"] == "holding_migrator"

            identity_privileges = db.execute(
                """SELECT
                     has_table_privilege('holding_app','auth_users','SELECT') AS can_read_users,
                     has_table_privilege('holding_app','auth_users','INSERT') AS can_create_users,
                     has_table_privilege('holding_app','company_memberships','SELECT') AS can_read_memberships,
                     has_table_privilege('holding_app','company_memberships','INSERT') AS can_create_memberships,
                     has_table_privilege('holding_app','auth_sessions','SELECT') AS can_read_sessions,
                     has_table_privilege('holding_app','auth_sessions','INSERT') AS can_create_sessions,
                     has_table_privilege('holding_app','auth_sessions','UPDATE') AS can_update_sessions"""
            ).fetchone()
            assert identity_privileges["can_read_users"] is False
            assert identity_privileges["can_create_users"] is False
            assert identity_privileges["can_read_memberships"] is True
            assert identity_privileges["can_create_memberships"] is False
            assert identity_privileges["can_read_sessions"] is False
            assert identity_privileges["can_create_sessions"] is True
            assert identity_privileges["can_update_sessions"] is False

            with connect() as denied_db:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    denied_db.execute("SELECT password_hash FROM auth_users LIMIT 1")

            # Unscoped SQL and a forged unsigned GUC context must reveal no tenant rows.
            unscoped_rows = db.execute(
                "SELECT company_id FROM contracts"
            ).fetchall()
            assert unscoped_rows == []
            db.execute("SELECT set_config('holding.company_id', ?, true)", (company,))
            db.execute("SELECT set_config('holding.user_id', ?, true)", (str(login.json()['user']['id']),))
            db.execute("SELECT set_config('holding.issued_at', ?, true)", ("2000000000",))
            db.execute("SELECT set_config('holding.signature', ?, true)", ("invalid-signature",))
            forged_rows = db.execute("SELECT company_id FROM contracts").fetchall()
            assert forged_rows == []
            assert db.execute("SELECT user_id FROM company_memberships").fetchall() == []

            user_id = str(login.json()["user"]["id"])
            user_issued_at = str(int(time.time()))
            user_signature = hmac.new(
                os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
                f"user:{user_id}:{user_issued_at}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            for setting, value in (
                ("holding.user_id", user_id),
                ("holding.user_issued_at", user_issued_at),
                ("holding.user_signature", user_signature),
            ):
                db.execute("SELECT set_config(?, ?, true)", (setting, value))
            own_memberships = db.execute(
                "SELECT company_id FROM company_memberships ORDER BY company_id"
            ).fetchall()
            assert {row["company_id"] for row in own_memberships} == {
                company, other_company
            }

            with connect() as secret_db:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    secret_db.execute("SELECT secret FROM holding_private.rls_secrets")

            issued_at = str(int(time.time()))
            user_id = str(login.json()["user"]["id"])
            signed_message = f"{company}:{user_id}:{issued_at}".encode("utf-8")
            signature = hmac.new(
                os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
                signed_message,
                hashlib.sha256,
            ).hexdigest()
            user_issued_at = str(int(time.time()))
            user_signature = hmac.new(
                os.environ["HOLDING_RLS_SECRET"].encode("utf-8"),
                f"user:{user_id}:{user_issued_at}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            for setting, value in (
                ("holding.user_id", user_id),
                ("holding.user_issued_at", user_issued_at),
                ("holding.user_signature", user_signature),
                ("holding.company_id", company),
                ("holding.issued_at", issued_at),
                ("holding.signature", signature),
            ):
                db.execute("SELECT set_config(?, ?, true)", (setting, value))
            scoped_rows = db.execute(
                "SELECT company_id FROM contracts ORDER BY company_id"
            ).fetchall()
            assert scoped_rows
            assert {row["company_id"] for row in scoped_rows} == {company}

        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company,
            "supplier_code": "PG-SUP-001",
            "name": "PostgreSQL Integration Supplier",
        })
        assert supplier.status_code == 201
        supplier_id = supplier.json()["id"]

        rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "PG-RFQ-001",
            "title": "PostgreSQL Integration RFQ",
            "response_due_date": date.today().isoformat(),
            "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201
        assert rfq.json()["response_due_date"] == date.today().isoformat()
        assert rfq.json()["deadline_state"] == "due_today"
        assert rfq.json()["accepts_quotations"] is True

        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={
                "supplier_id": supplier_id,
                "amount_minor": 125000,
                "currency": "IRR",
                "delivery_days": 5,
                "notes": "CI quotation",
            },
        )
        assert quotation.status_code == 201

        comparison = client.get(
            f"/api/commercial/rfqs/{rfq.json()['id']}/comparison?company_id={company}",
            headers=headers,
        )
        assert comparison.status_code == 200
        assert comparison.json()["quotations"][0]["supplier_name"] == "PostgreSQL Integration Supplier"
        assert comparison.json()["quotations"][0]["amount_minor"] == 125000

        purchase_order_payload = {
            "company_id": company,
            "po_number": "PG-PO-001",
            "quotation_id": quotation.json()["id"],
            "award_reason": "ØªØ·Ø¨ÛÙ ÙØ´Ø®ØµØ§Øª ÙÙÛ Ù Ø²ÙØ§Ù ØªØ­ÙÛÙ ÙÙØ±Ø¯ÙÛØ§Ø² Ø³Ø§Ø²ÙØ§Ù",
        }
        purchase_order_headers = {
            **headers,
            "Idempotency-Key": "postgres-purchase-order-" + uuid.uuid4().hex,
        }
        purchase_order_barrier = Barrier(2)

        def post_purchase_order_idempotently():
            purchase_order_barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/purchase-orders",
                headers=purchase_order_headers,
                json=purchase_order_payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            purchase_order_futures = [
                executor.submit(post_purchase_order_idempotently),
                executor.submit(post_purchase_order_idempotently),
            ]
            purchase_order_responses = [
                future.result(timeout=30) for future in purchase_order_futures
            ]

        assert [response.status_code for response in purchase_order_responses] == [201, 201], [
            (response.status_code, response.text) for response in purchase_order_responses
        ]
        assert purchase_order_responses[0].json() == purchase_order_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in purchase_order_responses
        ) == 1
        award_decision = client.get(
            f"/api/commercial/rfqs/{rfq.json()['id']}/award-decision?company_id={company}",
            headers=headers,
        )
        assert award_decision.status_code == 200, award_decision.text
        assert award_decision.json()["quotation_id"] == quotation.json()["id"]
        assert award_decision.json()["award_reason"] == purchase_order_payload["award_reason"]
        cross_company_decision = client.get(
            f"/api/commercial/rfqs/{rfq.json()['id']}/award-decision?company_id=another-company",
            headers=headers,
        )
        assert cross_company_decision.status_code == 403
        with connect() as db:
            _set_signed_business_context(db, company, user_id)
            rows = db.execute(
                "SELECT id FROM rfq_award_decisions WHERE company_id=? AND rfq_id=?",
                (company, rfq.json()["id"]),
            ).fetchall()
            assert len(rows) == 1
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute(
                    "UPDATE rfq_award_decisions SET award_reason='unauthorized change' WHERE id=?",
                    (rows[0]["id"],),
                )
        purchase_order = purchase_order_responses[0]
        order_id = purchase_order.json()["id"]
        mismatch_purchase_order = client.post(
            "/api/commercial/purchase-orders",
            headers=purchase_order_headers,
            json={**purchase_order_payload, "po_number": "PG-PO-MISMATCH"},
        )
        assert mismatch_purchase_order.status_code == 409, mismatch_purchase_order.text
        order_register = client.get(
            "/api/commercial/purchase-orders?company_id=" + company,
            headers=headers,
        )
        assert order_register.status_code == 200, order_register.text
        assert sum(
            row["po_number"] == purchase_order_payload["po_number"]
            for row in order_register.json()
        ) == 1

        warehouse = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "PG-MAIN",
            "name": "PostgreSQL Main Warehouse", "is_default": True,
        })
        assert warehouse.status_code == 201
        warehouse_id = warehouse.json()["id"]

        rfq_register = client.get(
            "/api/commercial/rfqs?company_id=" + company,
            headers=headers,
        )
        assert rfq_register.status_code == 200
        assert next(row for row in rfq_register.json() if row["id"] == rfq.json()["id"])["status"] == "awarded"

        duplicate_award = client.post(
            "/api/commercial/purchase-orders",
            headers=headers,
            json={
                "company_id": company,
                "po_number": "PG-PO-DUPLICATE",
                "quotation_id": quotation.json()["id"],
                "award_reason": "Ø¢Ø²ÙÙÙ Ø¬ÙÙÚ¯ÛØ±Û Ø§Ø² Ø§ÙØªØ®Ø§Ø¨ Ø¯ÙÙ Ø¨Ø±Ø§Û Ø§Ø³ØªØ¹ÙØ§Ù Ø¨Ø±ÙØ¯ÙâØ´Ø¯Ù",
            },
        )
        assert duplicate_award.status_code == 409

        item = client.post(
            f"/api/commercial/purchase-orders/{order_id}/items",
            headers=headers,
            json={
                "company_id": company,
                "item_number": "PG-ITEM-001",
                "description": "Integration item",
                "quantity_milli": 1000,
                "unit": "each",
                "unit_price_minor": 125000,
            },
        )
        assert item.status_code == 201
        assert item.json()["line_total_minor"] == 125000

        items = client.get(
            f"/api/commercial/purchase-orders/{order_id}/items?company_id={company}",
            headers=headers,
        )
        assert items.status_code == 200
        assert items.json()["items_total_minor"] == 125000

        issue_url = f"/api/commercial/purchase-orders/{order_id}/issue?company_id={company}"
        issue_headers = {
            **headers,
            "Idempotency-Key": "postgres-purchase-order-issue-" + uuid.uuid4().hex,
        }
        issue_barrier = Barrier(2)

        def post_purchase_order_issue_idempotently():
            issue_barrier.wait(timeout=10)
            return client.post(issue_url, headers=issue_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            issue_futures = [
                executor.submit(post_purchase_order_issue_idempotently),
                executor.submit(post_purchase_order_issue_idempotently),
            ]
            issue_responses = [future.result(timeout=30) for future in issue_futures]

        assert [response.status_code for response in issue_responses] == [200, 200], [
            (response.status_code, response.text) for response in issue_responses
        ]
        assert issue_responses[0].json() == issue_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in issue_responses
        ) == 1
        issued = issue_responses[0]

        receipt = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts",
            headers=headers,
            json={
                "company_id": company,
                "receipt_number": "PG-GRN-001",
                "warehouse_id": warehouse_id,
                "amount_minor": 125000,
                "notes": "Full delivery",
                "items": [{"order_item_id": item.json()["id"], "quantity_milli": 1000}],
            },
        )
        assert receipt.status_code == 201
        assert receipt.json()["order_status"] == "received"
        quality_item_id = receipt.json()["items"][0]["id"]
        quarantined = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt.json()['receipt']['id']}/items/{quality_item_id}/quality",
            headers=headers,
            json={"company_id": company, "quality_status": "quarantined", "note": "PG inspection hold"},
        )
        assert quarantined.status_code == 200, quarantined.text
        blocked_quarantined_return = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=headers,
            json={
                "company_id": company,
                "return_number": "PG-RET-QUARANTINED",
                "amount_minor": 5000,
                "reason": "Return attempted before disposition release",
                "items": [{"receipt_item_id": receipt.json()["items"][0]["id"], "quantity_milli": 40}],
            },
        )
        assert blocked_quarantined_return.status_code == 409
        quarantined_inventory = client.get(
            "/api/commercial/inventory?company_id=" + company, headers=headers
        )
        assert quarantined_inventory.json()[0]["on_hand_quantity_milli"] == 0
        assert quarantined_inventory.json()[0]["quarantined_quantity_milli"] == 1000
        accepted = client.patch(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt.json()['receipt']['id']}/items/{quality_item_id}/quality",
            headers=headers,
            json={"company_id": company, "quality_status": "accepted", "note": "PG inspection released"},
        )
        assert accepted.status_code == 200, accepted.text

        returned = client.post(
            f"/api/commercial/purchase-orders/{order_id}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=headers,
            json={
                "company_id": company,
                "return_number": "PG-RET-001",
                "amount_minor": 5000,
                "reason": "Damaged item",
                "items": [{
                    "receipt_item_id": receipt.json()["items"][0]["id"],
                    "quantity_milli": 40,
                }],
            },
        )
        assert returned.status_code == 201
        assert returned.json()["remaining_returnable_minor"] == 120000
        assert returned.json()["items"][0]["quantity_milli"] == 40

        receipt_register = client.get(
            f"/api/commercial/purchase-orders/{order_id}/receipts?company_id={company}",
            headers=headers,
        )
        assert receipt_register.status_code == 200
        listed_receipt_item = receipt_register.json()[0]["items"][0]
        assert listed_receipt_item["returned_quantity_milli"] == 40
        assert listed_receipt_item["remaining_returnable_quantity_milli"] == 960

        inventory = client.get("/api/commercial/inventory?company_id=" + company, headers=headers)
        assert inventory.status_code == 200
        assert inventory.json()[0]["warehouse_id"] == warehouse_id
        assert inventory.json()[0]["received_quantity_milli"] == 1000
        assert inventory.json()[0]["returned_quantity_milli"] == 40
        assert inventory.json()[0]["on_hand_quantity_milli"] == 960

        # Database triggers must reject over-delivery even when the API is bypassed.
        with pytest.raises(psycopg.errors.CheckViolation, match="received quantity exceeds ordered quantity"):
            with connect() as invalid_db:
                _set_signed_business_context(
                    invalid_db, company, login.json()["user"]["id"]
                )
                extra_receipt = invalid_db.execute(
                    """INSERT INTO purchase_order_receipts(
                           order_id,warehouse_id,receipt_number,amount_minor,notes
                       ) VALUES(?,?,?,?,?) RETURNING id""",
                    (order_id, warehouse_id, "PG-GRN-BYPASS", 125, "trigger bypass test"),
                ).fetchone()
                invalid_db.execute(
                    """INSERT INTO purchase_order_receipt_items(
                           order_id,receipt_id,order_item_id,quantity_milli,amount_minor
                       ) VALUES(?,?,?,?,?)""",
                    (order_id, extra_receipt["id"], item.json()["id"], 1, 125),
                )

        # Database triggers must reject over-returning a receipt item without API validation.
        with pytest.raises(psycopg.errors.CheckViolation, match="returned quantity exceeds received quantity"):
            with connect() as invalid_db:
                _set_signed_business_context(
                    invalid_db, company, login.json()["user"]["id"]
                )
                extra_return = invalid_db.execute(
                    """INSERT INTO purchase_order_returns(
                           order_id,receipt_id,return_number,amount_minor,reason
                       ) VALUES(?,?,?,?,?) RETURNING id""",
                    (
                        order_id, receipt.json()["receipt"]["id"],
                        "PG-RET-BYPASS", 120125, "trigger bypass test",
                    ),
                ).fetchone()
                invalid_db.execute(
                    """INSERT INTO purchase_order_return_items(
                           order_id,return_id,receipt_item_id,quantity_milli,amount_minor
                       ) VALUES(?,?,?,?,?)""",
                    (
                        order_id, extra_return["id"], receipt.json()["items"][0]["id"],
                        961, 120125,
                    ),
                )

        # No signed tenant context means child allocation tables reveal no records.
        with connect() as db:
            assert db.execute(
                "SELECT id FROM warehouses WHERE company_id=?",
                (company,),
            ).fetchall() == []
            assert db.execute(
                "SELECT id FROM purchase_order_receipt_items WHERE order_id=?",
                (order_id,),
            ).fetchall() == []
            assert db.execute(
                "SELECT id FROM purchase_order_return_items WHERE order_id=?",
                (order_id,),
            ).fetchall() == []

        audit = client.get("/api/audit?company_id=" + company, headers=headers)
        assert audit.status_code == 200
        actions = {event["action"] for event in audit.json()}
        assert {
            "contract.created",
            "supplier.created",
            "rfq.created",
            "quotation.submitted",
            "purchase_order.created",
            "purchase_order.issued",
            "purchase_order.receipt_recorded",
            "purchase_order.return_recorded",
        }.issubset(actions)
        audit_actors = {event["actor_id"] for event in audit.json()}
        assert email in audit_actors
        assert template_approver_email in audit_actors
        assert template_publisher_email in audit_actors
        assert audit_actors.issubset({email, template_approver_email, template_publisher_email})
        assert all(len(event["event_hash"]) == 64 for event in audit.json())
        integrity = client.get(
            "/api/audit/integrity?company_id=" + company, headers=headers
        )
        assert integrity.status_code == 200
        assert integrity.json()["valid"] is False
        assert integrity.json()["chain_valid"] is True
        assert integrity.json()["coverage"] == "complete"
        assert integrity.json()["anchored"] is False
        assert integrity.json()["anchor_valid"] is None
        assert integrity.json()["unverified_events"] == 0
        assert integrity.json()["verified_events"] >= 8
        anchored = client.get(
            "/api/audit/integrity",
            params={
                "company_id": company,
                "anchor_event_id": integrity.json()["chain_head_event_id"],
                "anchor_hash": integrity.json()["chain_head"],
            },
            headers=headers,
        )
        assert anchored.status_code == 200
        assert anchored.json()["valid"] is True
        assert anchored.json()["anchor_valid"] is True
        assert anchored.json()["anchored"] is True

        # Database trigger must reject UPDATE even when a caller bypasses the API.
        event_id = audit.json()[0]["id"]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connect() as db:
                db.execute(
                    "UPDATE audit_events SET action=? WHERE id=?",
                    ("tampered", event_id),
                )

        # A tenant cannot read another tenant's audit feed.
        assert client.get(
            "/api/audit?company_id=unrelated-company", headers=headers
        ).status_code == 403


def test_postgres_official_template_creation_and_contract_generation(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-approval-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    accounts = {
        "author": ("author-" + suffix + "@example.com", "Author-Password-Strong-2026", "manager"),
        "legal": ("legal-" + suffix + "@example.com", "Legal-Password-Strong-2026", "manager"),
        "finance": ("finance-" + suffix + "@example.com", "Finance-Password-Strong-2026", "manager"),
        "executive": ("executive-" + suffix + "@example.com", "Executive-Password-Strong-2026", "senior_manager"),
    }

    with TestClient(app) as client:
        tokens = {}
        user_ids = {}
        for role, (email, password, membership_role) in accounts.items():
            create_user_membership(email, role.title(), password, company, membership_role)
            response = client.post("/api/auth/login", json={
                "email": email,
                "password": password,
            })
            assert response.status_code == 200
            tokens[role] = {"Authorization": "Bearer " + response.json()["access_token"]}

        author_email = accounts["author"][0]
        template = client.post("/api/templates", headers=tokens["author"], json={
            "company_id": company,
            "code": "PG-TEMPLATE-001",
            "name": "Ø§ÙÚ¯ÙÛ Ø¢Ø²ÙÙÙ PostgreSQL",
            "body": "ÙØªÙ ÙØ¨ÙØ§Û ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¢Ø²ÙÙÙ",
            "is_official": True,
        })
        assert template.status_code == 201

        contract = client.post(
            f"/api/templates/{template.json()['id']}/contracts",
            headers=tokens["author"],
            json={
                "company_id": company,
                "contract_number": "PG-FROM-TEMPLATE-001",
                "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø³Ø§Ø®ØªÙâØ´Ø¯Ù Ø§Ø² Ø§ÙÚ¯Ù",
                "created_by": "forged-caller-value",
            },
        )
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=tokens["author"],
        )
        assert versions.status_code == 200
        assert versions.json()[0]["created_by"] == author_email

        assert client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}", headers=tokens["author"]
        ).status_code == 200

        self_approval = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["author"],
            json={"stage": "legal", "approver_id": "forged", "decision": "approved"},
        )
        assert self_approval.status_code == 403

        legal = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["legal"],
            json={"stage": "legal", "approver_id": "forged", "decision": "approved"},
        )
        assert legal.status_code == 200

        same_user_finance = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["legal"],
            json={"stage": "finance", "approver_id": "forged", "decision": "approved"},
        )
        assert same_user_finance.status_code == 409

        finance = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["finance"],
            json={"stage": "finance", "approver_id": "forged", "decision": "approved"},
        )
        assert finance.status_code == 200

        executive = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["executive"],
            json={"stage": "executive", "approver_id": "forged", "decision": "approved"},
        )
        assert executive.status_code == 200
        assert executive.json()["status"] == "approved"

        approval_rows = client.get(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["author"],
        )
        assert [row["approver_id"] for row in approval_rows.json()] == [
            accounts["legal"][0],
            accounts["finance"][0],
            accounts["executive"][0],
        ]



def test_postgres_login_throttle_persists_only_hmac_identifiers(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-throttle-" + uuid.uuid4().hex[:12]
    email = "throttle-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Throttle-Password-2026"

    with TestClient(app) as client:
        create_user_membership(email, "Throttle Integration User", password, company, "user")
        account_failures = []
        for attempt in range(5):
            response = client.post("/api/auth/login", json={
                "email": email,
                "password": f"Wrong-Postgres-Password-{attempt}-2026",
            })
            account_failures.append(response)
            assert response.status_code == 401
            assert "Retry-After" not in response.headers

        blocked = client.post("/api/auth/login", json={
            "email": email, "password": password
        })
        assert blocked.status_code == 401
        assert "Retry-After" not in blocked.headers

        unknown_failures = []
        for attempt in range(5):
            response = client.post("/api/auth/login", json={
                "email": "not-registered-pg@example.com",
                "password": f"Wrong-Unknown-Postgres-{attempt}-2026",
            })
            unknown_failures.append(response)
            assert response.status_code == 401
            assert "Retry-After" not in response.headers
        assert account_failures[-1].json()["detail"] == unknown_failures[-1].json()["detail"]
        assert blocked.json()["detail"] == unknown_failures[-1].json()["detail"]

        # Ten account-scoped failures above also count toward the shared IP bucket.
        # Nine more reach 19; only the 20th IP failure should expose HTTP 429.
        for attempt in range(9):
            response = client.post("/api/auth/login", json={
                "email": f"ip-bucket-pg-{attempt}@example.com",
                "password": "Wrong-IP-Postgres-Password-2026",
            })
            assert response.status_code == 401
            assert "Retry-After" not in response.headers

        ip_limited = client.post("/api/auth/login", json={
            "email": "ip-bucket-pg-final@example.com",
            "password": "Wrong-IP-Postgres-Password-2026",
        })
        assert ip_limited.status_code == 429
        assert int(ip_limited.headers["Retry-After"]) > 0

    with connect() as db:
        records = db.execute(
            "SELECT key_hash,failed_attempts,locked_until FROM auth_login_throttle"
        ).fetchall()
    assert records
    assert all(len(row["key_hash"]) == 64 for row in records)
    assert all(email not in row["key_hash"] for row in records)




def test_postgres_encrypted_backup_restore_preserves_security_owners(monkeypatch, tmp_path):
    admin_url = os.environ["DATABASE_ADMIN_URL"]
    target_database = "holding_restore_" + uuid.uuid4().hex[:12]
    parsed = urlsplit(admin_url)
    target_url = urlunsplit((
        parsed.scheme,
        parsed.netloc,
        "/" + target_database,
        parsed.query,
        parsed.fragment,
    ))
    monkeypatch.setenv(
        "HOLDING_BACKUP_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    source_backup = tmp_path / "source-database.pgdump.enc"
    safety_backup = tmp_path / "target-before-restore.pgdump.enc"

    with psycopg.connect(admin_url, autocommit=True) as db:
        db.execute(
            psycopg.sql.SQL("CREATE DATABASE {}").format(
                psycopg.sql.Identifier(target_database)
            )
        )

    try:
        create_encrypted_backup(admin_url, source_backup)
        assert source_backup.is_file()
        assert source_backup.stat().st_mode & 0o777 == 0o600
        assert source_backup.read_bytes()[:5] != b"PGDMP"

        with pytest.raises(ValueError, match="confirm-overwrite"):
            restore_encrypted_backup(
                source_backup,
                target_url,
                safety_backup,
                confirm_overwrite=False,
            )

        _, created_safety_backup = restore_encrypted_backup(
            source_backup,
            target_url,
            safety_backup,
            confirm_overwrite=True,
        )
        assert created_safety_backup == safety_backup
        assert safety_backup.is_file()

        with psycopg.connect(target_url, row_factory=psycopg.rows.dict_row) as restored:
            versions = restored.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
            restored_migration_names = [row["version"] for row in versions]
            assert restored_migration_names == sorted(restored_migration_names)
            assert len(restored_migration_names) == 48
            expected_restored_migration_suffix = [
                "032_contract_archive_approval_gate.sql",
                "033_api_idempotency_records.sql",
                "034_self_service_password_change.sql",
                "035_contract_approval_history_append_only.sql",
                "036_durable_document_write_intents.sql",
                "037_document_reconciler_service_identity.sql",
                "038_document_retention_review_controls.sql",
                "039_rfq_award_decision_ledger.sql",
                "040_contract_version_metadata_snapshot.sql",
                "041_contract_archive_all_approval_stages.sql",
                "042_contract_approval_insert_identity_guard.sql",
                "043_contract_document_hash_lookup.sql",
                "044_controlled_supplier_csv_import.sql",
                "045_document_extraction_provenance_queue.sql",
                "046_document_ocr_worker_service_identity.sql",
                "047_ocr_worker_identity_resolution.sql",
                "048_contract_signature_review_identity_guard.sql",
            ]
            assert restored_migration_names[-len(expected_restored_migration_suffix):] == expected_restored_migration_suffix
            assert restored_migration_names[:22][-8:] == [
                "015_contract_requests.sql",
                "016_contract_request_contract_link.sql",
                "017_template_publication_governance.sql",
                "018_contract_obligations.sql",
                "019_contract_archive_state.sql",
                "020_contract_signature_evidence.sql",
                "021_contract_signature_review_gate.sql",
                "022_contract_amendments.sql",
            ]

            function_owner = restored.execute(
                """SELECT pg_get_userbyid(p.proowner) AS owner
                   FROM pg_proc p
                   JOIN pg_namespace n ON n.oid=p.pronamespace
                   WHERE n.nspname='holding_private'
                     AND p.proname='revoke_user_sessions'"""
            ).fetchone()
            assert function_owner["owner"] == "holding_auth_lookup"

            password_function_owners = restored.execute(
                """SELECT p.proname,pg_get_userbyid(p.proowner) AS owner
                   FROM pg_proc p
                   JOIN pg_namespace n ON n.oid=p.pronamespace
                   WHERE n.nspname='holding_private'
                     AND p.proname IN (
                       'lock_user_for_session_issue',
                       'change_own_password_and_revoke_sessions'
                     )
                   ORDER BY p.proname"""
            ).fetchall()
            assert {
                row["proname"]: row["owner"] for row in password_function_owners
            } == {
                "change_own_password_and_revoke_sessions": "holding_auth_lookup",
                "lock_user_for_session_issue": "holding_auth_lookup",
            }
            restored_password_privileges = restored.execute(
                """SELECT
                     has_function_privilege(
                       'holding_app',
                       'holding_private.lock_user_for_session_issue(bigint,text)',
                       'EXECUTE'
                     ) AS can_lock_account,
                     has_function_privilege(
                       'holding_app',
                       'holding_private.change_own_password_and_revoke_sessions(bigint,text,text,text,bigint,bigint)',
                       'EXECUTE'
                     ) AS can_change_password,
                     has_column_privilege(
                       'holding_app','public.auth_users','password_hash','UPDATE'
                     ) AS app_can_update_hash,
                     has_column_privilege(
                       'holding_auth_lookup','public.auth_users','password_hash','UPDATE'
                     ) AS lookup_can_update_hash"""
            ).fetchone()
            assert restored_password_privileges["can_lock_account"] is True
            assert restored_password_privileges["can_change_password"] is True
            assert restored_password_privileges["app_can_update_hash"] is False
            assert restored_password_privileges["lookup_can_update_hash"] is True

            session_rls = restored.execute(
                """SELECT relrowsecurity,relforcerowsecurity
                   FROM pg_class WHERE oid='public.auth_sessions'::regclass"""
            ).fetchone()
            assert session_rls["relrowsecurity"] is True
            assert session_rls["relforcerowsecurity"] is True

            can_revoke = restored.execute(
                """SELECT has_function_privilege(
                       'holding_app',
                       'holding_private.revoke_user_sessions(bigint,bigint)',
                       'EXECUTE'
                   ) AS allowed"""
            ).fetchone()
            assert can_revoke["allowed"] is True
    finally:
        with psycopg.connect(admin_url, autocommit=True) as db:
            db.execute(
                psycopg.sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    psycopg.sql.Identifier(target_database)
                )
            )

def test_postgres_account_can_revoke_own_sessions_only(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    # Keep this integration scenario isolated from the earlier IP-lockout test.
    with connect() as db:
        db.execute("DELETE FROM auth_login_throttle")
    company_a = "pg-session-a-" + uuid.uuid4().hex[:8]
    company_b = "pg-session-b-" + uuid.uuid4().hex[:8]
    other_company = "pg-session-other-" + uuid.uuid4().hex[:8]
    email = "session-owner-" + uuid.uuid4().hex[:8] + "@example.com"
    other_email = "session-other-" + uuid.uuid4().hex[:8] + "@example.com"
    password = "Postgres-Session-Owner-Password-2026"
    other_password = "Postgres-Session-Other-Password-2026"

    with TestClient(app) as client:
        user_id = create_user_membership(email, "Session Owner", password, company_a, "user")
        assert create_user_membership(
            email, "Session Owner", password, company_b, "specialist"
        ) == user_id
        other_user_id = create_user_membership(
            other_email, "Other User", other_password, other_company, "user"
        )

        owner_token_a = client.post("/api/auth/login", json={
            "email": email, "password": password
        }).json()["access_token"]
        owner_token_b = client.post("/api/auth/login", json={
            "email": email, "password": password
        }).json()["access_token"]
        other_token = client.post("/api/auth/login", json={
            "email": other_email, "password": other_password
        }).json()["access_token"]

        owner_headers = {"Authorization": f"Bearer {owner_token_a}"}
        owner_second_headers = {"Authorization": f"Bearer {owner_token_b}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}

        # The signed user context cannot be used to revoke a different user's sessions.
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connect() as db:
                set_authenticated_user_context(db, user_id)
                db.execute(
                    "SELECT holding_private.revoke_user_sessions(?,?)",
                    (other_user_id, int(time.time())),
                )
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200

        response = client.post("/api/auth/logout-all", headers=owner_headers)
        assert response.status_code == 200
        assert response.json()["revoked_sessions"] == 2
        assert client.get("/api/auth/me", headers=owner_headers).status_code == 401
        assert client.get("/api/auth/me", headers=owner_second_headers).status_code == 401
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200


def test_postgres_template_versioned_approval_and_distinct_approvers(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-approval-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    accounts = {
        "author": ("author-" + suffix + "@example.com", "Author-Password-Strong-2026", "manager"),
        "legal": ("legal-" + suffix + "@example.com", "Legal-Password-Strong-2026", "manager"),
        "finance": ("finance-" + suffix + "@example.com", "Finance-Password-Strong-2026", "manager"),
        "executive": ("executive-" + suffix + "@example.com", "Executive-Password-Strong-2026", "senior_manager"),
    }

    with TestClient(app) as client:
        tokens = {}
        for role, (email, password, membership_role) in accounts.items():
            create_user_membership(email, role.title(), password, company, membership_role)
            response = client.post("/api/auth/login", json={
                "email": email,
                "password": password,
            })
            assert response.status_code == 200
            tokens[role] = {"Authorization": "Bearer " + response.json()["access_token"]}

        author_email = accounts["author"][0]
        template = client.post("/api/templates", headers=tokens["author"], json={
            "company_id": company,
            "code": "PG-TEMPLATE-001",
            "name": "Ø§ÙÚ¯ÙÛ Ø¢Ø²ÙÙÙ PostgreSQL",
            "body": "ÙØªÙ ÙØ¨ÙØ§Û ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¢Ø²ÙÙÙ",
            "scope": "company",
        })
        assert template.status_code == 201
        assert client.post(
            f"/api/templates/{template.json()['id']}/submit?company_id={company}",
            headers=tokens["author"],
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template.json()['id']}/approve?company_id={company}",
            headers=tokens["legal"],
        ).status_code == 200
        assert client.post(
            f"/api/templates/{template.json()['id']}/publish?company_id={company}",
            headers=tokens["executive"],
        ).status_code == 200

        contract = client.post(
            f"/api/templates/{template.json()['id']}/contracts",
            headers=tokens["author"],
            json={
                "company_id": company,
                "contract_number": "PG-FROM-TEMPLATE-001",
                "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø³Ø§Ø®ØªÙâØ´Ø¯Ù Ø§Ø² Ø§ÙÚ¯Ù",
                "created_by": "forged-caller-value",
            },
        )
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=tokens["author"],
        )
        assert versions.status_code == 200
        assert versions.json()[0]["created_by"] == author_email

        assert client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}", headers=tokens["author"]
        ).status_code == 200

        self_approval = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["author"],
            json={"stage": "legal", "approver_id": "forged", "decision": "approved"},
        )
        assert self_approval.status_code == 403

        legal = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["legal"],
            json={"stage": "legal", "approver_id": "forged", "decision": "approved"},
        )
        assert legal.status_code == 200

        same_user_finance = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["legal"],
            json={"stage": "finance", "approver_id": "forged", "decision": "approved"},
        )
        assert same_user_finance.status_code == 409

        finance = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["finance"],
            json={"stage": "finance", "approver_id": "forged", "decision": "approved"},
        )
        assert finance.status_code == 200

        executive = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["executive"],
            json={"stage": "executive", "approver_id": "forged", "decision": "approved"},
        )
        assert executive.status_code == 200
        assert executive.json()["status"] == "approved"

        approval_rows = client.get(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=tokens["author"],
        )
        assert [row["approver_id"] for row in approval_rows.json()] == [
            accounts["legal"][0],
            accounts["finance"][0],
            accounts["executive"][0],
        ]






def test_postgres_contract_obligations_due_dates_and_tenant_isolation(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-obligation-" + uuid.uuid4().hex[:12]
    other_company = "pg-obligation-other-" + uuid.uuid4().hex[:10]
    email = "obligation-owner-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Obligation-Owner-Password-2026"

    create_user_membership(email, "Obligation Owner", password, company, "specialist")
    create_user_membership(email, "Obligation Owner", password, other_company, "specialist")

    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "OBL-POSTGRES-001",
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¯Ø§Ø±Ø§Û ØªØ¹ÙØ¯",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        due_date = date.today() + timedelta(days=10)
        reminder_date = date.today() + timedelta(days=5)
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=headers,
            json={
                "title": "ØªØ­ÙÛÙ Ú¯Ø²Ø§Ø±Ø´ Ø¯ÙØ±ÙâØ§Û",
                "obligation_type": "report",
                "description": "Ø§Ø±Ø³Ø§Ù Ú¯Ø²Ø§Ø±Ø´ Ø¹ÙÙÚ©Ø±Ø¯ Ø¯ÙØ±Ù Ø§ÙÙ",
                "responsible_person": "ÙØ³Ø¦ÙÙ ÙØ±Ø§Ø±Ø¯Ø§Ø¯",
                "due_date": due_date.isoformat(),
                "reminder_date": reminder_date.isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation = created.json()
        assert obligation["contract_id"] == contract_id
        assert obligation["company_id"] == company
        assert obligation["status"] == "open"
        assert obligation["due_state"] == "upcoming"
        assert obligation["days_to_due"] == 10

        company_register = client.get(
            f"/api/contract-obligations?company_id={company}&q=OBL-POSTGRES-001",
            headers=headers,
        )
        assert company_register.status_code == 200
        assert [row["id"] for row in company_register.json()] == [obligation["id"]]

        typed_date_filter = client.get(
            f"/api/contract-obligations?company_id={company}"
            f"&due_from={due_date.isoformat()}&due_to={due_date.isoformat()}&limit=1&offset=0",
            headers=headers,
        )
        assert typed_date_filter.status_code == 200, typed_date_filter.text
        assert typed_date_filter.headers["x-total-count"] == "1"
        assert typed_date_filter.headers["x-page-limit"] == "1"
        assert typed_date_filter.headers["x-page-offset"] == "0"
        assert typed_date_filter.headers["x-has-more"] == "false"
        assert [row["id"] for row in typed_date_filter.json()] == [obligation["id"]]

        other_register = client.get(
            f"/api/contract-obligations?company_id={other_company}",
            headers=headers,
        )
        assert other_register.status_code == 200
        assert other_register.json() == []

        wrong_company = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={other_company}",
            headers=headers,
            json={
                "title": "ØªØ¹ÙØ¯ ØºÛØ±ÙØ¬Ø§Ø² Ø¨ÛÙâØ´Ø±Ú©ØªÛ",
                "due_date": due_date.isoformat(),
            },
        )
        assert wrong_company.status_code == 404

        in_progress = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation['id']}/transition"
            f"?company_id={company}&target=in_progress",
            headers=headers,
            json={},
        )
        assert in_progress.status_code == 200
        assert in_progress.json()["status"] == "in_progress"

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation['id']}/transition"
            f"?company_id={company}&target=completed",
            headers=headers,
            json={"resolution_note": "Ú¯Ø²Ø§Ø±Ø´ Ø¯Ø±ÛØ§ÙØª Ù Ø¨Ø±Ø±Ø³Û Ø´Ø¯"},
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["due_state"] == "resolved"
        assert completed.json()["resolution_note"] == "Ú¯Ø²Ø§Ø±Ø´ Ø¯Ø±ÛØ§ÙØª Ù Ø¨Ø±Ø±Ø³Û Ø´Ø¯"

        terminal = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation['id']}/transition"
            f"?company_id={company}&target=in_progress",
            headers=headers,
            json={},
        )
        assert terminal.status_code == 409


def test_postgres_contract_obligation_partial_update_and_terminal_guard(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-obligation-edit-" + uuid.uuid4().hex[:10]
    email = "obligation-edit-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Obligation-Edit-Password-2026"
    create_user_membership(email, "Obligation Editor", password, company, "specialist")

    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company, "contract_number": "PG-OBL-EDIT-001",
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ ÙÛØ±Ø§ÛØ´ ØªØ¹ÙØ¯ PostgreSQL",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=headers,
            json={
                "title": "ØªØ¹ÙØ¯ Ø§ÙÙÛÙ",
                "due_date": (date.today()+timedelta(days=20)).isoformat(),
                "reminder_date": (date.today()+timedelta(days=10)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]
        new_due_date = (date.today()+timedelta(days=25)).isoformat()
        updated = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}",
            headers=headers,
            json={
                "title": "ØªØ¹ÙØ¯ ÙÛØ±Ø§ÛØ´âØ´Ø¯Ù",
                "responsible_person": "ÙØ³Ø¦ÙÙ Ø¬Ø¯ÛØ¯",
                "due_date": new_due_date,
                "reminder_date": None,
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["title"] == "ØªØ¹ÙØ¯ ÙÛØ±Ø§ÛØ´âØ´Ø¯Ù"
        assert updated.json()["responsible_person"] == "ÙØ³Ø¦ÙÙ Ø¬Ø¯ÛØ¯"
        assert updated.json()["due_date"] == new_due_date
        assert updated.json()["reminder_date"] is None
        invalid_reminder = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}",
            headers=headers,
            json={"reminder_date": (date.today()+timedelta(days=30)).isoformat()},
        )
        assert invalid_reminder.status_code == 422
        no_op = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}",
            headers=headers, json={"title": "ØªØ¹ÙØ¯ ÙÛØ±Ø§ÛØ´âØ´Ø¯Ù"},
        )
        assert no_op.status_code == 200, no_op.text

        # A company member below specialist level must not edit obligations.
        viewer_email = "obligation-viewer-" + uuid.uuid4().hex[:10] + "@example.com"
        create_user_membership(viewer_email, "Obligation Viewer", "Viewer-Password-2026", company, "user")
        viewer_login = client.post("/api/auth/login", json={
            "email": viewer_email, "password": "Viewer-Password-2026"
        })
        assert viewer_login.status_code == 200, viewer_login.text
        viewer_headers = {"Authorization": "Bearer " + viewer_login.json()["access_token"]}
        forbidden = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}",
            headers=viewer_headers, json={"title": "ÙÛØ±Ø§ÛØ´ ØºÛØ±ÙØ¬Ø§Ø²"},
        )
        assert forbidden.status_code == 403

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=completed",
            headers=headers, json={"resolution_note": "Ø«Ø¨Øª ØªÚ©ÙÛÙ Ø¯Ø± Ø¢Ø²ÙÙÙ"},
        )
        assert completed.status_code == 200, completed.text
        blocked = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}",
            headers=headers, json={"title": "ÙØ¨Ø§ÛØ¯ ØªØºÛÛØ± Ú©ÙØ¯"},
        )
        assert blocked.status_code == 409


def test_postgres_contract_signature_evidence_is_tenant_scoped_and_immutable(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "signed-evidence"))
    company = "pg-signature-" + uuid.uuid4().hex[:12]
    other_company = "pg-signature-other-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    accounts = {
        "author": ("sig-author-" + suffix + "@example.com", "Author-Password-Strong-2026", "manager"),
        "legal": ("sig-legal-" + suffix + "@example.com", "Legal-Password-Strong-2026", "manager"),
        "finance": ("sig-finance-" + suffix + "@example.com", "Finance-Password-Strong-2026", "manager"),
        "executive": ("sig-exec-" + suffix + "@example.com", "Executive-Password-Strong-2026", "senior_manager"),
        "specialist": ("sig-specialist-" + suffix + "@example.com", "Specialist-Password-Strong-2026", "specialist"),
        "outsider": ("sig-outsider-" + suffix + "@example.com", "Outsider-Password-Strong-2026", "manager"),
    }

    with TestClient(app) as client:
        tokens = {}
        user_ids = {}
        for role, (email, password, membership_role) in accounts.items():
            membership_company = other_company if role == "outsider" else company
            create_user_membership(email, role.title(), password, membership_company, membership_role)
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200, login.text
            tokens[role] = {"Authorization": "Bearer " + login.json()["access_token"]}
            user_ids[role] = int(login.json()["user"]["id"])

        contract = client.post("/api/contracts", headers=tokens["author"], json={
            "company_id": company,
            "contract_number": "PG-SIGNATURE-001",
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¨Ø±Ø§Û Ø«Ø¨Øª Ø´Ø§ÙØ¯ Ø§ÙØ¶Ø§",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}",
            headers=tokens["author"],
        )
        assert submitted.status_code == 200, submitted.text

        for role, stage in (("legal", "legal"), ("finance", "finance"), ("executive", "executive")):
            decision = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id={company}",
                headers=tokens[role],
                json={"stage": stage, "approver_id": "forged-caller-value", "decision": "approved"},
            )
            assert decision.status_code == 200, decision.text

        signed_bytes = b"%PDF-1.7\nPostgreSQL signed copy evidence\n"
        uploaded = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=tokens["author"],
            files={"file": ("signed-copy.pdf", signed_bytes, "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text

        evidence_response = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=tokens["author"],
            json={
                "signer_name": "Authorized Representative",
                "signer_capacity": "Chief Executive Officer",
                "authority_reference": "board-resolution-test-001",
                "signing_method": "manual",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert evidence_response.status_code == 201, evidence_response.text
        evidence = evidence_response.json()
        assert evidence["verification_status"] == "recorded_unverified"
        assert evidence["evidence_sha256"] == uploaded.json()["sha256"]
        assert evidence["version_number"] == contract.json()["current_version"]

        second_signer = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=tokens["author"],
            json={
                "signer_name": "Second Authorized Representative",
                "signer_capacity": "Board Member",
                "authority_reference": "board-resolution-test-002",
                "signing_method": "manual",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert second_signer.status_code == 201, second_signer.text

        def insert_signature_review_directly(actor_role: str, signature_id: str, reviewer_email: str):
            review_id = uuid.uuid4().hex
            with connect() as db:
                set_authenticated_user_context(db, user_ids[actor_role])
                _set_signed_business_context(db, company, user_ids[actor_role])
                row = db.execute(
                    """INSERT INTO contract_signature_reviews(
                           id,company_id,contract_id,signature_id,version_number,
                           decision,review_note,reviewed_by,reviewed_at
                       ) VALUES(?,?,?,?,?,?,?,?,?) RETURNING reviewed_by""",
                    (
                        review_id, company, contract_id, signature_id,
                        int(evidence["version_number"]), "accepted",
                        "direct SQL identity guard regression", reviewer_email,
                        datetime.now(timezone.utc),
                    ),
                ).fetchone()
                return row["reviewed_by"]

        # A signed manager cannot impersonate another reviewer through direct SQL.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="reviewed_by must match"):
            insert_signature_review_directly(
                "legal", evidence["id"], "forged-reviewer@example.com"
            )

        # A correctly identified specialist still cannot perform a manager review.
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="role is not permitted"):
            insert_signature_review_directly(
                "specialist", evidence["id"], accounts["specialist"][0]
            )

        # A legacy direct SQL lifecycle update must not bypass the archive_state gate.
        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE contracts SET status='archived' WHERE company_id=%s AND id=%s",
                    (company, contract_id),
                )

        # The recorder cannot review their own evidence; a different manager must review it.
        self_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence['id']}/review?company_id={company}",
            headers=tokens["author"],
            json={"decision": "accepted", "review_note": "self-review must be blocked"},
        )
        assert self_review.status_code == 409
        blocked_archive = client.post(
            f"/api/contracts/{contract_id}/transition?company_id={company}&target=archived",
            headers=tokens["author"],
        )
        assert blocked_archive.status_code == 409, blocked_archive.text

        independent_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{evidence['id']}/review?company_id={company}",
            headers=tokens["legal"],
            json={"decision": "accepted", "review_note": "signed copy checked against approved version"},
        )
        assert independent_review.status_code == 200, independent_review.text
        assert independent_review.json()["review_status"] == "accepted"

        # One accepted record is insufficient while another signer is still pending.
        blocked_with_second_pending = client.post(
            f"/api/contracts/{contract_id}/transition?company_id={company}&target=archived",
            headers=tokens["author"],
        )
        assert blocked_with_second_pending.status_code == 409, blocked_with_second_pending.text

        # A valid manager identity is canonicalized to the account email at the DB boundary.
        canonical_direct_reviewer = insert_signature_review_directly(
            "finance", second_signer.json()["id"], accounts["finance"][0].upper()
        )
        assert canonical_direct_reviewer == accounts["finance"][0]

        second_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{second_signer.json()['id']}/review?company_id={company}",
            headers=tokens["legal"],
            json={"decision": "accepted", "review_note": "second signer checked against approved version"},
        )
        assert second_review.status_code == 200, second_review.text
        assert second_review.json()["review_status"] == "accepted"

        # Even an administrative SQL path must not archive once the lifecycle
        # status has been changed away from approved. The failed transaction rolls
        # back both writes, preserving the valid state for the normal API archive.
        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE contracts SET status='draft' WHERE company_id=%s AND id=%s",
                    (company, contract_id),
                )
                admin.execute(
                    "UPDATE contracts SET archive_status='archived' WHERE company_id=%s AND id=%s",
                    (company, contract_id),
                )
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            preserved = admin.execute(
                "SELECT status,approved_version,current_version,archive_status FROM contracts WHERE company_id=%s AND id=%s",
                (company, contract_id),
            ).fetchone()
        assert preserved[0] == "approved"
        assert preserved[1] == preserved[2]
        assert preserved[3] == "active"

        # Archive only the exact version whose approvals/signature evidence were checked.
        archive_key = "pg-contract-archive-version-pinned-" + suffix
        archive_base_url = (
            f"/api/contracts/{contract_id}/transition"
            f"?company_id={company}&target=archived"
        )
        expected_version = int(contract.json()["current_version"])
        missing_version = client.post(
            archive_base_url,
            headers={**tokens["author"], "Idempotency-Key": archive_key},
        )
        assert missing_version.status_code == 422, missing_version.text
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            assert admin.execute(
                """SELECT COUNT(*) FROM api_idempotency_records
                   WHERE company_id=%s AND operation='contracts.archive'
                     AND idempotency_key=%s""",
                (company, archive_key),
            ).fetchone()[0] == 0

        stale_precondition = client.post(
            archive_base_url + f"&expected_current_version={expected_version + 1}",
            headers={**tokens["author"], "Idempotency-Key": archive_key},
        )
        assert stale_precondition.status_code == 409, stale_precondition.text
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            assert admin.execute(
                """SELECT COUNT(*) FROM api_idempotency_records
                   WHERE company_id=%s AND operation='contracts.archive'
                     AND idempotency_key=%s""",
                (company, archive_key),
            ).fetchone()[0] == 0

        archive_url = archive_base_url + f"&expected_current_version={expected_version}"
        archive_headers = {**tokens["author"], "Idempotency-Key": archive_key}
        archive_barrier = Barrier(2)

        def archive_current_version():
            archive_barrier.wait(timeout=10)
            return client.post(archive_url, headers=archive_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            archive_futures = [
                executor.submit(archive_current_version),
                executor.submit(archive_current_version),
            ]
            archive_responses = [future.result(timeout=30) for future in archive_futures]

        assert [response.status_code for response in archive_responses] == [200, 200], [
            response.text for response in archive_responses
        ]
        assert archive_responses[0].json() == archive_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in archive_responses
        ) == 1
        assert archive_responses[0].json()["archive_status"] == "archived"
        assert independent_review.json()["last_reviewed_by"] == accounts["legal"][0]

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            assert admin.execute(
                """SELECT COUNT(*) FROM api_idempotency_records
                   WHERE company_id=%s AND operation='contracts.archive'
                     AND idempotency_key=%s""",
                (company, archive_key),
            ).fetchone()[0] == 1
            assert admin.execute(
                """SELECT COUNT(*) FROM audit_events
                   WHERE company_id=%s AND entity_type='contract'
                     AND entity_id=%s AND action='contract.archived'""",
                (company, str(contract_id)),
            ).fetchone()[0] == 1

        listed = client.get(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=tokens["author"],
        )
        assert listed.status_code == 200
        assert {row["id"] for row in listed.json()} == {
            evidence["id"], second_signer.json()["id"]
        }

        cross_tenant = client.get(
            f"/api/contracts/{contract_id}/signatures?company_id={other_company}",
            headers=tokens["outsider"],
        )
        assert cross_tenant.status_code == 404

        duplicate = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=tokens["author"],
            json={
                "signer_name": "Authorized Representative",
                "signer_capacity": "Chief Executive Officer",
                "authority_reference": "board-resolution-test-001",
                "signing_method": "manual",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert duplicate.status_code == 409

        with pytest.raises(psycopg.errors.IntegrityConstraintViolation):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE contract_signatures SET signer_name='tampered' WHERE id=%s",
                    (evidence["id"],),
                )


def test_postgres_contract_amendment_lineage_rls_and_immutability(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-amendment-" + uuid.uuid4().hex[:12]
    other_company = "pg-amendment-other-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:10]
    accounts = {
        "author": ("amd-author-" + suffix + "@example.com", uuid.uuid4().hex + "A!", "specialist"),
        "reviewer": ("amd-reviewer-" + suffix + "@example.com", uuid.uuid4().hex + "B!", "manager"),
        "publisher": ("amd-publisher-" + suffix + "@example.com", uuid.uuid4().hex + "C!", "senior_manager"),
        "legal": ("amd-legal-" + suffix + "@example.com", uuid.uuid4().hex + "E!", "manager"),
        "finance": ("amd-finance-" + suffix + "@example.com", uuid.uuid4().hex + "F!", "manager"),
        "executive": ("amd-executive-" + suffix + "@example.com", uuid.uuid4().hex + "G!", "senior_manager"),
        "outsider": ("amd-outsider-" + suffix + "@example.com", uuid.uuid4().hex + "D!", "manager"),
    }

    with TestClient(app) as client:
        headers = {}
        for role, (email, password, membership_role) in accounts.items():
            membership_company = other_company if role == "outsider" else company
            create_user_membership(email, role.title(), password, membership_company, membership_role)
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200, login.text
            headers[role] = {"Authorization": "Bearer " + login.json()["access_token"]}

        template = client.post("/api/templates", headers=headers["author"], json={
            "company_id": company,
            "code": "PG-AMD-" + suffix,
            "name": "Ø§ÙÚ¯ÙÛ PostgreSQL Ø§ÙØ­Ø§ÙÛÙ",
            "body": "ÙØªÙ Ø§ÙÚ¯ÙÛ Ø§ÙØ­Ø§ÙÛÙ",
            "category": "Ø§ÙØ­Ø§ÙÛÙ",
            "scope": "company",
        })
        assert template.status_code == 201, template.text
        template_id = int(template.json()["id"])
        submitted = client.post(
            f"/api/templates/{template_id}/submit?company_id={company}",
            headers=headers["author"],
        )
        assert submitted.status_code == 200, submitted.text
        approved = client.post(
            f"/api/templates/{template_id}/approve?company_id={company}",
            headers=headers["reviewer"],
        )
        assert approved.status_code == 200, approved.text
        published = client.post(
            f"/api/templates/{template_id}/publish?company_id={company}",
            headers=headers["publisher"],
        )
        assert published.status_code == 200, published.text

        parent = client.post("/api/contracts", headers=headers["author"], json={
            "company_id": company,
            "contract_number": "PG-PARENT-" + suffix,
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ ÙØ§Ø¯Ø± PostgreSQL",
            "contract_type": "service",
        })
        assert parent.status_code == 201, parent.text
        parent_id = int(parent.json()["id"])
        parent_base_text = "ÙØªÙ ÙØ¨ÙØ§Û PostgreSQL:" + ("Ù¾" * 50001)
        parent_version_response = client.post(
            f"/api/contracts/{parent_id}/versions?company_id={company}",
            headers=headers["author"],
            json={
                "title": "ÙØ³Ø®Ù ÙØ¨ÙØ§Û ÙØ±Ø§Ø±Ø¯Ø§Ø¯ ÙØ§Ø¯Ø± PostgreSQL",
                "body": parent_base_text,
                "created_by": "forged-client-value",
            },
        )
        assert parent_version_response.status_code == 201, parent_version_response.text
        parent_submit = client.post(
            f"/api/contracts/{parent_id}/submit?company_id={company}",
            headers=headers["author"],
        )
        assert parent_submit.status_code == 200, parent_submit.text
        for stage in ("legal", "finance", "executive"):
            decision = client.post(
                f"/api/contracts/{parent_id}/approvals?company_id={company}",
                headers=headers[stage],
                json={"stage": stage, "approver_id": "untrusted-client-value", "decision": "approved"},
            )
            assert decision.status_code == 200, decision.text

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            base_version = admin.execute(
                "SELECT title_snapshot,body_snapshot FROM contract_versions WHERE contract_id=%s AND version_number=2",
                (parent_id,),
            ).fetchone()

        payload = {
            "template_id": template_id,
            "contract_number": "PG-AMD-CHILD-" + suffix,
            "title": "Ø§ÙØ­Ø§ÙÛÙ ÙØ³ØªÙÙ PostgreSQL",
            "amendment_type": "supplemental",
            "reason": "ØªÚ©ÙÛÙ ØªÙØ§ÙÙ",
            "change_summary": "Ø§ÙØ²ÙØ¯Ù Ù¾ÛÙØ³Øª ÙÙÛ",
            "before_text": parent_base_text,
            "after_text": "ÙØªÙ Ø§ÙØ­Ø§ÙÛÙ Ø¨ÙÙØ¯ PostgreSQL:" + ("Øª" * 50001),
        }
        created = client.post(
            f"/api/contracts/{parent_id}/amendments?company_id={company}",
            headers=headers["author"],
            json=payload,
        )
        assert created.status_code == 201, created.text
        child_id = int(created.json()["amendment_contract_id"])
        assert created.json()["parent_version_number"] == 2

        listed = client.get(
            f"/api/contracts/{parent_id}/amendments?company_id={company}",
            headers=headers["author"],
        )
        assert listed.status_code == 200, listed.text
        assert [row["amendment_contract_id"] for row in listed.json()] == [child_id]

        hidden = client.get(
            f"/api/contracts/{parent_id}/amendments?company_id={other_company}",
            headers=headers["outsider"],
        )
        assert hidden.status_code == 404

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            rls = admin.execute(
                """SELECT relrowsecurity,relforcerowsecurity
                   FROM pg_class WHERE oid='public.contract_amendments'::regclass"""
            ).fetchone()
            assert rls[0] is True
            assert rls[1] is True
            after_version = admin.execute(
                "SELECT title_snapshot,body_snapshot FROM contract_versions WHERE contract_id=%s AND version_number=2",
                (parent_id,),
            ).fetchone()
            assert after_version == base_version

        with pytest.raises(psycopg.errors.IntegrityConstraintViolation):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE contract_amendments SET reason='tampered' WHERE amendment_contract_id=%s",
                    (child_id,),
                )
        with pytest.raises(psycopg.errors.IntegrityConstraintViolation):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE contract_versions SET body_snapshot='tampered' WHERE contract_id=%s AND version_number=1",
                    (parent_id,),
                )



def test_postgres_supplier_lifecycle_update_is_company_and_role_scoped(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-supplier-" + uuid.uuid4().hex[:10]
    foreign_company = "pg-supplier-foreign-" + uuid.uuid4().hex[:8]
    email = "supplier-specialist-" + uuid.uuid4().hex[:8] + "@example.com"
    reader_email = "supplier-reader-" + uuid.uuid4().hex[:8] + "@example.com"
    manager_email = "supplier-manager-" + uuid.uuid4().hex[:8] + "@example.com"
    password = "Postgres-Supplier-Password-2026!"
    with TestClient(app) as client:
        create_user_membership(email, "Supplier Specialist", password, company, "specialist")
        create_user_membership(reader_email, "Supplier Reader", password, company, "user")
        create_user_membership(manager_email, "Supplier Manager", password, company, "manager")
        specialist = client.post("/api/auth/login", json={"email": email, "password": password})
        reader = client.post("/api/auth/login", json={"email": reader_email, "password": password})
        manager = client.post("/api/auth/login", json={"email": manager_email, "password": password})
        assert specialist.status_code == reader.status_code == manager.status_code == 200
        specialist_headers = {"Authorization": "Bearer " + specialist.json()["access_token"]}
        reader_headers = {"Authorization": "Bearer " + reader.json()["access_token"]}
        manager_headers = {"Authorization": "Bearer " + manager.json()["access_token"]}
        created = client.post("/api/commercial/suppliers", headers=specialist_headers, json={
            "company_id": company, "supplier_code": "PG-LIFE-1", "name": "Postgres Supplier",
            "national_id": "PG-REG-001", "contact_name": "Old Contact",
        })
        assert created.status_code == 201, created.text
        supplier_id = created.json()["id"]
        denied = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=reader_headers, json={
            "company_id": company, "name": "Reader Cannot Edit",
        })
        assert denied.status_code == 403
        foreign = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=specialist_headers, json={
            "company_id": foreign_company, "name": "Cross Tenant Update",
        })
        assert foreign.status_code == 403
        updated = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=specialist_headers, json={
            "company_id": company, "name": "Postgres Supplier Updated",
            "contact_name": "New Contact", "email": "SUPPLIER@EXAMPLE.COM",
        })
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Postgres Supplier Updated"
        assert updated.json()["contact_name"] == "New Contact"
        assert updated.json()["email"] == "supplier@example.com"
        rfq = client.post("/api/commercial/rfqs", headers=specialist_headers, json={
            "company_id": company, "rfq_number": "PG-SUP-RFQ-1",
            "title": "Supplier lifecycle RFQ", "supplier_ids": [supplier_id],
        })
        assert rfq.status_code == 201, rfq.text
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            headers=specialist_headers,
            json={"supplier_id": supplier_id, "amount_minor": 50000, "currency": "IRR", "delivery_days": 3},
        )
        assert quotation.status_code == 201, quotation.text
        inactive = client.patch(f"/api/commercial/suppliers/{supplier_id}", headers=specialist_headers, json={
            "company_id": company, "status": "inactive",
        })
        assert inactive.status_code == 200, inactive.text
        assert inactive.json()["status"] == "inactive"
        new_rfq = client.post("/api/commercial/rfqs", headers=specialist_headers, json={
            "company_id": company, "rfq_number": "PG-SUP-RFQ-2",
            "title": "Inactive supplier cannot be invited", "supplier_ids": [supplier_id],
        })
        assert new_rfq.status_code == 422
        blocked_order = client.post("/api/commercial/purchase-orders", headers=manager_headers, json={
            "company_id": company, "po_number": "PG-SUP-PO-1", "quotation_id": quotation.json()["id"],
            "award_reason": "Ø¢Ø²ÙÙÙ Ø¬ÙÙÚ¯ÛØ±Û Ø§Ø² Ø³ÙØ§Ø±Ø´ Ø¨Ù ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù ØºÛØ±ÙØ¹Ø§Ù",
        })
        assert blocked_order.status_code == 409
        listed = client.get("/api/commercial/suppliers?company_id=" + company, headers=reader_headers)
        assert listed.status_code == 200
        assert next(row for row in listed.json() if row["id"] == supplier_id)["status"] == "inactive"


def test_postgres_senior_manager_can_revoke_single_company_member_sessions(monkeypatch):
    import json

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with connect() as db:
        db.execute("DELETE FROM auth_login_throttle")

    company = "pg-session-admin-" + uuid.uuid4().hex[:8]
    other_company = "pg-session-admin-other-" + uuid.uuid4().hex[:8]
    admin_email = "pg-session-admin-" + uuid.uuid4().hex[:8] + "@example.com"
    target_email = "pg-session-target-" + uuid.uuid4().hex[:8] + "@example.com"
    multi_email = "pg-session-multi-" + uuid.uuid4().hex[:8] + "@example.com"
    manager_email = "pg-session-manager-" + uuid.uuid4().hex[:8] + "@example.com"
    admin_password = "PG-Senior-Manager-Password-2026"
    target_password = "PG-Session-Target-Password-2026"
    multi_password = "PG-Session-Multi-Password-2026"
    manager_password = "PG-Session-Manager-Password-2026"

    with TestClient(app) as client:
        admin_id = create_user_membership(
            admin_email, "PostgreSQL Senior Manager", admin_password,
            company, "senior_manager"
        )
        target_id = create_user_membership(
            target_email, "PostgreSQL Single Company Member", target_password,
            company, "user"
        )
        create_user_membership(
            target_email, "PostgreSQL Single Company Member", target_password,
            company, "specialist"
        )
        multi_id = create_user_membership(
            multi_email, "PostgreSQL Multi Company Member", multi_password,
            company, "user"
        )
        create_user_membership(
            multi_email, "PostgreSQL Multi Company Member", multi_password,
            other_company, "specialist"
        )
        manager_id = create_user_membership(
            manager_email, "PostgreSQL Company Manager", manager_password,
            company, "manager"
        )

        def token(email, password):
            response = client.post(
                "/api/auth/login", json={"email": email, "password": password}
            )
            assert response.status_code == 200, response.text
            return response.json()["access_token"]

        admin_headers = {"Authorization": "Bearer " + token(admin_email, admin_password)}
        target_headers_a = {"Authorization": "Bearer " + token(target_email, target_password)}
        target_headers_b = {"Authorization": "Bearer " + token(target_email, target_password)}
        multi_headers = {"Authorization": "Bearer " + token(multi_email, multi_password)}
        manager_headers = {"Authorization": "Bearer " + token(manager_email, manager_password)}

        register = client.get(
            "/api/auth/company-members",
            params={"company_id": company},
            headers=admin_headers,
        )
        unauthenticated = client.get(
            "/api/auth/company-members", params={"company_id": company}
        )
        assert unauthenticated.status_code == 401
        assert register.status_code == 200, register.text
        by_id = {int(row["user_id"]): row for row in register.json()}
        assert set(by_id) == {admin_id, target_id, multi_id, manager_id}
        assert by_id[target_id]["roles"] == ["specialist", "user"]
        assert by_id[target_id]["active_session_count"] == 2
        assert "is_multi_company" not in by_id[target_id]
        assert "membership_company_count" not in by_id[target_id]
        assert by_id[target_id]["can_revoke_sessions"] is True
        assert "is_multi_company" not in by_id[multi_id]
        assert by_id[multi_id]["active_session_count"] is None
        assert "membership_company_count" not in by_id[multi_id]
        assert by_id[multi_id]["can_revoke_sessions"] is False
        assert by_id[admin_id]["can_revoke_sessions"] is False

        assert client.get(
            "/api/auth/company-members",
            params={"company_id": company},
            headers=manager_headers,
        ).status_code == 403
        assert client.get(
            "/api/auth/company-members",
            params={"company_id": other_company},
            headers=admin_headers,
        ).status_code == 403

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connect() as db:
                set_authenticated_user_context(db, manager_id)
                _set_signed_business_context(db, company, manager_id)
                db.execute(
                    "SELECT * FROM holding_private.list_company_member_sessions(?)",
                    (company,),
                ).fetchall()

        self_revoke = client.post(
            f"/api/auth/company-members/{admin_id}/revoke-sessions",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert self_revoke.status_code == 409
        multi_revoke = client.post(
            f"/api/auth/company-members/{multi_id}/revoke-sessions",
            params={"company_id": company},
            headers=admin_headers,
        )
        assert multi_revoke.status_code == 409
        assert client.get("/api/auth/me", headers=multi_headers).status_code == 200

        revoke_key = "pg-admin-session-revoke-" + uuid.uuid4().hex
        revoke_headers = {**admin_headers, "Idempotency-Key": revoke_key}
        revoke_url = f"/api/auth/company-members/{target_id}/revoke-sessions"
        revoke_params = {"company_id": company}
        revoked = client.post(
            revoke_url,
            params=revoke_params,
            headers=revoke_headers,
        )
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["revoked_sessions"] == 2
        replayed = client.post(
            revoke_url,
            params=revoke_params,
            headers=revoke_headers,
        )
        assert replayed.status_code == 200, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == revoked.json()
        assert client.get("/api/auth/me", headers=target_headers_a).status_code == 401
        assert client.get("/api/auth/me", headers=target_headers_b).status_code == 401
        assert client.get("/api/auth/me", headers=admin_headers).status_code == 200
        assert client.get("/api/auth/me", headers=multi_headers).status_code == 200

        with connect() as db:
            set_authenticated_user_context(db, admin_id)
            _set_signed_business_context(db, company, admin_id)
            audit_event = db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE company_id=? AND entity_type='auth_user_session'
                     AND entity_id=? ORDER BY id DESC LIMIT 1""",
                (company, str(target_id)),
            ).fetchone()
        assert audit_event is not None
        assert audit_event["action"] == "auth.admin_sessions_revoked"
        assert json.loads(audit_event["details_json"]) == {"revoked_sessions": 2}



def test_postgres_membership_changes_serialize_with_administrative_session_revocation(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-membership-serialization-" + uuid.uuid4().hex[:8]
    other_company = company + "-other"
    admin_email = "pg-membership-admin-" + uuid.uuid4().hex[:8] + "@example.com"
    target_email = "pg-membership-target-" + uuid.uuid4().hex[:8] + "@example.com"
    admin_password = "PG-Membership-Admin-Password-2026"
    target_password = "PG-Membership-Target-Password-2026"

    with TestClient(app) as client:
        admin_id = create_user_membership(
            admin_email, "Membership Serialization Admin",
            admin_password, company, "senior_manager"
        )
        target_id = create_user_membership(
            target_email, "Membership Serialization Target",
            target_password, company, "user"
        )
        target_login = client.post(
            "/api/auth/login",
            json={"email": target_email, "password": target_password},
        )
        assert target_login.status_code == 200, target_login.text
        target_headers = {"Authorization": "Bearer " + target_login.json()["access_token"]}

        lock_db = connect()
        lock_db.execute(
            """SELECT pg_advisory_xact_lock(
                 hashtextextended(
                   'holding-smart:user-membership:' || CAST(? AS TEXT), 0
                 )
               )""",
            (target_id,),
        )
        revoke_started = Event()
        membership_started = Event()

        def revoke_target_sessions():
            revoke_started.set()
            try:
                with connect() as db:
                    set_authenticated_user_context(db, admin_id)
                    _set_signed_business_context(db, company, admin_id)
                    row = db.execute(
                        """SELECT holding_private.revoke_company_member_sessions(?,?,?) AS revoked_count""",
                        (company, target_id, int(time.time())),
                    ).fetchone()
                    return ("revoked", int(row["revoked_count"]))
            except psycopg.errors.InvalidParameterValue:
                return ("membership_guard", 0)

        def add_second_company_membership():
            membership_started.set()
            return create_user_membership(
                target_email, "Membership Serialization Target",
                target_password, other_company, "specialist"
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            try:
                revoke_future = executor.submit(revoke_target_sessions)
                membership_future = executor.submit(add_second_company_membership)
                assert revoke_started.wait(timeout=5)
                assert membership_started.wait(timeout=5)
                time.sleep(0.2)
                assert not revoke_future.done()
                assert not membership_future.done()
                revoke_result = None
                # Release the held advisory lock even if an assertion fails.
                # Closing the connection in the nested finally is the fallback
                # that guarantees worker threads can exit on commit errors.
                try:
                    lock_db.commit()
                finally:
                    lock_db.close()
                revoke_result = revoke_future.result(timeout=15)
                assert membership_future.result(timeout=15) == target_id
            except Exception:
                # If setup/early assertions fail before the normal release point,
                # unblock the workers before ThreadPoolExecutor waits for shutdown.
                try:
                    lock_db.close()
                finally:
                    raise

        session_status = client.get("/api/auth/me", headers=target_headers).status_code
        assert session_status in {200, 401}

        if session_status == 401:
            # The old token must remain revoked, but the account still exists.
            # A fresh login lets the test inspect the account's own memberships
            # through the public authenticated endpoint, not by reading tables
            # that the runtime role is intentionally forbidden to query.
            fresh_login = client.post(
                "/api/auth/login",
                json={"email": target_email, "password": target_password},
            )
            assert fresh_login.status_code == 200, fresh_login.text
            membership_headers = {
                "Authorization": "Bearer " + fresh_login.json()["access_token"]
            }
        else:
            membership_headers = target_headers

        membership_response = client.get("/api/auth/me", headers=membership_headers)
        assert membership_response.status_code == 200, membership_response.text
        assert len(membership_response.json()["memberships"]) == 2

        if revoke_result[0] == "revoked":
            assert revoke_result[1] == 1
            assert session_status == 401
        else:
            assert revoke_result == ("membership_guard", 0)
            assert session_status == 200



def test_postgres_stock_catalog_uom_conversion_and_inventory_are_tenant_scoped(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-stock-" + uuid.uuid4().hex[:12]
    other_company = "pg-stock-other-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"stock-manager-{suffix}@example.com"
    password = "Postgres-Stock-Catalog-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(email, "Stock Catalog Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        pieces = client.post("/api/commercial/stock-units", headers=headers, json={
            "company_id": company, "code": "PCS", "name": "Ø¹Ø¯Ø¯", "dimension": "count"
        })
        cartons = client.post("/api/commercial/stock-units", headers=headers, json={
            "company_id": company, "code": "CTN", "name": "Ú©Ø§Ø±ØªÙ", "dimension": "count"
        })
        assert pieces.status_code == cartons.status_code == 201
        item = client.post("/api/commercial/stock-items", headers=headers, json={
            "company_id": company, "sku": "PG-STOCK-" + suffix,
            "name": "ÙØ·Ø¹Ù PostgreSQL", "category": "Ø¢Ø²ÙÙÙ", "base_unit_id": pieces.json()["id"]
        })
        assert item.status_code == 201, item.text
        conversion = client.post(
            f"/api/commercial/stock-items/{item.json()['id']}/units",
            headers=headers,
            json={"company_id": company, "unit_id": cartons.json()["id"],
                  "to_base_numerator": 24, "to_base_denominator": 1},
        )
        assert conversion.status_code == 201, conversion.text

        extra_items = []
        for index in range(2):
            extra = client.post("/api/commercial/stock-items", headers=headers, json={
                "company_id": company,
                "sku": f"PG-STOCK-PAGE-{suffix}-{index}",
                "name": f"Ú©Ø§ÙØ§Û ØµÙØ­Ù PostgreSQL {index}",
                "base_unit_id": pieces.json()["id"],
            })
            assert extra.status_code == 201, extra.text
            extra_items.append(extra.json())
        inactive_item = client.patch(
            f"/api/commercial/stock-items/{extra_items[1]['id']}",
            headers=headers,
            json={"company_id": company, "is_active": False},
        )
        assert inactive_item.status_code == 200, inactive_item.text

        first_catalog_page = client.get(
            f"/api/commercial/stock-items?company_id={company}&limit=1&offset=0",
            headers=headers,
        )
        second_catalog_page = client.get(
            f"/api/commercial/stock-items?company_id={company}&limit=1&offset=1",
            headers=headers,
        )
        assert first_catalog_page.status_code == second_catalog_page.status_code == 200
        assert first_catalog_page.headers["x-total-count"] == "2"
        assert first_catalog_page.headers["x-has-more"] == "true"
        assert second_catalog_page.headers["x-total-count"] == "2"
        assert second_catalog_page.headers["x-has-more"] == "false"

        include_inactive = client.get(
            f"/api/commercial/stock-items?company_id={company}&active_only=false&limit=3&offset=0",
            headers=headers,
        )
        assert include_inactive.status_code == 200, include_inactive.text
        assert include_inactive.headers["x-total-count"] == "3"
        assert include_inactive.headers["x-has-more"] == "false"
        assert len(include_inactive.json()) == 3
        assert extra_items[1]["id"] in {row["id"] for row in include_inactive.json()}
        assert client.get(
            f"/api/commercial/stock-items?company_id={company}&limit=0",
            headers=headers,
        ).status_code == 422

        denied = client.get(
            f"/api/commercial/stock-items?company_id={other_company}", headers=headers
        )
        assert denied.status_code == 403

        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company, "supplier_code": "STOCK-SUP-" + suffix, "name": "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù"
        })
        assert supplier.status_code == 201, supplier.text
        rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company, "rfq_number": "STOCK-RFQ-" + suffix,
            "title": "Ø§Ø³ØªØ¹ÙØ§Ù ÙØ·Ø¹Ù", "supplier_ids": [supplier.json()["id"]]
        })
        assert rfq.status_code == 201, rfq.text
        quotation = client.post(
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={"supplier_id": supplier.json()["id"], "amount_minor": 1200,
                  "currency": "IRR", "delivery_days": 3},
        )
        assert quotation.status_code == 201, quotation.text
        order = client.post("/api/commercial/purchase-orders", headers=headers, json={
            "company_id": company, "po_number": "STOCK-PO-" + suffix,
            "quotation_id": quotation.json()["id"],
            "award_reason": "ØªØ·Ø¨ÛÙ ÙØ´Ø®ØµØ§Øª ÙÙÛ Ù ÙÛÙØª ÙÙØ±Ø¯ ØªØ£ÛÛØ¯",
        })
        assert order.status_code == 201, order.text
        line = client.post(
            f"/api/commercial/purchase-orders/{order.json()['id']}/items",
            headers=headers,
            json={"company_id": company, "item_number": "1", "quantity_milli": 1000,
                  "unit_price_minor": 1200, "stock_item_id": item.json()["id"],
                  "stock_item_unit_id": conversion.json()["id"]},
        )
        assert line.status_code == 201, line.text
        assert line.json()["unit"] == "CTN"
        assert line.json()["company_id"] == company
        warehouse = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "STOCK-MAIN", "name": "Ø§ÙØ¨Ø§Ø± Ø§ØµÙÛ"
        })
        assert warehouse.status_code == 201, warehouse.text
        issue = client.post(
            f"/api/commercial/purchase-orders/{order.json()['id']}/issue?company_id={company}",
            headers=headers,
        )
        assert issue.status_code == 200, issue.text
        receipt = client.post(
            f"/api/commercial/purchase-orders/{order.json()['id']}/receipts",
            headers=headers,
            json={"company_id": company, "warehouse_id": warehouse.json()["id"],
                  "receipt_number": "STOCK-GRN-" + suffix, "amount_minor": 1200,
                  "items": [{"order_item_id": line.json()["id"], "quantity_milli": 1000}]},
        )
        assert receipt.status_code == 201, receipt.text
        quality_item_id = receipt.json()["items"][0]["id"]
        quality = client.patch(
            f"/api/commercial/purchase-orders/{order.json()['id']}/receipts/{receipt.json()['receipt']['id']}/items/{quality_item_id}/quality",
            headers=headers,
            json={"company_id": company, "quality_status": "accepted", "note": "Catalog receipt approved"},
        )
        assert quality.status_code == 200, quality.text
        inventory = client.get(f"/api/commercial/inventory?company_id={company}", headers=headers)
        assert inventory.status_code == 200, inventory.text
        assert len(inventory.json()) == 1
        assert inventory.json()[0]["stock_item_id"] == item.json()["id"]
        assert inventory.json()[0]["unit"] == "PCS"
        assert inventory.json()[0]["on_hand_quantity_milli"] == 24000

        destination = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "STOCK-BRANCH", "name": "Ø§ÙØ¨Ø§Ø± Ø´Ø¹Ø¨Ù"
        })
        assert destination.status_code == 201, destination.text
        transfer_payload = {
            "company_id": company, "transfer_number": "STOCK-TRANSFER-" + suffix,
            "source_warehouse_id": warehouse.json()["id"],
            "destination_warehouse_id": destination.json()["id"],
            "items": [{"stock_item_id": item.json()["id"], "quantity_milli": 9000}],
        }
        transfer = client.post("/api/commercial/stock-transfers", headers=headers, json=transfer_payload)
        assert transfer.status_code == 201, transfer.text
        assert transfer.json()["items"][0]["unit_snapshot"] == "PCS"
        assert client.get(
            f"/api/commercial/stock-transfers?company_id={other_company}", headers=headers
        ).status_code == 403
        insufficient = client.post("/api/commercial/stock-transfers", headers=headers, json={
            **transfer_payload, "transfer_number": "STOCK-TRANSFER-OVER-" + suffix,
            "items": [{"stock_item_id": item.json()["id"], "quantity_milli": 16000}],
        })
        assert insufficient.status_code == 409, insufficient.text

        # Two requests race for the same remaining 15,000 units. Each requests
        # 8,000; row locking must allow exactly one post and reject the other.
        race_barrier = Barrier(2)
        race_payloads = [
            {
                **transfer_payload,
                "transfer_number": "STOCK-TRANSFER-RACE-A-" + suffix,
                "items": [{"stock_item_id": item.json()["id"], "quantity_milli": 8000}],
            },
            {
                **transfer_payload,
                "transfer_number": "STOCK-TRANSFER-RACE-B-" + suffix,
                "items": [{"stock_item_id": item.json()["id"], "quantity_milli": 8000}],
            },
        ]

        def post_racing_transfer(payload):
            race_barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/stock-transfers", headers=headers, json=payload
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            race_futures = [
                executor.submit(post_racing_transfer, payload)
                for payload in race_payloads
            ]
            race_responses = [future.result(timeout=30) for future in race_futures]

        race_statuses = sorted(response.status_code for response in race_responses)
        assert race_statuses == [201, 409], [
            (response.status_code, response.text) for response in race_responses
        ]

        moved = client.get(f"/api/commercial/inventory?company_id={company}", headers=headers)
        assert moved.status_code == 200, moved.text
        by_warehouse = {row["warehouse_id"]: row for row in moved.json()}
        assert by_warehouse[warehouse.json()["id"]]["on_hand_quantity_milli"] == 7000
        assert by_warehouse[warehouse.json()["id"]]["transferred_out_quantity_milli"] == 17000
        assert by_warehouse[destination.json()["id"]]["on_hand_quantity_milli"] == 17000
        assert by_warehouse[destination.json()["id"]]["transferred_in_quantity_milli"] == 17000

        first_inventory_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=0",
            headers=headers,
        )
        second_inventory_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=1",
            headers=headers,
        )
        assert first_inventory_page.status_code == second_inventory_page.status_code == 200
        assert first_inventory_page.headers["x-total-count"] == "2"
        assert first_inventory_page.headers["x-page-limit"] == "1"
        assert first_inventory_page.headers["x-page-offset"] == "0"
        assert first_inventory_page.headers["x-has-more"] == "true"
        assert second_inventory_page.headers["x-total-count"] == "2"
        assert second_inventory_page.headers["x-has-more"] == "false"
        assert {
            row["warehouse_id"]
            for row in first_inventory_page.json() + second_inventory_page.json()
        } == {warehouse.json()["id"], destination.json()["id"]}

        beyond_inventory_page = client.get(
            f"/api/commercial/inventory?company_id={company}&limit=1&offset=2",
            headers=headers,
        )
        assert beyond_inventory_page.status_code == 200
        assert beyond_inventory_page.json() == []
        assert beyond_inventory_page.headers["x-total-count"] == "2"
        assert beyond_inventory_page.headers["x-has-more"] == "false"

        warehouse_inventory_page = client.get(
            f"/api/commercial/inventory?company_id={company}&warehouse_id={warehouse.json()['id']}&limit=1",
            headers=headers,
        )
        assert warehouse_inventory_page.status_code == 200
        assert warehouse_inventory_page.headers["x-total-count"] == "1"
        assert warehouse_inventory_page.json()[0]["warehouse_id"] == warehouse.json()["id"]
        assert client.get(
            f"/api/commercial/inventory?company_id={company}&limit=0", headers=headers
        ).status_code == 422

        over_return = client.post(
            f"/api/commercial/purchase-orders/{order.json()['id']}/receipts/{receipt.json()['receipt']['id']}/returns",
            headers=headers,
            json={"company_id": company, "return_number": "STOCK-RETURN-OVER-" + suffix,
                  "amount_minor": 840, "reason": "Return cannot exceed stock remaining in receipt warehouse",
                  "items": [{"receipt_item_id": quality_item_id, "quantity_milli": 700}]},
        )
        assert over_return.status_code == 409, over_return.text

        # Two concurrent supplier returns each request 3.6 base units while
        # only 7.0 base units remain in the receipt warehouse. The row and
        # warehouse locks must serialize the requests: one succeeds and the
        # other observes the reduced balance and is rejected.
        return_barrier = Barrier(2)
        return_payloads = [
            {
                "company_id": company,
                "return_number": "STOCK-RETURN-RACE-A-" + suffix,
                "amount_minor": 180,
                "reason": "Concurrent return balance guard",
                "items": [{"receipt_item_id": quality_item_id, "quantity_milli": 150}],
            },
            {
                "company_id": company,
                "return_number": "STOCK-RETURN-RACE-B-" + suffix,
                "amount_minor": 180,
                "reason": "Concurrent return balance guard",
                "items": [{"receipt_item_id": quality_item_id, "quantity_milli": 150}],
            },
        ]
        return_url = (
            f"/api/commercial/purchase-orders/{order.json()['id']}"
            f"/receipts/{receipt.json()['receipt']['id']}/returns"
        )

        def post_racing_return(payload):
            return_barrier.wait(timeout=10)
            return client.post(return_url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            return_futures = [
                executor.submit(post_racing_return, payload)
                for payload in return_payloads
            ]
            return_responses = [future.result(timeout=30) for future in return_futures]

        return_statuses = sorted(response.status_code for response in return_responses)
        assert return_statuses == [201, 409], [
            (response.status_code, response.text) for response in return_responses
        ]

        after_return = client.get(
            f"/api/commercial/inventory?company_id={company}", headers=headers
        )
        assert after_return.status_code == 200, after_return.text
        after_return_by_warehouse = {
            row["warehouse_id"]: row for row in after_return.json()
        }
        # Quantities are stored in thousandths: 7,000 - 3,600 = 3,400.
        assert (
            after_return_by_warehouse[warehouse.json()["id"]]["on_hand_quantity_milli"]
            == 3400
        )

        # Two concurrent partial receipts compete for the same remaining
        # purchase-order quantity. Only one 600/1,000 receipt may be recorded.
        receipt_rfq = client.post("/api/commercial/rfqs", headers=headers, json={
            "company_id": company,
            "rfq_number": "STOCK-RECEIPT-RACE-RFQ-" + suffix,
            "title": "Concurrent receipt capacity",
            "supplier_ids": [supplier.json()["id"]],
        })
        assert receipt_rfq.status_code == 201, receipt_rfq.text
        receipt_quote = client.post(
            f"/api/commercial/rfqs/{receipt_rfq.json()['id']}/quotations?company_id={company}",
            headers=headers,
            json={
                "supplier_id": supplier.json()["id"],
                "amount_minor": 1200,
                "currency": "IRR",
                "delivery_days": 3,
            },
        )
        assert receipt_quote.status_code == 201, receipt_quote.text
        receipt_order = client.post("/api/commercial/purchase-orders", headers=headers, json={
            "company_id": company,
            "po_number": "STOCK-RECEIPT-RACE-PO-" + suffix,
            "quotation_id": receipt_quote.json()["id"],
            "award_reason": "ØªØ·Ø¨ÛÙ Ú©ÛÙÛØª Ù Ø²ÙØ§Ù ØªØ­ÙÛÙ Ø¨Ø§ ÙÛØ§Ø² Ø§ÙØ¨Ø§Ø±",
        })
        assert receipt_order.status_code == 201, receipt_order.text
        receipt_line = client.post(
            f"/api/commercial/purchase-orders/{receipt_order.json()['id']}/items",
            headers=headers,
            json={
                "company_id": company,
                "item_number": "RACE-1",
                "quantity_milli": 1000,
                "unit_price_minor": 1200,
                "stock_item_id": item.json()["id"],
                "stock_item_unit_id": conversion.json()["id"],
            },
        )
        assert receipt_line.status_code == 201, receipt_line.text
        receipt_issue = client.post(
            f"/api/commercial/purchase-orders/{receipt_order.json()['id']}/issue?company_id={company}",
            headers=headers,
        )
        assert receipt_issue.status_code == 200, receipt_issue.text

        receipt_race_payloads = [
            {
                "company_id": company,
                "warehouse_id": warehouse.json()["id"],
                "receipt_number": "STOCK-RACE-GRN-A-" + suffix,
                "amount_minor": 720,
                "notes": "Concurrent partial receipt capacity test",
                "items": [{
                    "order_item_id": receipt_line.json()["id"],
                    "quantity_milli": 600,
                }],
            },
            {
                "company_id": company,
                "warehouse_id": warehouse.json()["id"],
                "receipt_number": "STOCK-RACE-GRN-B-" + suffix,
                "amount_minor": 720,
                "notes": "Concurrent partial receipt capacity test",
                "items": [{
                    "order_item_id": receipt_line.json()["id"],
                    "quantity_milli": 600,
                }],
            },
        ]
        receipt_race_barrier = Barrier(2)
        receipt_url = (
            f"/api/commercial/purchase-orders/{receipt_order.json()['id']}/receipts"
        )

        def post_racing_receipt(payload):
            receipt_race_barrier.wait(timeout=10)
            return client.post(receipt_url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            receipt_futures = [
                executor.submit(post_racing_receipt, payload)
                for payload in receipt_race_payloads
            ]
            receipt_responses = [future.result(timeout=30) for future in receipt_futures]

        receipt_statuses = sorted(response.status_code for response in receipt_responses)
        assert receipt_statuses == [201, 409], [
            (response.status_code, response.text) for response in receipt_responses
        ]
        saved_receipts = client.get(
            f"/api/commercial/purchase-orders/{receipt_order.json()['id']}/receipts?company_id={company}",
            headers=headers,
        )
        assert saved_receipts.status_code == 200, saved_receipts.text
        assert len(saved_receipts.json()) == 1
        assert saved_receipts.json()[0]["items"][0]["quantity_milli"] == 600

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            rls = admin.execute(
                """SELECT relname,relrowsecurity,relforcerowsecurity FROM pg_class
                   WHERE oid=ANY(ARRAY['public.stock_units'::regclass,
                                       'public.stock_items'::regclass,
                                       'public.stock_item_units'::regclass,
                                       'public.stock_transfers'::regclass,
                                       'public.stock_transfer_items'::regclass])"""
            ).fetchall()
            assert len(rls) == 5
            assert all(row[1] and row[2] for row in rls)
            with pytest.raises(psycopg.errors.CheckViolation):
                with admin.transaction():
                    admin.execute(
                        """UPDATE purchase_order_receipt_items
                           SET quality_status='rejected',quality_note='direct SQL reclassification',
                               quality_inspected_by='postgres-test',quality_inspected_at=CURRENT_TIMESTAMP
                           WHERE id=%s""",
                        (quality_item_id,),
                    )
            with pytest.raises(psycopg.errors.CheckViolation):
                with admin.transaction():
                    raw_return = admin.execute(
                        """INSERT INTO purchase_order_returns(
                               order_id,receipt_id,return_number,amount_minor,reason
                           ) VALUES(%s,%s,%s,%s,%s) RETURNING id""",
                        (order.json()["id"],receipt.json()["receipt"]["id"],
                         "RAW-RETURN-OVER-" + suffix,840,"direct SQL over-return guard"),
                    ).fetchone()[0]
                    admin.execute(
                        """INSERT INTO purchase_order_return_items(
                               order_id,return_id,receipt_item_id,quantity_milli,amount_minor
                           ) VALUES(%s,%s,%s,%s,%s)""",
                        (order.json()["id"],raw_return,quality_item_id,700,840),
                    )
            with pytest.raises(psycopg.errors.CheckViolation):
                with admin.transaction():
                    raw_transfer = admin.execute(
                        """INSERT INTO stock_transfers(
                               company_id,transfer_number,source_warehouse_id,destination_warehouse_id
                           ) VALUES(%s,%s,%s,%s) RETURNING id""",
                        (company,"RAW-OVER-"+suffix,warehouse.json()["id"],destination.json()["id"]),
                    ).fetchone()[0]
                    admin.execute(
                        """INSERT INTO stock_transfer_items(
                               company_id,transfer_id,stock_item_id,sku_snapshot,name_snapshot,unit_snapshot,quantity_milli
                           ) VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                        (company,raw_transfer,item.json()["id"],item.json()["sku"],item.json()["name"],"PCS",15001),
                    )
            with pytest.raises(psycopg.errors.CheckViolation):
                admin.execute(
                    "UPDATE purchase_order_items SET company_id=%s WHERE id=%s",
                    (other_company, line.json()["id"]),
                )

def test_postgres_contract_catalog_pagination_and_company_scope(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-contract-catalog-" + uuid.uuid4().hex[:12]
    other_company = company + "-other"
    email = f"contract-catalog-{uuid.uuid4().hex[:8]}@example.com"
    password = "Contract-Catalog-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(email, "Contract Catalog Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        created_ids = []
        for index in range(5):
            created = client.post("/api/contracts", headers=headers, json={
                "company_id": company,
                "contract_number": f"PG-CATALOG-{index:03d}-" + uuid.uuid4().hex[:4],
                "title": f"PostgreSQL contract catalog {index}",
                "contract_type": "service" if index < 3 else "goods_purchase",
            })
            assert created.status_code == 201, created.text
            created_ids.append(created.json()["id"])

        first = client.get(
            f"/api/contracts?company_id={company}&limit=2&offset=0", headers=headers
        )
        assert first.status_code == 200, first.text
        assert first.headers["x-total-count"] == "5"
        assert first.headers["x-page-limit"] == "2"
        assert first.headers["x-page-offset"] == "0"
        assert first.headers["x-has-more"] == "true"
        assert [row["id"] for row in first.json()] == sorted(created_ids, reverse=True)[:2]

        second = client.get(
            f"/api/contracts?company_id={company}&limit=2&offset=2", headers=headers
        )
        assert second.status_code == 200, second.text
        assert second.headers["x-total-count"] == "5"
        assert second.headers["x-has-more"] == "true"

        filtered = client.get(
            f"/api/contracts?company_id={company}&contract_type=service&limit=1", headers=headers
        )
        assert filtered.status_code == 200, filtered.text
        assert filtered.headers["x-total-count"] == "3"
        assert all(row["contract_type"] == "service" for row in filtered.json())

        assert client.get(
            f"/api/contracts?company_id={company}&limit=0", headers=headers
        ).status_code == 422
        assert client.get(
            f"/api/contracts?company_id={other_company}&limit=1", headers=headers
        ).status_code == 403


def test_postgres_template_catalog_pagination_published_snapshot_and_privileged_read_audit(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-template-catalog-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    accounts = {
        "author": (f"catalog-author-{suffix}@example.com", "Catalog-Author-Password-2026!", "specialist"),
        "approver": (f"catalog-approver-{suffix}@example.com", "Catalog-Approver-Password-2026!", "manager"),
        "publisher": (f"catalog-publisher-{suffix}@example.com", "Catalog-Publisher-Password-2026!", "senior_manager"),
        "viewer": (f"catalog-viewer-{suffix}@example.com", "Catalog-Viewer-Password-2026!", "user"),
    }

    with TestClient(app) as client:
        tokens = {}
        for role, (email, password, membership_role) in accounts.items():
            create_user_membership(email, role.title(), password, company, membership_role)
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200, login.text
            tokens[role] = {"Authorization": "Bearer " + login.json()["access_token"]}

        def create_published_template(code, name, body):
            created = client.post(
                "/api/templates",
                headers=tokens["author"],
                json={
                    "company_id": company,
                    "code": code,
                    "name": name,
                    "body": body,
                    "category": "Ø®Ø¯ÙØ§Øª",
                },
            )
            assert created.status_code == 201, created.text
            template_id = created.json()["id"]
            submitted = client.post(
                f"/api/templates/{template_id}/submit?company_id={company}",
                headers=tokens["author"],
            )
            assert submitted.status_code == 200, submitted.text
            approved = client.post(
                f"/api/templates/{template_id}/approve?company_id={company}",
                headers=tokens["approver"],
            )
            assert approved.status_code == 200, approved.text
            published = client.post(
                f"/api/templates/{template_id}/publish?company_id={company}",
                headers=tokens["publisher"],
            )
            assert published.status_code == 200, published.text
            return template_id

        first_id = create_published_template(
            "PG-CATALOG-SRV-A-" + suffix,
            "Published service A",
            "Published body A",
        )
        second_id = create_published_template(
            "PG-CATALOG-SRV-B-" + suffix,
            "Published service B",
            "Published body B",
        )

        revision = client.post(
            f"/api/templates/{first_id}/revisions?company_id={company}",
            headers=tokens["author"],
            json={
                "name": "Unpublished working revision A",
                "body": "Draft body that must not leak",
                "category": "Ù¾ÛØ´âÙÙÛØ³",
            },
        )
        assert revision.status_code == 201, revision.text

        draft = client.post(
            "/api/templates",
            headers=tokens["author"],
            json={
                "company_id": company,
                "code": "PG-CATALOG-DRAFT-" + suffix,
                "name": "Unpublished draft",
                "body": "Unpublished draft body",
                "category": "Ø®Ø¯ÙØ§Øª",
            },
        )
        assert draft.status_code == 201, draft.text

        first_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=0",
            headers=tokens["viewer"],
        )
        assert first_page.status_code == 200, first_page.text
        assert first_page.headers["x-total-count"] == "2"
        assert first_page.headers["x-page-limit"] == "1"
        assert first_page.headers["x-page-offset"] == "0"
        assert first_page.headers["x-has-more"] == "true"
        assert len(first_page.json()) == 1
        first = first_page.json()[0]
        assert first["id"] == first_id
        assert first["name"] == "Published service A"
        assert first["body"] == "Published body A"
        assert first["current_version"] == 1
        assert first["current_version_status"] == "PUBLISHED"
        assert "Draft body that must not leak" not in str(first)
        assert "Unpublished working revision A" not in str(first)
        assert "Unpublished draft" not in str(first)

        second_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=1",
            headers=tokens["viewer"],
        )
        assert second_page.status_code == 200, second_page.text
        assert second_page.headers["x-total-count"] == "2"
        assert second_page.headers["x-has-more"] == "false"
        assert len(second_page.json()) == 1
        assert second_page.json()[0]["id"] == second_id
        assert second_page.json()[0]["body"] == "Published body B"

        assert client.get(
            f"/api/templates?company_id={company}&limit=0",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            f"/api/templates?company_id={company}&limit=1001",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            f"/api/templates?company_id={company}&offset=-1",
            headers=tokens["viewer"],
        ).status_code == 422
        assert client.get(
            "/api/templates?company_id=pg-another-company",
            headers=tokens["viewer"],
        ).status_code == 403

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            viewer_events = admin.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=%s AND action='template.catalog_read' AND actor_id=%s""",
                (company, accounts["viewer"][0]),
            ).fetchone()[0]
        assert viewer_events == 0

        privileged_page = client.get(
            f"/api/templates?company_id={company}&limit=1&offset=0",
            headers=tokens["author"],
        )
        assert privileged_page.status_code == 200, privileged_page.text
        assert privileged_page.headers["x-total-count"] == "3"
        assert privileged_page.headers["x-has-more"] == "true"

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            audit_row = admin.execute(
                """SELECT actor_id,entity_type,entity_id,action,details_json
                   FROM audit_events
                   WHERE company_id=%s AND action='template.catalog_read'
                   ORDER BY id DESC LIMIT 1""",
                (company,),
            ).fetchone()
        assert audit_row[0] == accounts["author"][0]
        assert audit_row[1] == "contract_template_catalog"
        assert audit_row[2] == "list"
        assert audit_row[3] == "template.catalog_read"
        assert '"includes_working_versions":true' in audit_row[4]
        assert '"total_count":3' in audit_row[4]
        assert "Published body A" not in audit_row[4]
        assert "Draft body that must not leak" not in audit_row[4]


def test_postgres_commercial_catalog_pagination_and_company_scope(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-commercial-catalog-" + uuid.uuid4().hex[:12]
    other_company = company + "-other"
    email = f"commercial-catalog-{uuid.uuid4().hex[:8]}@example.com"
    password = "Commercial-Catalog-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(email, "Commercial Catalog Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        supplier_ids = []
        rfq_ids = []
        order_ids = []
        for index in range(3):
            supplier = client.post("/api/commercial/suppliers", headers=headers, json={
                "company_id": company,
                "supplier_code": f"PG-CAT-{index:02d}-" + uuid.uuid4().hex[:4],
                "name": f"PG Commercial Catalog Supplier {index:02d}",
            })
            assert supplier.status_code == 201, supplier.text
            supplier_id = supplier.json()["id"]
            supplier_ids.append(supplier_id)

            rfq = client.post("/api/commercial/rfqs", headers=headers, json={
                "company_id": company,
                "rfq_number": f"PG-RFQ-{index:02d}-" + uuid.uuid4().hex[:4],
                "title": f"PG Commercial Catalog RFQ {index:02d}",
                "supplier_ids": [supplier_id],
            })
            assert rfq.status_code == 201, rfq.text
            rfq_id = rfq.json()["id"]
            rfq_ids.append(rfq_id)

            quotation = client.post(
                f"/api/commercial/rfqs/{rfq_id}/quotations?company_id={company}",
                headers=headers,
                json={
                    "supplier_id": supplier_id,
                    "amount_minor": 2000 + index,
                    "currency": "IRR",
                    "delivery_days": 7 + index,
                },
            )
            assert quotation.status_code == 201, quotation.text
            order = client.post("/api/commercial/purchase-orders", headers=headers, json={
                "company_id": company,
                "po_number": f"PG-CAT-PO-{index:02d}-" + uuid.uuid4().hex[:4],
                "quotation_id": quotation.json()["id"],
                "award_reason": "ØªØ·Ø¨ÛÙ ÙÙÛ Ù Ø§ÙØªØµØ§Ø¯Û Ø¨Ø±Ø§Û Ø¢Ø²ÙÙÙ ØµÙØ­ÙâØ¨ÙØ¯Û",
            })
            assert order.status_code == 201, order.text
            order_ids.append(order.json()["id"])

        for path, expected_ids in (
            ("suppliers", sorted(supplier_ids)[1:]),
            ("rfqs", sorted(rfq_ids, reverse=True)[1:]),
            ("purchase-orders", sorted(order_ids, reverse=True)[1:]),
        ):
            page = client.get(
                f"/api/commercial/{path}?company_id={company}&limit=1&offset=1",
                headers=headers,
            )
            assert page.status_code == 200, page.text
            assert page.headers["x-total-count"] == "3"
            assert page.headers["x-page-limit"] == "1"
            assert page.headers["x-page-offset"] == "1"
            assert page.headers["x-has-more"] == "true"
            assert [row["id"] for row in page.json()] == expected_ids[:1]

            invalid = client.get(
                f"/api/commercial/{path}?company_id={company}&limit=0",
                headers=headers,
            )
            assert invalid.status_code == 422

            foreign = client.get(
                f"/api/commercial/{path}?company_id={other_company}&limit=1",
                headers=headers,
            )
            assert foreign.status_code == 403

def test_postgres_stock_movement_races_serialize_return_transfer_and_quality_transfer(monkeypatch):
    """Return/transfer and quality/transfer races must share the warehouse lock."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-stock-cross-race-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    email = f"stock-cross-race-{suffix}@example.com"
    password = "Postgres-Stock-Cross-Race-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(email, "Stock Cross-Race Manager", password, company, "manager")
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        pieces = client.post("/api/commercial/stock-units", headers=headers, json={
            "company_id": company, "code": "PCS", "name": "Ø¹Ø¯Ø¯", "dimension": "count"
        })
        assert pieces.status_code == 201, pieces.text
        supplier = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company, "supplier_code": "CROSS-RACE-SUP-" + suffix,
            "name": "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ",
        })
        assert supplier.status_code == 201, supplier.text
        source = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "CROSS-RACE-SOURCE-" + suffix,
            "name": "Ø§ÙØ¨Ø§Ø± ÙØ¨Ø¯Ø£ Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ",
        })
        destination = client.post("/api/commercial/warehouses", headers=headers, json={
            "company_id": company, "warehouse_code": "CROSS-RACE-DEST-" + suffix,
            "name": "Ø§ÙØ¨Ø§Ø± ÙÙØµØ¯ Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ",
        })
        assert source.status_code == destination.status_code == 201

        # Synchronize only the two cross-operation stock races at the real
        # warehouse-lock boundary. Idempotency barriers below intentionally
        # remain at request entry because they test same-key replay instead.
        original_inventory_lock = commercial_module._lock_inventory_warehouses
        source_warehouse_id = int(source.json()["id"])
        active_lock_barrier: Barrier | None = None

        def synchronized_inventory_lock(db, lock_company_id, warehouse_ids):
            barrier = active_lock_barrier
            if (
                barrier is not None
                and lock_company_id == company
                and source_warehouse_id in {int(value) for value in warehouse_ids}
            ):
                barrier.wait(timeout=10)
            return original_inventory_lock(db, lock_company_id, warehouse_ids)

        monkeypatch.setattr(
            commercial_module, "_lock_inventory_warehouses", synchronized_inventory_lock
        )

        def create_accepted_receipt(sku_suffix: str, idempotency_key: str | None = None):
            stock_item = client.post("/api/commercial/stock-items", headers=headers, json={
                "company_id": company,
                "sku": "CROSS-RACE-" + sku_suffix + "-" + suffix,
                "name": "Ú©Ø§ÙØ§Û Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ " + sku_suffix,
                "base_unit_id": pieces.json()["id"],
            })
            assert stock_item.status_code == 201, stock_item.text
            rfq = client.post("/api/commercial/rfqs", headers=headers, json={
                "company_id": company,
                "rfq_number": "CROSS-RACE-RFQ-" + sku_suffix + "-" + suffix,
                "title": "Ø¢Ø²ÙÙÙ Ø±ÙØ§Ø¨Øª Ú¯Ø±Ø¯Ø´ ÙÙØ¬ÙØ¯Û",
                "supplier_ids": [supplier.json()["id"]],
            })
            assert rfq.status_code == 201, rfq.text
            quotation = client.post(
                f"/api/commercial/rfqs/{rfq.json()['id']}/quotations?company_id={company}",
                headers=headers,
                json={
                    "supplier_id": supplier.json()["id"],
                    "amount_minor": 1000,
                    "currency": "IRR",
                    "delivery_days": 3,
                },
            )
            assert quotation.status_code == 201, quotation.text
            order = client.post("/api/commercial/purchase-orders", headers=headers, json={
                "company_id": company,
                "po_number": "CROSS-RACE-PO-" + sku_suffix + "-" + suffix,
                "quotation_id": quotation.json()["id"],
                "award_reason": "ØªØ·Ø¨ÛÙ ÙØ´Ø®ØµØ§Øª Ø³ÙØ§Ø±Ø´ Ø¨Ø§ Ù¾ÛØ´ÙÙØ§Ø¯ ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù",
            })
            assert order.status_code == 201, order.text
            order_item = client.post(
                f"/api/commercial/purchase-orders/{order.json()['id']}/items",
                headers=headers,
                json={
                    "company_id": company,
                    "item_number": "1",
                    "quantity_milli": 10000,
                    "unit_price_minor": 100,
                    "stock_item_id": stock_item.json()["id"],
                },
            )
            assert order_item.status_code == 201, order_item.text
            issued = client.post(
                f"/api/commercial/purchase-orders/{order.json()['id']}/issue?company_id={company}",
                headers=headers,
            )
            assert issued.status_code == 200, issued.text
            receipt_url = f"/api/commercial/purchase-orders/{order.json()['id']}/receipts"
            receipt_payload = {
                "company_id": company,
                "warehouse_id": source.json()["id"],
                "receipt_number": "CROSS-RACE-GRN-" + sku_suffix + "-" + suffix,
                "amount_minor": 1000,
                "notes": "Concurrent receipt idempotency regression",
                "items": [{"order_item_id": order_item.json()["id"], "quantity_milli": 10000}],
            }
            if idempotency_key:
                receipt_headers = {
                    **headers,
                    "Idempotency-Key": idempotency_key,
                }
                receipt_barrier = Barrier(2)

                def post_receipt_idempotently():
                    receipt_barrier.wait(timeout=10)
                    return client.post(receipt_url, headers=receipt_headers, json=receipt_payload)

                with ThreadPoolExecutor(max_workers=2) as executor:
                    receipt_futures = [
                        executor.submit(post_receipt_idempotently),
                        executor.submit(post_receipt_idempotently),
                    ]
                    receipt_responses = [future.result(timeout=30) for future in receipt_futures]
                assert [response.status_code for response in receipt_responses] == [201, 201], [
                    (response.status_code, response.text) for response in receipt_responses
                ]
                assert receipt_responses[0].json() == receipt_responses[1].json()
                assert sum(
                    response.headers.get("idempotency-replayed") == "true"
                    for response in receipt_responses
                ) == 1
                receipt = receipt_responses[0]
                mismatch_receipt = client.post(
                    receipt_url,
                    headers=receipt_headers,
                    json={**receipt_payload, "notes": "different receipt request"},
                )
                assert mismatch_receipt.status_code == 409, mismatch_receipt.text
                receipt_register = client.get(
                    f"/api/commercial/purchase-orders/{order.json()['id']}/receipts?company_id={company}",
                    headers=headers,
                )
                assert receipt_register.status_code == 200, receipt_register.text
                assert sum(
                    item["receipt_number"] == receipt_payload["receipt_number"]
                    for item in receipt_register.json()
                ) == 1
            else:
                receipt = client.post(receipt_url, headers=headers, json=receipt_payload)
                assert receipt.status_code == 201, receipt.text
            receipt_item_id = receipt.json()["items"][0]["id"]
            accepted = client.patch(
                f"/api/commercial/purchase-orders/{order.json()['id']}/receipts/"
                f"{receipt.json()['receipt']['id']}/items/{receipt_item_id}/quality",
                headers=headers,
                json={"company_id": company, "quality_status": "accepted", "note": "Ø¨Ø§Ø²Ø±Ø³Û Ù¾Ø§ÛÙ Ø§ÙØ¬Ø§Ù Ø´Ø¯"},
            )
            assert accepted.status_code == 200, accepted.text
            return {
                "stock_item": stock_item.json(),
                "order": order.json(),
                "receipt": receipt.json()["receipt"],
                "receipt_item_id": receipt_item_id,
            }

        # Race A: a return and an internal transfer each try to consume 7,000
        # of the same 10,000 accepted units. Exactly one may commit.
        returned_stock = create_accepted_receipt(
            "RETURN-TRANSFER",
            idempotency_key="postgres-purchase-receipt-" + suffix,
        )
        return_url = (
            f"/api/commercial/purchase-orders/{returned_stock['order']['id']}"
            f"/receipts/{returned_stock['receipt']['id']}/returns"
        )
        transfer_payload = {
            "company_id": company,
            "transfer_number": "CROSS-RACE-TRANSFER-RT-" + suffix,
            "source_warehouse_id": source.json()["id"],
            "destination_warehouse_id": destination.json()["id"],
            "items": [{"stock_item_id": returned_stock["stock_item"]["id"], "quantity_milli": 7000}],
        }
        return_payload = {
            "company_id": company,
            "return_number": "CROSS-RACE-RETURN-RT-" + suffix,
            "amount_minor": 700,
            "reason": "Ø±ÙØ§Ø¨Øª ÙØ±Ø¬ÙØ¹Û ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ø¨Ø§ Ø§ÙØªÙØ§Ù Ø¯Ø§Ø®ÙÛ",
            "items": [{"receipt_item_id": returned_stock["receipt_item_id"], "quantity_milli": 7000}],
        }
        def post_return_race():
            return client.post(return_url, headers=headers, json=return_payload)

        def post_transfer_race():
            return client.post("/api/commercial/stock-transfers", headers=headers, json=transfer_payload)

        active_lock_barrier = Barrier(2)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                return_future = executor.submit(post_return_race)
                transfer_future = executor.submit(post_transfer_race)
                return_response = return_future.result(timeout=30)
                transfer_response = transfer_future.result(timeout=30)
        finally:
            active_lock_barrier = None

        assert sorted((return_response.status_code, transfer_response.status_code)) == [201, 409], (
            return_response.status_code, return_response.text,
            transfer_response.status_code, transfer_response.text,
        )
        inventory = client.get(f"/api/commercial/inventory?company_id={company}", headers=headers)
        assert inventory.status_code == 200, inventory.text
        rows = {row["warehouse_id"]: row for row in inventory.json()
                if row["stock_item_id"] == returned_stock["stock_item"]["id"]}
        assert rows[source.json()["id"]]["on_hand_quantity_milli"] == 3000
        destination_after_race = rows.get(destination.json()["id"], {})
        assert destination_after_race.get("on_hand_quantity_milli", 0) == (
            7000 if transfer_response.status_code == 201 else 0
        )
        saved_returns = client.get(
            f"/api/commercial/purchase-orders/{returned_stock['order']['id']}/returns?company_id={company}",
            headers=headers,
        )
        assert saved_returns.status_code == 200, saved_returns.text
        assert len(saved_returns.json()) == (1 if return_response.status_code == 201 else 0)

        # Concurrent supplier-return submissions with one key must create a
        # single financial return and one inventory movement.
        idempotent_return_payload = {
            "company_id": company,
            "return_number": "CROSS-RACE-IDEMPOTENT-RETURN-" + suffix,
            "amount_minor": 50,
            "reason": "Concurrent idempotent supplier return",
            "items": [{"receipt_item_id": returned_stock["receipt_item_id"], "quantity_milli": 500}],
        }
        return_idempotency_headers = {
            **headers,
            "Idempotency-Key": "postgres-supplier-return-" + suffix,
        }
        return_idempotency_barrier = Barrier(2)

        def post_idempotent_return():
            return_idempotency_barrier.wait(timeout=10)
            return client.post(
                return_url,
                headers=return_idempotency_headers,
                json=idempotent_return_payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            return_futures = [
                executor.submit(post_idempotent_return),
                executor.submit(post_idempotent_return),
            ]
            idempotent_return_responses = [future.result(timeout=30) for future in return_futures]

        assert [response.status_code for response in idempotent_return_responses] == [201, 201], [
            (response.status_code, response.text) for response in idempotent_return_responses
        ]
        assert idempotent_return_responses[0].json() == idempotent_return_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in idempotent_return_responses
        ) == 1
        saved_returns_after_idempotency = client.get(
            f"/api/commercial/purchase-orders/{returned_stock['order']['id']}/returns?company_id={company}",
            headers=headers,
        )
        assert saved_returns_after_idempotency.status_code == 200
        assert sum(
            row["return_number"] == idempotent_return_payload["return_number"]
            for row in saved_returns_after_idempotency.json()
        ) == 1
        mismatched_return = client.post(
            return_url,
            headers=return_idempotency_headers,
            json={**idempotent_return_payload, "reason": "different request body"},
        )
        assert mismatched_return.status_code == 409, mismatched_return.text

        # Reuse of the same key and payload under concurrent delivery must create
        # only one transfer; the second caller receives the committed first response.
        idempotent_transfer_payload = {
            "company_id": company,
            "transfer_number": "CROSS-RACE-IDEMPOTENT-" + suffix,
            "source_warehouse_id": source.json()["id"],
            "destination_warehouse_id": destination.json()["id"],
            "notes": "Concurrent idempotency regression",
            "items": [{
                "stock_item_id": returned_stock["stock_item"]["id"],
                "quantity_milli": 1000,
            }],
        }
        idempotency_headers = {
            **headers,
            "Idempotency-Key": "postgres-stock-transfer-" + suffix,
        }
        idempotency_barrier = Barrier(2)

        def post_idempotent_transfer():
            idempotency_barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/stock-transfers",
                headers=idempotency_headers,
                json=idempotent_transfer_payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            idempotency_results = [
                executor.submit(post_idempotent_transfer),
                executor.submit(post_idempotent_transfer),
            ]
            idempotency_responses = [future.result(timeout=30) for future in idempotency_results]

        assert [response.status_code for response in idempotency_responses] == [201, 201], [
            (response.status_code, response.text) for response in idempotency_responses
        ]
        assert idempotency_responses[0].json() == idempotency_responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in idempotency_responses
        ) == 1
        transfer_register = client.get(
            f"/api/commercial/stock-transfers?company_id={company}", headers=headers
        )
        assert transfer_register.status_code == 200, transfer_register.text
        assert sum(
            row["transfer_number"] == idempotent_transfer_payload["transfer_number"]
            for row in transfer_register.json()
        ) == 1
        mismatched_transfer = client.post(
            "/api/commercial/stock-transfers",
            headers=idempotency_headers,
            json={**idempotent_transfer_payload, "notes": "different request body"},
        )
        assert mismatched_transfer.status_code == 409, mismatched_transfer.text

        # Race B: an accepted receipt line is reclassified as rejected while a
        # transfer tries to remove 7,000 units. The shared warehouse lock must
        # make the result all-or-nothing in either order.
        quality_stock = create_accepted_receipt("QUALITY-TRANSFER")
        quality_url = (
            f"/api/commercial/purchase-orders/{quality_stock['order']['id']}"
            f"/receipts/{quality_stock['receipt']['id']}/items/{quality_stock['receipt_item_id']}/quality"
        )
        quality_payload = {
            "company_id": company,
            "quality_status": "rejected",
            "note": "Ø±Ø¯ Ø¯Ø± Ø¢Ø²ÙÙÙ Ø±ÙØ§Ø¨Øª Ø¨Ø§ Ø§ÙØªÙØ§Ù",
        }
        quality_transfer_payload = {
            "company_id": company,
            "transfer_number": "CROSS-RACE-TRANSFER-QT-" + suffix,
            "source_warehouse_id": source.json()["id"],
            "destination_warehouse_id": destination.json()["id"],
            "items": [{"stock_item_id": quality_stock["stock_item"]["id"], "quantity_milli": 7000}],
        }
        def reject_quality_race():
            return client.patch(quality_url, headers=headers, json=quality_payload)

        def post_quality_transfer_race():
            return client.post(
                "/api/commercial/stock-transfers", headers=headers, json=quality_transfer_payload
            )

        active_lock_barrier = Barrier(2)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                quality_future = executor.submit(reject_quality_race)
                quality_transfer_future = executor.submit(post_quality_transfer_race)
                quality_response = quality_future.result(timeout=30)
                quality_transfer_response = quality_transfer_future.result(timeout=30)
        finally:
            active_lock_barrier = None

        assert (quality_response.status_code, quality_transfer_response.status_code) in {
            (200, 409), (409, 201)
        }, (
            quality_response.status_code, quality_response.text,
            quality_transfer_response.status_code, quality_transfer_response.text,
        )
        quality_inventory = client.get(
            f"/api/commercial/inventory?company_id={company}", headers=headers
        )
        assert quality_inventory.status_code == 200, quality_inventory.text
        quality_rows = {row["warehouse_id"]: row for row in quality_inventory.json()
                        if row["stock_item_id"] == quality_stock["stock_item"]["id"]}
        if quality_response.status_code == 200:
            assert quality_transfer_response.status_code == 409
            assert quality_rows[source.json()["id"]]["on_hand_quantity_milli"] == 0
            assert quality_rows[source.json()["id"]]["rejected_quantity_milli"] == 10000
            assert destination.json()["id"] not in quality_rows
        else:
            assert quality_response.status_code == 409
            assert quality_transfer_response.status_code == 201
            assert quality_rows[source.json()["id"]]["on_hand_quantity_milli"] == 3000
            assert quality_rows[source.json()["id"]]["transferred_out_quantity_milli"] == 7000
            assert quality_rows[destination.json()["id"]]["on_hand_quantity_milli"] == 7000

def test_postgres_deadlock_is_detected_and_translated_without_transaction_replay():
    """Opposing advisory locks produce one deadlock victim, translated after rollback."""
    lock_a = int(uuid.uuid4().int & ((1 << 63) - 1))
    lock_b = (lock_a + 1) & ((1 << 63) - 1)
    barrier = Barrier(2)

    def acquire_in_opposite_order(first_lock: int, second_lock: int):
        try:
            with connect() as db:
                db.execute("SET LOCAL statement_timeout = '12s'")
                db.execute("SELECT pg_advisory_xact_lock(?)", (first_lock,))
                barrier.wait(timeout=10)
                db.execute("SELECT pg_advisory_xact_lock(?)", (second_lock,))
            return ("committed", None)
        except TransientTransactionError as exc:
            return ("aborted", exc.sqlstate)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(acquire_in_opposite_order, lock_a, lock_b)
        second = executor.submit(acquire_in_opposite_order, lock_b, lock_a)
        outcomes = [first.result(timeout=20), second.result(timeout=20)]

    assert sorted(outcome[0] for outcome in outcomes) == ["aborted", "committed"]
    aborted = next(outcome for outcome in outcomes if outcome[0] == "aborted")
    assert aborted[1] == "40P01"

def test_postgres_rfq_creation_idempotency_serializes_concurrent_same_key_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-rfq-idempotency-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"rfq-idempotency-{suffix}@example.com"
    password = "Postgres-RFQ-Idempotency-Password-2026!"

    with TestClient(app) as client:
        user_id = create_user_membership(
            email, "RFQ Idempotency Specialist", password, company, "specialist"
        )
        login = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        supplier = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "RFQ-IDEM-" + suffix,
                "name": "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ø¢Ø²ÙÙÙ ØªÚ©Ø±Ø§Ø±Ù¾Ø°ÛØ±Û",
            },
        )
        assert supplier.status_code == 201, supplier.text
        payload = {
            "company_id": company,
            "rfq_number": "RFQ-IDEM-" + suffix,
            "title": "Ø§Ø³ØªØ¹ÙØ§Ù ÙÙâØ²ÙØ§Ù Ø¨Ø§ Ú©ÙÛØ¯ ÛÚ©Ø³Ø§Ù",
            "description": "PostgreSQL same-key concurrency",
            "supplier_ids": [supplier.json()["id"]],
        }
        request_headers = {
            **headers,
            "Idempotency-Key": "postgres-rfq-idempotency-" + suffix,
        }
        barrier = Barrier(2)

        def create_same_rfq():
            barrier.wait(timeout=10)
            return client.post(
                "/api/commercial/rfqs",
                headers=request_headers,
                json=payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(create_same_rfq),
                executor.submit(create_same_rfq),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/commercial/rfqs",
            headers=request_headers,
            json={**payload, "description": "different payload"},
        )
        assert mismatch.status_code == 409, mismatch.text

        register = client.get(
            f"/api/commercial/rfqs?company_id={company}",
            headers=headers,
        )
        assert register.status_code == 200, register.text
        assert sum(
            row["rfq_number"] == payload["rfq_number"]
            for row in register.json()
        ) == 1
        with connect() as db:
            set_authenticated_user_context(db, user_id)
            _set_signed_business_context(db, company, user_id)
            invitation_count = db.execute(
                """SELECT COUNT(*) AS total FROM rfq_invitations i
                   JOIN rfqs r ON r.id=i.rfq_id
                   WHERE r.company_id=? AND r.rfq_number=?""",
                (company, payload["rfq_number"]),
            ).fetchone()["total"]
        assert invitation_count == 1

def test_postgres_rfq_quotation_idempotency_serializes_concurrent_same_key_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-quote-idempotency-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"quote-idempotency-{suffix}@example.com"
    password = "Postgres-Quote-Idempotency-Password-2026!"

    with TestClient(app) as client:
        create_user_membership(
            email, "RFQ Quotation Specialist", password, company, "specialist"
        )
        login = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        supplier = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "QUOTE-IDEM-" + suffix,
                "name": "ØªØ£ÙÛÙâÚ©ÙÙØ¯Ù Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ Ù¾ÛØ´ÙÙØ§Ø¯",
            },
        )
        assert supplier.status_code == 201, supplier.text
        rfq = client.post(
            "/api/commercial/rfqs",
            headers=headers,
            json={
                "company_id": company,
                "rfq_number": "QUOTE-IDEM-RFQ-" + suffix,
                "title": "Ø§Ø³ØªØ¹ÙØ§Ù Ø¨Ø±Ø§Û Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§ÙÛ Ù¾ÛØ´ÙÙØ§Ø¯",
                "supplier_ids": [supplier.json()["id"]],
            },
        )
        assert rfq.status_code == 201, rfq.text

        quote_url = (
            f"/api/commercial/rfqs/{rfq.json()['id']}/quotations"
            f"?company_id={company}"
        )
        payload = {
            "supplier_id": supplier.json()["id"],
            "amount_minor": 175000,
            "currency": "IRR",
            "delivery_days": 7,
            "notes": "Concurrent same-key supplier quotation",
        }
        request_headers = {
            **headers,
            "Idempotency-Key": "postgres-quotation-idempotency-" + suffix,
        }
        barrier = Barrier(2)

        def submit_same_quotation():
            barrier.wait(timeout=10)
            return client.post(quote_url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit_same_quotation),
                executor.submit(submit_same_quotation),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            quote_url,
            headers=request_headers,
            json={**payload, "amount_minor": payload["amount_minor"] + 1},
        )
        assert mismatch.status_code == 409, mismatch.text

        comparison = client.get(
            f"/api/commercial/rfqs/{rfq.json()['id']}/comparison?company_id={company}",
            headers=headers,
        )
        assert comparison.status_code == 200, comparison.text
        quotations = comparison.json()["quotations"]
        assert len(quotations) == 1
        assert quotations[0]["supplier_id"] == supplier.json()["id"]
        assert quotations[0]["amount_minor"] == payload["amount_minor"]


def test_postgres_authenticated_account_can_change_password_and_revoke_all_sessions(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company_a = "pg-password-a-" + uuid.uuid4().hex[:8]
    company_b = "pg-password-b-" + uuid.uuid4().hex[:8]
    email = "pg-password-change-" + uuid.uuid4().hex[:8] + "@example.com"
    other_email = "pg-password-other-" + uuid.uuid4().hex[:8] + "@example.com"
    password = "Postgres-Original-Password-2026!"
    new_password = "Postgres-New-Password-2026!"

    with TestClient(app) as client:
        user_id = create_user_membership(
            email, "PostgreSQL Password User", password, company_a, "manager"
        )
        assert create_user_membership(
            email, "PostgreSQL Password User", password, company_b, "manager"
        ) == user_id
        create_user_membership(
            other_email,
            "Independent PostgreSQL User",
            "Independent-Postgres-Password-2026!",
            company_a,
            "user",
        )

        first = client.post("/api/auth/login", json={"email": email, "password": password})
        second = client.post("/api/auth/login", json={"email": email, "password": password})
        other = client.post(
            "/api/auth/login",
            json={
                "email": other_email,
                "password": "Independent-Postgres-Password-2026!",
            },
        )
        assert first.status_code == second.status_code == other.status_code == 200
        headers = {"Authorization": "Bearer " + first.json()["access_token"]}
        second_headers = {"Authorization": "Bearer " + second.json()["access_token"]}
        other_headers = {"Authorization": "Bearer " + other.json()["access_token"]}

        wrong = client.post(
            "/api/auth/change-password",
            headers=headers,
            json={
                "current_password": "Wrong-Postgres-Current-Password",
                "new_password": new_password,
            },
        )
        assert wrong.status_code == 401
        assert client.get("/api/auth/me", headers=second_headers).status_code == 200

        changed = client.post(
            "/api/auth/change-password",
            headers=headers,
            json={"current_password": password, "new_password": new_password},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["revoked_sessions"] == 2
        assert changed.json()["relogin_required"] is True
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        assert client.get("/api/auth/me", headers=second_headers).status_code == 401
        assert client.get("/api/auth/me", headers=other_headers).status_code == 200
        assert client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        ).status_code == 401

        fresh = client.post(
            "/api/auth/login",
            json={"email": email, "password": new_password},
        )
        assert fresh.status_code == 200, fresh.text
        fresh_headers = {"Authorization": "Bearer " + fresh.json()["access_token"]}

        audit_a = client.get(
            f"/api/audit?company_id={company_a}&limit=200",
            headers=fresh_headers,
        )
        audit_b = client.get(
            f"/api/audit?company_id={company_b}&limit=200",
            headers=fresh_headers,
        )
        assert audit_a.status_code == audit_b.status_code == 200
        rows = [
            event
            for event in audit_a.json() + audit_b.json()
            if event["entity_type"] == "user"
            and event["entity_id"] == str(user_id)
            and event["action"] == "auth.password_changed"
        ]
        assert sorted(row["company_id"] for row in rows) == sorted(
            [company_a, company_b]
        )
        assert len({row["correlation_id"] for row in rows}) == 1
        for row in rows:
            assert row["details"]["revoked_sessions"] == 2
            assert password not in str(row["details"])
            assert new_password not in str(row["details"])



def test_postgres_contract_approval_history_is_append_only(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-approval-ledger-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    creator_email = f"approval-creator-{suffix}@example.com"
    reviewer_email = f"approval-reviewer-{suffix}@example.com"
    creator_password = "Approval-Ledger-Creator-Password-2026!"
    reviewer_password = "Approval-Ledger-Reviewer-Password-2026!"

    create_user_membership(
        creator_email, "Approval Ledger Creator", creator_password, company, "manager"
    )
    reviewer_user_id = create_user_membership(
        reviewer_email, "Approval Ledger Reviewer", reviewer_password, company, "manager"
    )

    with TestClient(app) as client:
        creator_login = client.post(
            "/api/auth/login",
            json={"email": creator_email, "password": creator_password},
        )
        reviewer_login = client.post(
            "/api/auth/login",
            json={"email": reviewer_email, "password": reviewer_password},
        )
        assert creator_login.status_code == reviewer_login.status_code == 200
        creator_headers = {
            "Authorization": "Bearer " + creator_login.json()["access_token"]
        }
        reviewer_headers = {
            "Authorization": "Bearer " + reviewer_login.json()["access_token"]
        }

        contract = client.post(
            "/api/contracts",
            headers=creator_headers,
            json={
                "company_id": company,
                "contract_number": "APPROVAL-LEDGER-" + suffix,
                "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¢Ø²ÙÙÙ Ø³Ø§Ø¨ÙÙ ØªØ£ÛÛØ¯ ØºÛØ±ÙØ§Ø¨ÙâØªØºÛÛØ±",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}",
            headers=creator_headers,
        )
        assert submitted.status_code == 200, submitted.text

        approval = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=reviewer_headers,
            json={
                "stage": "legal",
                "approver_id": "ignored-authenticated-attribution",
                "decision": "approved",
                "comment": "ÙØ¸Ø± Ø§ÙÙÛÙ Ø¨Ø§Ø²Ø¨ÛÙ Ø­ÙÙÙÛ",
            },
        )
        assert approval.status_code == 200, approval.text

        # Inspect as the database administrator so PostgreSQL's row trigger is
        # exercised independently of the runtime role's revoked DML privileges.
        admin_url = os.environ["DATABASE_ADMIN_URL"]
        with psycopg.connect(admin_url) as admin:
            trigger_names = {
                row[0]
                for row in admin.execute(
                    """SELECT tgname FROM pg_trigger
                       WHERE tgrelid='public.contract_approvals'::regclass
                         AND NOT tgisinternal"""
                ).fetchall()
            }
            assert {
                "trg_contract_approvals_prevent_update",
                "trg_contract_approvals_prevent_delete",
            }.issubset(trigger_names)
            assert admin.execute(
                "SELECT has_table_privilege('holding_app','public.contract_approvals','UPDATE')"
            ).fetchone()[0] is False
            assert admin.execute(
                "SELECT has_table_privilege('holding_app','public.contract_approvals','DELETE')"
            ).fetchone()[0] is False

        with pytest.raises(psycopg.Error, match="contract approval history is immutable"):
            with psycopg.connect(admin_url) as admin:
                admin.execute(
                    """UPDATE public.contract_approvals
                       SET comment=%s WHERE contract_id=%s AND version_number=1""",
                    ("tampered approval comment", contract_id),
                )

        with pytest.raises(psycopg.Error, match="contract approval history is immutable"):
            with psycopg.connect(admin_url) as admin:
                admin.execute(
                    """DELETE FROM public.contract_approvals
                       WHERE contract_id=%s AND version_number=1""",
                    (contract_id,),
                )

        history = client.get(
            f"/api/contracts/{contract_id}/approvals?company_id={company}",
            headers=reviewer_headers,
        )
        assert history.status_code == 200, history.text
        assert len(history.json()) == 1
        assert history.json()[0]["comment"] == "ÙØ¸Ø± Ø§ÙÙÛÙ Ø¨Ø§Ø²Ø¨ÛÙ Ø­ÙÙÙÛ"
        assert history.json()[0]["approver_id"] == reviewer_email


def test_postgres_contract_allows_only_one_active_renewal_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-single-renewal-" + uuid.uuid4().hex[:12]
    email = "renewal-owner-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Renewal-Guard-Password-2026!"
    create_user_membership(email, "Renewal Guard Owner", password, company, "manager")

    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-RENEWAL-GUARD-001",
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø¢Ø²ÙÙÙ Ø¬ÙÙÚ¯ÛØ±Û Ø§Ø² Ù¾ÛÚ¯ÛØ±Û ØªÙØ¯ÛØ¯ ØªÚ©Ø±Ø§Ø±Û",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations?company_id={company}"
        payload = {
            "title": "Ù¾ÛÚ¯ÛØ±Û ØªÙØ¯ÛØ¯ ÙÙâØ²ÙØ§Ù",
            "obligation_type": "renewal",
            "due_date": (date.today() + timedelta(days=30)).isoformat(),
        }
        barrier = Barrier(2)

        def create_renewal():
            barrier.wait(timeout=10)
            return client.post(url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_renewal), executor.submit(create_renewal)]
            responses = [future.result(timeout=30) for future in futures]

        assert sorted(response.status_code for response in responses) == [201, 409], [
            (response.status_code, response.text) for response in responses
        ]
        created = next(response for response in responses if response.status_code == 201)
        duplicate = next(response for response in responses if response.status_code == 409)
        assert created.json()["obligation_type"] == "renewal"
        assert "Ù¾ÛÚ¯ÛØ±Û ØªÙØ¯ÛØ¯ ÙØ¹Ø§Ù" in duplicate.json()["detail"]

        register = client.get(
            f"/api/contracts/{contract_id}/obligations?company_id={company}&status=open",
            headers=headers,
        )
        assert register.status_code == 200, register.text
        assert len([row for row in register.json() if row["obligation_type"] == "renewal"]) == 1

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "contract_obligation.created"
            and event["entity_id"] == str(created.json()["id"])
        ]
        assert len(creation_events) == 1


def test_postgres_contract_request_idempotency_serializes_concurrent_same_key_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-contract-request-idem-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"contract-request-idem-{suffix}@example.com"
    password = "Postgres-Contract-Request-Idempotency-2026!"

    with TestClient(app) as client:
        user_id = create_user_membership(
            email, "Contract Request Specialist", password, company, "specialist"
        )
        login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        headers = {
            "Authorization": "Bearer " + login.json()["access_token"],
            "Idempotency-Key": "postgres-contract-request-idem-" + suffix,
        }
        payload = {
            "company_id": company,
            "department": "ÙÙØ§ÙØ±Û Ø§Ø·ÙØ§Ø¹Ø§Øª",
            "requester_name": "Ú©Ø§Ø±Ø´ÙØ§Ø³ Ø¯Ø±Ø®ÙØ§Ø³Øª",
            "contract_type": "service",
            "subject": "Ø¯Ø±Ø®ÙØ§Ø³Øª ÙØ±Ø§Ø±Ø¯Ø§Ø¯ Ø®Ø¯ÙØ§Øª Ù¾Ø´ØªÛØ¨Ø§ÙÛ " + suffix,
            "justification": "ØªØ¯Ø§ÙÙ Ø®Ø¯ÙØª Ù Ø±ÙØ¹ ÙÛØ§Ø² Ø¹ÙÙÛØ§ØªÛ",
            "proposed_counterparty_name": "Ø´Ø±Ú©Øª Ø®Ø¯ÙØ§Øª ÙÙÙÙÙ",
            "budget_reference": "BUD-1405-11",
            "amount_minor": 1800000,
            "currency": "irr",
            "needed_by": "2027-02-01",
            "priority": "high",
            "conflict_of_interest": "not_declared",
        }
        barrier = Barrier(2)

        def submit_same_request():
            barrier.wait(timeout=10)
            return client.post("/api/contract-requests", headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit_same_request),
                executor.submit(submit_same_request),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/contract-requests",
            headers=headers,
            json={**payload, "subject": "Ø¯Ø±Ø®ÙØ§Ø³Øª Ø¨Ø§ ÙÙØ¶ÙØ¹ ÙØªÙØ§ÙØª"},
        )
        assert mismatch.status_code == 409, mismatch.text

        listed = client.get(
            f"/api/contract-requests?company_id={company}",
            headers={"Authorization": headers["Authorization"]},
        )
        assert listed.status_code == 200, listed.text
        assert len(listed.json()) == 1
        request_id = responses[0].json()["id"]
        with connect() as db:
            set_authenticated_user_context(db, user_id)
            _set_signed_business_context(db, company, user_id)
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE company_id=? AND entity_type='contract_request' AND entity_id=?",
                (company, str(request_id)),
            ).fetchone()["total"]
            idempotency_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND actor_id=? AND operation='contracts.request.create'",
                (company, user_id),
            ).fetchone()["total"]
        assert audit_count == 1
        assert idempotency_count == 1


def test_postgres_contract_request_conversion_idempotency_serializes_concurrent_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-contract-convert-idem-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    author_email = f"contract-convert-author-{suffix}@example.com"
    reviewer_email = f"contract-convert-reviewer-{suffix}@example.com"
    publisher_email = f"contract-convert-publisher-{suffix}@example.com"
    password = "Postgres-Contract-Convert-Idempotency-2026!"

    with TestClient(app) as client:
        create_user_membership(
            author_email, "Contract Template Author", password, company, "manager"
        )
        reviewer_user_id = create_user_membership(
            reviewer_email, "Contract Conversion Manager", password, company, "manager"
        )
        create_user_membership(
            publisher_email, "Independent Template Publisher", password, company, "senior_manager"
        )
        author_login = client.post(
            "/api/auth/login", json={"email": author_email, "password": password}
        )
        reviewer_login = client.post(
            "/api/auth/login", json={"email": reviewer_email, "password": password}
        )
        publisher_login = client.post(
            "/api/auth/login", json={"email": publisher_email, "password": password}
        )
        assert author_login.status_code == 200, author_login.text
        assert reviewer_login.status_code == 200, reviewer_login.text
        assert publisher_login.status_code == 200, publisher_login.text
        author_headers = {
            "Authorization": "Bearer " + author_login.json()["access_token"]
        }
        headers = {
            "Authorization": "Bearer " + reviewer_login.json()["access_token"]
        }
        publisher_headers = {
            "Authorization": "Bearer " + publisher_login.json()["access_token"]
        }

        template = client.post("/api/templates", headers=author_headers, json={
            "company_id": company,
            "code": "CONVERT-" + suffix,
            "name": "Ø§ÙÚ¯ÙÛ Ù¾Ø§ÛÙ ØªØ¨Ø¯ÛÙ Ø¯Ø±Ø®ÙØ§Ø³Øª",
            "category": "Ø®Ø¯ÙØ§Øª",
            "body": "ÙØªÙ Ù¾Ø§ÛÙ Ø§ÙÚ¯ÙÛ ÙØ±Ø§Ø±Ø¯Ø§Ø¯",
            "scope": "company",
        })
        assert template.status_code == 201, template.text
        template_id = template.json()["id"]
        submitted = client.post(
            f"/api/templates/{template_id}/submit?company_id={company}",
            headers=author_headers,
        )
        assert submitted.status_code == 200, submitted.text
        approved_template = client.post(
            f"/api/templates/{template_id}/approve?company_id={company}",
            headers=headers,
        )
        assert approved_template.status_code == 200, approved_template.text
        published_template = client.post(
            f"/api/templates/{template_id}/publish?company_id={company}",
            headers=publisher_headers,
        )
        assert published_template.status_code == 200, published_template.text

        request_payload = {
            "company_id": company,
            "department": "ÙÙØ§ÙØ±Û Ø§Ø·ÙØ§Ø¹Ø§Øª",
            "requester_name": "ÙØ¯ÛØ± Ø¯Ø±Ø®ÙØ§Ø³Øª",
            "contract_type": "service",
            "subject": "ØªØ¨Ø¯ÛÙ Ø¯Ø±Ø®ÙØ§Ø³Øª Ø¨Ù Ù¾ÛØ´âÙÙÛØ³ " + suffix,
            "justification": "ØªÚ©ÙÛÙ ÙØ±Ø§ÛÙØ¯ Ø¢Ø²ÙØ§ÛØ´Û Ø§ÛØ¬Ø§Ø¯ ÙØ±Ø§Ø±Ø¯Ø§Ø¯",
            "proposed_counterparty_name": "Ø´Ø±Ú©Øª Ø®Ø¯ÙØ§Øª Ø¢Ø²ÙØ§ÛØ´Û",
            "budget_reference": "PG-CONVERT-" + suffix,
            "amount_minor": 2400000,
            "currency": "IRR",
            "needed_by": "2027-02-15",
            "priority": "normal",
            "conflict_of_interest": "not_declared",
        }
        created_request = client.post(
            "/api/contract-requests", headers=headers, json=request_payload
        )
        assert created_request.status_code == 201, created_request.text
        request_id = created_request.json()["id"]

        started = client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id={company}",
            headers=headers,
        )
        assert started.status_code == 200, started.text
        decision = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id={company}",
            headers=headers,
            json={"decision": "approved", "comment": "ØªØ£ÛÛØ¯ Ø¨Ø±Ø§Û Ø¢Ø²ÙÙÙ ØªØ¨Ø¯ÛÙ"},
        )
        assert decision.status_code == 200, decision.text

        conversion_payload = {
            "template_id": template_id,
            "contract_number": "CTR-PG-CONVERT-" + suffix,
            "title": "ÙØ±Ø§Ø±Ø¯Ø§Ø¯ ØªØ¨Ø¯ÛÙâØ´Ø¯Ù " + suffix,
        }
        conversion_headers = {
            **headers,
            "Idempotency-Key": "pg-contract-convert-idem-" + suffix,
        }
        url = (
            f"/api/contract-requests/{request_id}/create-contract"
            f"?company_id={company}"
        )
        barrier = Barrier(2)

        def convert_same_request():
            barrier.wait(timeout=10)
            return client.post(url, headers=conversion_headers, json=conversion_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(convert_same_request),
                executor.submit(convert_same_request),
            ]
            responses = [future.result(timeout=45) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            url,
            headers=conversion_headers,
            json={**conversion_payload, "title": "ÙÙØ¶ÙØ¹ ØªØ¨Ø¯ÛÙ ÙØªÙØ§ÙØª"},
        )
        assert mismatch.status_code == 409, mismatch.text

        contract_id = responses[0].json()["contract"]["id"]
        linked = client.get(
            f"/api/contract-requests?company_id={company}",
            headers=headers,
        )
        assert linked.status_code == 200, linked.text
        assert len(linked.json()) == 1
        assert linked.json()[0]["contract_id"] == contract_id

        with connect() as db:
            set_authenticated_user_context(db, reviewer_user_id)
            _set_signed_business_context(db, company, reviewer_user_id)
            contract_count = db.execute(
                "SELECT COUNT(*) AS total FROM contracts "
                "WHERE company_id=? AND id=?",
                (company, contract_id),
            ).fetchone()["total"]
            creation_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE company_id=? AND entity_type='contract' AND entity_id=? "
                "AND action='contract.created_from_request'",
                (company, str(contract_id)),
            ).fetchone()["total"]
            conversion_records = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND actor_id=? AND operation='contracts.request.convert'",
                (company, reviewer_user_id),
            ).fetchone()["total"]
        assert contract_count == 1
        assert creation_audits == 1
        assert conversion_records == 1


def test_postgres_contract_request_review_and_decision_idempotency_serialize_concurrent_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-contract-review-idem-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    email = f"contract-review-idem-{suffix}@example.com"
    password = "Postgres-Contract-Review-Idempotency-2026!"
    with TestClient(app) as client:
        user_id = create_user_membership(
            email, "Contract Request Manager", password, company, "manager"
        )
        login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        created = client.post("/api/contract-requests", headers=headers, json={
            "company_id": company, "department": "Ø§ÙÙØ± ÙØ±Ø§Ø±Ø¯Ø§Ø¯ÙØ§",
            "requester_name": "ÙØ¯ÛØ± Ø¯Ø±Ø®ÙØ§Ø³Øª", "contract_type": "service",
            "subject": "Ø¢Ø²ÙÙÙ Ú¯Ø±Ø¯Ø´ Ø¯Ø±Ø®ÙØ§Ø³Øª ØªÚ©Ø±Ø§Ø±ÙØ§Ù¾Ø°ÛØ± " + suffix,
            "justification": "Ø¢Ø²ÙÙÙ Ø«Ø¨Øª ÙØ±Ø­ÙÙ Ø¨Ø±Ø±Ø³Û Ù ØªØµÙÛÙ",
            "proposed_counterparty_name": "Ø´Ø±Ú©Øª Ø®Ø¯ÙØ§Øª ÙÙÙÙÙ",
            "budget_reference": "PG-REVIEW-" + suffix,
            "amount_minor": 1500000, "currency": "IRR",
            "needed_by": "2027-03-01", "priority": "normal",
            "conflict_of_interest": "not_declared",
        })
        assert created.status_code == 201, created.text
        request_id = created.json()["id"]
        base_url = f"/api/contract-requests/{request_id}"
        start_headers = {**headers, "Idempotency-Key": "pg-contract-start-review-" + suffix}
        start_url = base_url + f"/start-review?company_id={company}"
        start_barrier = Barrier(2)
        def start_same_request():
            start_barrier.wait(timeout=10)
            return client.post(start_url, headers=start_headers)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(start_same_request), executor.submit(start_same_request)]
            start_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in start_responses] == [200, 200], [
            (response.status_code, response.text) for response in start_responses
        ]
        assert start_responses[0].json() == start_responses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in start_responses) == 1
        decision_headers = {**headers, "Idempotency-Key": "pg-contract-decision-" + suffix}
        decision_url = base_url + f"/decision?company_id={company}"
        decision_payload = {"decision": "approved", "comment": "ØªØ£ÛÛØ¯ Ø¨Ø±Ø§Û Ø¢Ø²ÙÙÙ ÙÙâØ²ÙØ§Ù"}
        decision_barrier = Barrier(2)
        def decide_same_request():
            decision_barrier.wait(timeout=10)
            return client.post(decision_url, headers=decision_headers, json=decision_payload)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(decide_same_request), executor.submit(decide_same_request)]
            decision_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in decision_responses] == [200, 200], [
            (response.status_code, response.text) for response in decision_responses
        ]
        assert decision_responses[0].json() == decision_responses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in decision_responses) == 1
        mismatch = client.post(
            decision_url, headers=decision_headers,
            json={**decision_payload, "comment": "ÙØªÙ ØªØµÙÛÙ ÙØªÙØ§ÙØª"},
        )
        assert mismatch.status_code == 409, mismatch.text
        with connect() as db:
            set_authenticated_user_context(db, user_id)
            _set_signed_business_context(db, company, user_id)
            start_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_request' AND entity_id=? "
                "AND action='contract_request.review_started'",
                (company, str(request_id)),
            ).fetchone()["total"]
            decision_audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_request' AND entity_id=? "
                "AND action='contract_request.approved'",
                (company, str(request_id)),
            ).fetchone()["total"]
            records = db.execute(
                "SELECT operation,COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND actor_id=? "
                "AND operation IN ('contracts.request.start_review','contracts.request.decision') "
                "GROUP BY operation",
                (company, user_id),
            ).fetchall()
        assert start_audits == 1
        assert decision_audits == 1
        assert {row["operation"]: row["total"] for row in records} == {
            "contracts.request.start_review": 1,
            "contracts.request.decision": 1,
        }


def test_postgres_contract_submission_and_approvals_idempotency_serialize_same_key_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-contract-workflow-idem-" + uuid.uuid4().hex[:10]
    suffix = uuid.uuid4().hex[:8]
    password = "Postgres-Contract-Workflow-Idempotency-2026!"
    users = {}
    for role, label in (
        ("specialist", "Contract Author"),
        ("manager", "Legal Reviewer"),
        ("manager", "Finance Reviewer"),
        ("senior_manager", "Executive Reviewer"),
    ):
        email = f"workflow-{role}-{len(users)}-{suffix}@example.com"
        user_id = create_user_membership(email, label, password, company, role)
        users[label] = {"email": email, "user_id": user_id}

    with TestClient(app) as client:
        for item in users.values():
            login = client.post(
                "/api/auth/login", json={"email": item["email"], "password": password}
            )
            assert login.status_code == 200, login.text
            item["headers"] = {"Authorization": "Bearer " + login.json()["access_token"]}

        author = users["Contract Author"]
        legal = users["Legal Reviewer"]
        finance = users["Finance Reviewer"]
        executive = users["Executive Reviewer"]
        contract = client.post("/api/contracts", headers=author["headers"], json={
            "company_id": company,
            "contract_number": "PG-WORKFLOW-IDEM-" + suffix,
            "title": "Ø¢Ø²ÙÙÙ Ú¯Ø±Ø¯Ø´ ØªØ£ÛÛØ¯ ØªÚ©Ø±Ø§Ø±ÙØ§Ù¾Ø°ÛØ±",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        submit_url = f"/api/contracts/{contract_id}/submit?company_id={company}"
        submit_headers = {
            **author["headers"],
            "Idempotency-Key": "pg-contract-submit-" + suffix,
        }
        submit_barrier = Barrier(2)
        def submit_same_contract():
            submit_barrier.wait(timeout=10)
            return client.post(submit_url, headers=submit_headers)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit_same_contract), executor.submit(submit_same_contract)]
            submitted = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in submitted] == [200, 200], [
            (response.status_code, response.text) for response in submitted
        ]
        assert submitted[0].json() == submitted[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in submitted) == 1

        approvals_url = f"/api/contracts/{contract_id}/approvals?company_id={company}"
        legal_key = "pg-contract-legal-" + suffix
        legal_headers = {**legal["headers"], "Idempotency-Key": legal_key}
        legal_payload = {
            "stage": "legal", "approver_id": "ignored-identity",
            "decision": "approved", "comment": "Ø¨Ø±Ø±Ø³Û Ø­ÙÙÙÛ Ø§ÙØ¬Ø§Ù Ø´Ø¯",
        }
        legal_barrier = Barrier(2)
        def approve_legal_same_key():
            legal_barrier.wait(timeout=10)
            return client.post(approvals_url, headers=legal_headers, json=legal_payload)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(approve_legal_same_key), executor.submit(approve_legal_same_key)]
            legal_responses = [future.result(timeout=45) for future in futures]
        assert [response.status_code for response in legal_responses] == [200, 200], [
            (response.status_code, response.text) for response in legal_responses
        ]
        assert legal_responses[0].json() == legal_responses[1].json()
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in legal_responses) == 1

        legal_mismatch = client.post(
            approvals_url, headers=legal_headers,
            json={**legal_payload, "comment": "ØªÙØ¶ÛØ­ Ø­ÙÙÙÛ ÙØªÙØ§ÙØª"},
        )
        assert legal_mismatch.status_code == 409, legal_mismatch.text

        finance_response = client.post(
            approvals_url,
            headers={**finance["headers"], "Idempotency-Key": "pg-contract-finance-" + suffix},
            json={"stage": "finance", "approver_id": "ignored", "decision": "approved", "comment": "ØªØ£ÛÛØ¯ ÙØ§ÙÛ"},
        )
        assert finance_response.status_code == 200, finance_response.text
        assert finance_response.json()["next_stage"] == "executive"
        executive_response = client.post(
            approvals_url,
            headers={**executive["headers"], "Idempotency-Key": "pg-contract-exec-" + suffix},
            json={"stage": "executive", "approver_id": "ignored", "decision": "approved", "comment": "ØªØµÙÛØ¨ ÙÙØ§ÛÛ"},
        )
        assert executive_response.status_code == 200, executive_response.text
        assert executive_response.json() == {
            "status": "approved", "approved_version": 1
        }

        with connect() as db:
            set_authenticated_user_context(db, author["user_id"])
            _set_signed_business_context(db, company, author["user_id"])
            approval_count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_approvals WHERE contract_id=? AND version_number=1",
                (contract_id,),
            ).fetchone()["total"]
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract' AND entity_id=? AND action='contract.approval_recorded'",
                (company, str(contract_id)),
            ).fetchone()["total"]
            submit_records = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND actor_id=? AND operation='contracts.submit_for_approval'",
                (company, author["user_id"]),
            ).fetchone()["total"]
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            approval_records = admin.execute(
                "SELECT COUNT(*) AS total FROM public.api_idempotency_records "
                "WHERE company_id=%s AND operation='contracts.approval.record'",
                (company,),
            ).fetchone()[0]
            approval_actor_counts = admin.execute(
                "SELECT actor_id,COUNT(*) AS total FROM public.api_idempotency_records "
                "WHERE company_id=%s AND operation='contracts.approval.record' "
                "GROUP BY actor_id",
                (company,),
            ).fetchall()
        assert approval_count == 3
        assert audit_count == 3
        assert submit_records == 1
        assert approval_records == 3
        assert len(approval_actor_counts) == 3
        assert all(row[1] == 1 for row in approval_actor_counts)



def test_postgres_document_write_intent_same_key_concurrent_requests_create_one_intent(
    monkeypatch,
):
    """Concurrent retries must converge on one durable intent and stable document ID."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-intent-" + uuid.uuid4().hex[:12]
    email = "intent-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Document-Intent-Password-2026"
    user_id = create_user_membership(
        email, "Document Intent Test", password, company, "specialist"
    )

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        contract = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "INTENT-" + uuid.uuid4().hex[:8],
                "title": "Concurrent durable document intent test",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = int(contract.json()["id"])

    plaintext = b"one logical contract attachment"
    plaintext_digest = hashlib.sha256(plaintext).hexdigest()
    filename = "agreement.pdf"
    media_type = "application/pdf"
    operation = "upload"
    idempotency_key = "pg-document-intent-" + uuid.uuid4().hex[:16]
    from app.document_write_intents import (
        create_or_get_document_write_intent,
        document_request_fingerprint,
    )

    fingerprint = document_request_fingerprint(
        company_id=company,
        contract_id=contract_id,
        version_number=1,
        operation_kind=operation,
        plaintext_sha256=plaintext_digest,
        size_bytes=len(plaintext),
        media_type=media_type,
        original_filename=filename,
        created_by=email,
    )

    barrier = Barrier(2)

    def reserve_intent(worker_index: int):
        with connect() as db:
            _set_signed_business_context(db, company, user_id)
            barrier.wait(timeout=15)
            intent = create_or_get_document_write_intent(
                db,
                company_id=company,
                contract_id=contract_id,
                version_number=1,
                document_id=uuid.uuid4().hex,
                object_key=f"{uuid.uuid4().hex[:2]}/{uuid.uuid4().hex}.enc",
                operation_kind=operation,
                idempotency_key=idempotency_key,
                request_fingerprint=fingerprint,
                plaintext_sha256=plaintext_digest,
                size_bytes=len(plaintext),
                media_type=media_type,
                original_filename=filename,
                created_by=email,
            )
            db.commit()
            return intent["id"], intent["document_id"], intent["state"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve_intent, (1, 2)))

    assert results[0] == results[1]
    assert results[0][2] == "PREPARED"

    with connect() as db:
        _set_signed_business_context(db, company, user_id)
        count = db.execute(
            """SELECT COUNT(*) AS total
               FROM document_write_intents
               WHERE company_id=? AND created_by=? AND operation_kind=?
                 AND idempotency_key=?""",
            (company, email, operation, idempotency_key),
        ).fetchone()
        assert int(count["total"]) == 1


def test_postgres_document_intent_reconciler_finalizes_prepared_object_for_service_identity(
    monkeypatch, tmp_path
):
    """Supervisor recovery must finalize a valid staged object under tenant RLS."""
    from app.document_write_intents import (
        create_or_get_document_write_intent,
        document_request_fingerprint,
        get_document_write_intent,
    )
    from app.documents import EncryptedDocumentStore

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "pg-reconcile-" + uuid.uuid4().hex[:12]
    email = "reconcile-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Reconcile-Password-2026"
    user_id = create_user_membership(
        email, "Document Reconcile Manager", password, company, "senior_manager"
    )
    service_email = "reconcile-service-" + uuid.uuid4().hex[:8] + "@example.com"
    service_password = "Postgres-Reconcile-Service-Password-2026"
    create_user_membership(
        service_email, "Document Reconciler Service", service_password,
        company, "document_reconciler"
    )
    specialist_email = "reconcile-specialist-" + uuid.uuid4().hex[:8] + "@example.com"
    specialist_password = "Postgres-Reconcile-Specialist-2026"
    create_user_membership(
        specialist_email,
        "Document Reconcile Specialist",
        specialist_password,
        company,
        "specialist",
    )
    document_key = base64.urlsafe_b64encode(
        b"0123456789abcdef0123456789abcdef"
    ).decode("ascii")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", document_key)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "reconcile-documents"))

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        contract = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "RECON-" + uuid.uuid4().hex[:8],
                "title": "Supervisor document reconciliation",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = int(contract.json()["id"])

        specialist_login = client.post(
            "/api/auth/login",
            json={"email": specialist_email, "password": specialist_password},
        )
        assert specialist_login.status_code == 200, specialist_login.text
        specialist_headers = {
            "Authorization": "Bearer " + specialist_login.json()["access_token"]
        }
        service_login = client.post(
            "/api/auth/login",
            json={"email": service_email, "password": service_password},
        )
        assert service_login.status_code == 200, service_login.text
        service_headers = {
            "Authorization": "Bearer " + service_login.json()["access_token"]
        }
        service_write = client.post(
            "/api/contracts",
            headers=service_headers,
            json={"company_id": company, "contract_number": "SERVICE-DENIED",
                  "title": "Service identity must not create contracts"},
        )
        assert service_write.status_code == 403, service_write.text
        forbidden = client.post(
            f"/api/companies/{company}/document-write-intents/reconcile?limit=10",
            headers=specialist_headers,
        )
        assert forbidden.status_code == 403, forbidden.text

    plaintext = b"%PDF-1.7\\nprepared document before metadata commit\\n%%EOF"
    plaintext_digest = hashlib.sha256(plaintext).hexdigest()
    document_id = uuid.uuid4().hex
    object_key = f"{document_id[:2]}/{document_id}.enc"
    fingerprint = document_request_fingerprint(
        company_id=company,
        contract_id=contract_id,
        version_number=1,
        operation_kind="upload",
        plaintext_sha256=plaintext_digest,
        size_bytes=len(plaintext),
        media_type="application/pdf",
        original_filename="reconciled-agreement.pdf",
        created_by=email,
    )
    with connect() as db:
        _set_signed_business_context(db, company, user_id)
        intent = create_or_get_document_write_intent(
            db,
            company_id=company,
            contract_id=contract_id,
            version_number=1,
            document_id=document_id,
            object_key=object_key,
            operation_kind="upload",
            idempotency_key="pg-reconcile-key-" + uuid.uuid4().hex[:16],
            request_fingerprint=fingerprint,
            plaintext_sha256=plaintext_digest,
            size_bytes=len(plaintext),
            media_type="application/pdf",
            original_filename="reconciled-agreement.pdf",
            created_by=email,
        )
        db.commit()

    # Simulate a process crash after a durable PREPARED intent and object promotion,
    # but before the OBJECT_WRITTEN state update or metadata transaction.
    store = EncryptedDocumentStore()
    ciphertext_digest = store.write(
        object_key=object_key,
        company_id=company,
        contract_id=contract_id,
        version_number=1,
        document_id=document_id,
        plaintext=plaintext,
    )

    with TestClient(app) as client:
        reconciled = client.post(
            f"/api/companies/{company}/document-write-intents/reconcile?limit=10",
            headers=service_headers,
        )
        assert reconciled.status_code == 200, reconciled.text
        assert reconciled.json()["counts"]["committed"] == 1
        assert reconciled.json()["automatic_deletion"] is False

    with connect() as db:
        _set_signed_business_context(db, company, user_id)
        current = get_document_write_intent(
            db, intent_id=intent["id"], company_id=company
        )
        metadata = db.execute(
            """SELECT id,object_key,intent_id,sha256,uploaded_by
               FROM contract_documents WHERE intent_id=? AND company_id=?""",
            (intent["id"], company),
        ).fetchone()
        assert current["state"] == "COMMITTED"
        assert current["ciphertext_sha256"] == ciphertext_digest
        assert metadata is not None
        assert metadata["id"] == document_id
        assert metadata["object_key"] == object_key
        assert metadata["intent_id"] == intent["id"]
        assert metadata["sha256"] == plaintext_digest
        assert metadata["uploaded_by"] == email
    assert store.read(
        object_key=object_key,
        company_id=company,
        contract_id=contract_id,
        version_number=1,
        document_id=document_id,
    ) == plaintext


def test_postgres_document_retention_review_is_tenant_scoped_append_only_and_non_destructive(
    monkeypatch, tmp_path
):
    """Retention review gates must not mutate or remove encrypted objects."""
    from app.document_write_intents import (
        create_or_get_document_write_intent,
        document_request_fingerprint,
        transition_document_write_intent,
    )
    from app.documents import EncryptedDocumentStore

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv(
        "HOLDING_SMART_DOCUMENT_KEY",
        base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii"),
    )
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "retention-store"))
    company = "pg-retention-" + uuid.uuid4().hex[:12]
    email = "retention-" + uuid.uuid4().hex[:10] + "@example.com"
    password = "Postgres-Retention-Password-2026"
    user_id = create_user_membership(
        email, "Retention Senior Manager", password, company, "senior_manager"
    )
    plaintext = b"%PDF-1.7\nPostgreSQL retention review\n%%EOF"
    plaintext_digest = hashlib.sha256(plaintext).hexdigest()
    document_id = uuid.uuid4().hex
    object_key = f"{document_id[:2]}/{document_id}.enc"

    with TestClient(app) as client:
        logged = client.post("/api/auth/login", json={"email": email, "password": password})
        assert logged.status_code == 200, logged.text
        headers = {"Authorization": f"Bearer {logged.json()['access_token']}"}
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "PG-RETENTION-001",
            "title": "PostgreSQL retention review",
        })
        assert contract.status_code == 201, contract.text
        contract_id = int(contract.json()["id"])
        fingerprint = document_request_fingerprint(
            company_id=company, contract_id=contract_id, version_number=1,
            operation_kind="upload", plaintext_sha256=plaintext_digest,
            size_bytes=len(plaintext), media_type="application/pdf",
            original_filename="retention.pdf", created_by=email,
        )
        with connect() as db:
            _set_signed_business_context(db, company, user_id)
            intent = create_or_get_document_write_intent(
                db, company_id=company, contract_id=contract_id, version_number=1,
                document_id=document_id, object_key=object_key, operation_kind="upload",
                idempotency_key="pg-retention-" + uuid.uuid4().hex[:20],
                request_fingerprint=fingerprint, plaintext_sha256=plaintext_digest,
                size_bytes=len(plaintext), media_type="application/pdf",
                original_filename="retention.pdf", created_by=email,
            )
            db.commit()

        store = EncryptedDocumentStore()
        ciphertext_digest = store.write(
            object_key=object_key, company_id=company, contract_id=contract_id,
            version_number=1, document_id=document_id, plaintext=plaintext,
        )
        with connect() as db:
            _set_signed_business_context(db, company, user_id)
            transition_document_write_intent(
                db, intent_id=intent["id"], company_id=company,
                expected_state="PREPARED", new_state="OBJECT_WRITTEN",
                ciphertext_sha256=ciphertext_digest,
            )
            transition_document_write_intent(
                db, intent_id=intent["id"], company_id=company,
                expected_state="OBJECT_WRITTEN", new_state="CLEANUP_PENDING",
                error_code="pg_test_cleanup_pending",
            )
        # Simulate elapsed retention time using the test-only database administrator.
        # The application trigger intentionally refreshes updated_at on every UPDATE.
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as maintenance:
            maintenance.execute(
                "ALTER TABLE public.document_write_intents "
                "DISABLE TRIGGER trg_document_write_intents_guard_update"
            )
            maintenance.execute(
                "UPDATE public.document_write_intents SET updated_at=%s WHERE id=%s AND company_id=%s",
                (datetime.now(timezone.utc) - timedelta(days=3), intent["id"], company),
            )
            maintenance.execute(
                "ALTER TABLE public.document_write_intents "
                "ENABLE TRIGGER trg_document_write_intents_guard_update"
            )

        policy = client.post(
            f"/api/companies/{company}/document-retention-policy", headers=headers,
            json={"grace_period_days": 1, "reason": "Approved PostgreSQL grace period"},
        )
        assert policy.status_code == 201, policy.text
        candidates = client.get(
            f"/api/companies/{company}/document-cleanup/candidates", headers=headers
        )
        assert candidates.status_code == 200, candidates.text
        assert candidates.json()["candidates"][0]["eligible_for_human_review"] is True

        opened = client.post(
            f"/api/companies/{company}/document-cleanup/intents/{intent['id']}/open-review",
            headers=headers, json={"reason": "Review this orphaned PostgreSQL object"},
        )
        assert opened.status_code == 201, opened.text
        held = client.post(
            f"/api/companies/{company}/document-cleanup/intents/{intent['id']}/decisions",
            headers=headers, json={"action": "HOLD_PLACED", "reason": "Pending legal review hold"},
        )
        assert held.status_code == 201, held.text
        released = client.post(
            f"/api/companies/{company}/document-cleanup/intents/{intent['id']}/decisions",
            headers=headers, json={"action": "HOLD_RELEASED", "reason": "Legal hold was released"},
        )
        assert released.status_code == 201, released.text
        retained = client.post(
            f"/api/companies/{company}/document-cleanup/intents/{intent['id']}/decisions",
            headers=headers, json={"action": "RETAINED", "reason": "Retain this object as evidence"},
        )
        assert retained.status_code == 201, retained.text
        assert retained.json()["object_deleted"] is False
        assert store.exists(object_key)

        reviews = client.get(
            f"/api/companies/{company}/document-cleanup/reviews", headers=headers
        )
        assert reviews.status_code == 200
        assert reviews.json()["reviews"][0]["action"] == "RETAINED"
        cross_tenant = client.get(
            "/api/companies/another-tenant/document-retention-policy", headers=headers
        )
        assert cross_tenant.status_code == 403
