from __future__ import annotations

import csv
import io
import os
import uuid

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL import ledger integration only"
)


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _csv_content(rows: list[dict[str, str]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=["supplier_code", "name", "national_id", "email", "phone"],
    )
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def test_postgres_supplier_import_uses_tenant_rls_encrypted_rows_and_append_only_results():
    company = "pg-import-" + uuid.uuid4().hex[:12]
    suffix = uuid.uuid4().hex[:8]
    password = "Postgres-Import-Password-2026!"
    email = f"pg-import-{suffix}@example.com"
    create_user_membership(
        email, "PostgreSQL Import Specialist", password, company, "specialist"
    )

    with TestClient(app) as client:
        headers = _login(client, email, password)
        existing = client.post(
            "/api/commercial/suppliers",
            headers=headers,
            json={
                "company_id": company,
                "supplier_code": "PG-IMPORT-EXIST-" + suffix,
                "name": "PostgreSQL existing supplier",
                "national_id": "70000000001",
            },
        )
        assert existing.status_code == 201, existing.text

        content = _csv_content(
            [
                {
                    "supplier_code": "PG-IMPORT-EXIST-" + suffix,
                    "name": "Exact supplier code duplicate",
                    "national_id": "70000000001",
                    "email": "",
                    "phone": "",
                },
                {
                    "supplier_code": "PG-IMPORT-NEW-" + suffix,
                    "name": "New PostgreSQL supplier",
                    "national_id": "70000000002",
                    "email": "new-import@example.com",
                    "phone": "+989120000000",
                },
            ]
        )
        preview = client.post(
            f"/api/imports/supplier-csv?company_id={company}",
            headers=headers,
            files={"file": ("pg-suppliers.csv", content, "text/csv")},
        )
        assert preview.status_code == 201, preview.text
        batch = preview.json()
        assert batch["summary"]["duplicate_rows"] == 1
        assert batch["summary"]["ready_without_decision"] == 1
        suppliers_before = client.get(
            f"/api/commercial/suppliers?company_id={company}", headers=headers
        )
        assert len(suppliers_before.json()) == 1

        source_download = client.get(
            f"/api/imports/batches/{batch['batch_id']}/source.csv?company_id={company}",
            headers=headers,
        )
        assert source_download.status_code == 200, source_download.text
        assert source_download.content == content

        decision = client.post(
            f"/api/imports/batches/{batch['batch_id']}/decisions?company_id={company}",
            headers=headers,
            json={"decisions": [{"row_number": 2, "decision": "skip"}]},
        )
        assert decision.status_code == 200, decision.text

        commit = client.post(
            f"/api/imports/batches/{batch['batch_id']}/commit?company_id={company}",
            headers=headers,
            json={
                "expected_source_sha256": batch["source_sha256"],
                "expected_row_count": batch["row_count"],
            },
        )
        assert commit.status_code == 201, commit.text
        assert commit.json()["terminal_event"]["details"]["created"] == 1
        assert commit.json()["terminal_event"]["details"]["skipped"] == 1

        foreign_company = "pg-import-other-" + suffix
        cross_tenant = client.get(
            f"/api/imports/batches/{batch['batch_id']}?company_id={foreign_company}",
            headers=headers,
        )
        assert cross_tenant.status_code == 403

    admin_url = os.environ["DATABASE_ADMIN_URL"]
    with psycopg.connect(admin_url) as admin:
        flags = admin.execute(
            """
            SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public'
              AND c.relname IN (
                'import_batches','import_batch_rows','import_batch_decisions',
                'import_batch_results','import_batch_events'
              )
            ORDER BY c.relname
            """
        ).fetchall()
        assert len(flags) == 5
        assert all(row[1] and row[2] for row in flags)

        terminal_constraint = admin.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid='public.import_batch_events'::regclass
              AND conname='uq_import_batch_single_terminal_event'
            """
        ).fetchone()
        assert terminal_constraint is not None
        assert terminal_constraint[0] == "UNIQUE (batch_id)"

        batch_row = admin.execute(
            """
            SELECT source_sha256,source_ciphertext,source_size_bytes,row_count
            FROM public.import_batches
            WHERE batch_id=%s AND company_id=%s
            """,
            (batch["batch_id"], company),
        ).fetchone()
        assert batch_row is not None
        assert batch_row[3] == 2
        assert content not in bytes(batch_row[1])

        ciphertext = admin.execute(
            """
            SELECT payload_ciphertext FROM public.import_batch_rows
            WHERE batch_id=%s AND row_number=2
            """,
            (batch["batch_id"],),
        ).fetchone()[0]
        assert b"Exact supplier code duplicate" not in bytes(ciphertext)

        result_count = admin.execute(
            "SELECT COUNT(*) FROM public.import_batch_results WHERE batch_id=%s",
            (batch["batch_id"],),
        ).fetchone()[0]
        assert result_count == 2
