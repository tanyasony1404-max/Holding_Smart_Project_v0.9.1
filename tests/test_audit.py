from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def login(client, email, password):
    response = client.post("/api/auth/login", json={
        "email": email,
        "password": password,
    })
    assert response.status_code == 200
    return response.json()["access_token"]


def test_company_audit_is_visible_to_managers_only(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "audit-manager@example.com", "Audit Manager", "Audit-Manager-Strong-2026",
            "company-audit", "manager"
        )
        create_user_membership(
            "audit-reader@example.com", "Audit Reader", "Audit-Reader-Strong-2026",
            "company-audit", "user"
        )
        manager_token = login(
            client, "audit-manager@example.com", "Audit-Manager-Strong-2026"
        )
        reader_token = login(
            client, "audit-reader@example.com", "Audit-Reader-Strong-2026"
        )
        manager_headers = {"Authorization": f"Bearer {manager_token}"}
        reader_headers = {"Authorization": f"Bearer {reader_token}"}

        contract = client.post("/api/contracts", headers=manager_headers, json={
            "company_id": "company-audit",
            "contract_number": "AUD-001",
            "title": "قرارداد ممیزی"
        })
        assert contract.status_code == 201

        supplier = client.post("/api/commercial/suppliers", headers=manager_headers, json={
            "company_id": "company-audit",
            "supplier_code": "AUD-SUP-1",
            "name": "تأمین‌کننده ممیزی"
        })
        assert supplier.status_code == 201

        audit = client.get(
            "/api/audit?company_id=company-audit&limit=20",
            headers=manager_headers,
        )
        assert audit.status_code == 200
        actions = [item["action"] for item in audit.json()]
        assert "contract.created" in actions
        assert "supplier.created" in actions
        assert all(item["actor_id"] == "audit-manager@example.com" for item in audit.json())
        with connect() as db:
            trigger_names = {
                row["name"] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                ).fetchall()
            }
        assert "prevent_audit_event_update" in trigger_names
        assert "prevent_audit_event_delete" in trigger_names

        denied = client.get(
            "/api/audit?company_id=company-audit",
            headers=reader_headers,
        )
        assert denied.status_code == 403


def test_audit_hash_chain_verification_and_legacy_compatibility(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-audit-chain"
    password = "Audit-Chain-Manager-Strong-2026"

    with TestClient(app) as client:
        create_user_membership(
            "audit-chain-manager@example.com", "Audit Chain Manager",
            password, company, "manager"
        )
        # Existing records are not rewritten during the additive migration.
        with connect() as db:
            db.execute(
                """INSERT INTO audit_events(
                       company_id,actor_id,entity_type,entity_id,action,
                       correlation_id,details_json
                   ) VALUES(?,?,?,?,?,?,?)""",
                (
                    company, "legacy-actor", "contract", "legacy-1",
                    "legacy.imported", "legacy-correlation", "{}",
                ),
            )

        token = login(client, "audit-chain-manager@example.com", password)
        headers = {"Authorization": f"Bearer {token}"}
        created = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "CHAIN-001",
            "title": "قرارداد زنجیره ممیزی",
        })
        assert created.status_code == 201
        for suffix in ("1", "2"):
            supplier = client.post("/api/commercial/suppliers", headers=headers, json={
                "company_id": company,
                "supplier_code": f"CHAIN-SUP-{suffix}",
                "name": f"تأمین‌کننده آزمون زنجیره {suffix}",
            })
            assert supplier.status_code == 201

        events = client.get(
            f"/api/audit?company_id={company}&limit=20", headers=headers
        )
        assert events.status_code == 200
        chained = sorted(
            [event for event in events.json() if event["event_hash"]],
            key=lambda event: event["id"],
        )
        assert len(chained) == 3
        assert chained[0]["previous_hash"] == "0" * 64
        assert chained[1]["previous_hash"] == chained[0]["event_hash"]
        assert chained[2]["previous_hash"] == chained[1]["event_hash"]
        assert all(len(event["event_hash"]) == 64 for event in chained)

        integrity = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert integrity.status_code == 200
        # Legacy events are not silently reported as fully covered.
        assert integrity.json()["valid"] is False
        assert integrity.json()["chain_valid"] is True
        assert integrity.json()["coverage"] == "partial"
        assert integrity.json()["verified_events"] == 3
        assert integrity.json()["legacy_events"] == 1
        assert integrity.json()["unverified_events"] == 0
        assert integrity.json()["integrity_errors"] == 0
        assert integrity.json()["anchored"] is False
        assert integrity.json()["anchor_valid"] is None
        assert integrity.json()["chain_head_event_id"] == chained[-1]["id"]
        assert integrity.json()["chain_head"] is not None, integrity.json()
        assert len(integrity.json()["chain_head"]) == 64, integrity.json()

        # An explicitly supplied checkpoint can only be called trusted when
        # the caller has independently retained it outside this database.
        anchored = client.get(
            "/api/audit/integrity",
            params={
                "company_id": company,
                "anchor_event_id": integrity.json()["chain_head_event_id"],
                "anchor_hash": integrity.json()["chain_head"],
            },
            headers=headers,
        )
        assert anchored.status_code == 200, anchored.text
        assert anchored.json()["anchor_valid"] is True
        assert anchored.json()["anchored"] is True
        # Historical unchained rows still prevent strict full-history validity.
        assert anchored.json()["valid"] is False

        # An unchained row appended after the hash chain starts is not
        # classified as legacy data; it must make verification fail.
        with connect() as db:
            inserted = db.execute(
                """INSERT INTO audit_events(
                       company_id,actor_id,entity_type,entity_id,action,
                       correlation_id,details_json
                   ) VALUES(?,?,?,?,?,?,?)""",
                (
                    company, "out-of-band-actor", "contract", "injected-1",
                    "audit.injected", "injected-correlation", "{}",
                ),
            ).lastrowid

        injected = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert injected.status_code == 200
        assert injected.json()["valid"] is False
        assert injected.json()["chain_valid"] is False
        assert injected.json()["coverage"] == "invalid"
        assert injected.json()["unverified_events"] == 1
        assert injected.json()["first_invalid_event_id"] == inserted

        # A privileged out-of-band edit is detected by the manager verifier.
        target = chained[1]
        with connect() as db:
            original_details = db.execute(
                "SELECT details_json FROM audit_events WHERE id=?",
                (target["id"],),
            ).fetchone()["details_json"]
            db.execute("DROP TRIGGER prevent_audit_event_update")
            db.execute(
                "UPDATE audit_events SET details_json=? WHERE id=?",
                ('{"tampered":true}', target["id"]),
            )

        tampered = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert tampered.status_code == 200
        assert tampered.json()["valid"] is False
        assert tampered.json()["chain_valid"] is False
        assert tampered.json()["first_invalid_event_id"] == target["id"]
        assert tampered.json()["unverified_events"] == 1
        assert tampered.json()["integrity_errors"] >= 2

        # Restore the original bytes, then simulate removal of a middle event.
        # The next surviving event must fail its predecessor-link check.
        with connect() as db:
            db.execute(
                "UPDATE audit_events SET details_json=? WHERE id=?",
                (original_details, target["id"]),
            )
            db.execute("DROP TRIGGER prevent_audit_event_delete")
            db.execute("DELETE FROM audit_events WHERE id=?", (target["id"],))

        deleted = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert deleted.status_code == 200
        assert deleted.json()["valid"] is False
        assert deleted.json()["chain_valid"] is False
        assert deleted.json()["first_invalid_event_id"] == chained[2]["id"]
        assert deleted.json()["unverified_events"] == 1
        assert deleted.json()["integrity_errors"] >= 2


def test_audit_integrity_detects_tail_deletion_with_external_checkpoint(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-audit-tail-anchor"
    password = "Audit-Tail-Anchor-Strong-2026"

    with TestClient(app) as client:
        create_user_membership(
            "audit-tail-manager@example.com", "Audit Tail Manager",
            password, company, "manager"
        )
        token = login(client, "audit-tail-manager@example.com", password)
        headers = {"Authorization": f"Bearer {token}"}

        first = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "TAIL-001",
            "title": "قرارداد آزمون checkpoint",
        })
        assert first.status_code == 201
        second = client.post("/api/commercial/suppliers", headers=headers, json={
            "company_id": company,
            "supplier_code": "TAIL-SUP-1",
            "name": "تأمین‌کننده checkpoint",
        })
        assert second.status_code == 201

        initial = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert initial.status_code == 200
        checkpoint = initial.json()
        assert checkpoint["chain_valid"] is True
        assert checkpoint["valid"] is False  # No independent checkpoint supplied.
        assert checkpoint["anchored"] is False
        assert checkpoint["chain_head_event_id"] is not None
        assert checkpoint["chain_head"] is not None

        anchor_params = {
            "company_id": company,
            "anchor_event_id": checkpoint["chain_head_event_id"],
            "anchor_hash": checkpoint["chain_head"],
        }
        anchored_before = client.get(
            "/api/audit/integrity", params=anchor_params, headers=headers
        )
        assert anchored_before.status_code == 200
        assert anchored_before.json()["valid"] is True
        assert anchored_before.json()["anchor_valid"] is True

        # Model a privileged operator bypassing database append-only controls.
        with connect() as db:
            db.execute("DROP TRIGGER prevent_audit_event_delete")
            db.execute(
                "DELETE FROM audit_events WHERE id=?",
                (checkpoint["chain_head_event_id"],),
            )

        unanchored_after = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert unanchored_after.status_code == 200
        assert unanchored_after.json()["chain_valid"] is True
        assert unanchored_after.json()["anchored"] is False
        assert unanchored_after.json()["valid"] is False

        anchored_after = client.get(
            "/api/audit/integrity", params=anchor_params, headers=headers
        )
        assert anchored_after.status_code == 200
        assert anchored_after.json()["anchor_valid"] is False
        assert anchored_after.json()["valid"] is False
        assert anchored_after.json()["first_invalid_event_id"] == checkpoint["chain_head_event_id"]


def test_audit_integrity_verifies_history_across_bounded_pages(monkeypatch):
    from app.audit import write_audit

    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-audit-many-pages"
    password = "Audit-Many-Pages-Strong-2026"
    actor = {"email": "audit-many-pages@example.com"}

    with TestClient(app) as client:
        create_user_membership(
            actor["email"], "Audit Many Pages",
            password, company, "manager"
        )
        with connect() as db:
            for index in range(260):
                write_audit(
                    db,
                    company_id=company,
                    actor=actor,
                    entity_type="test",
                    entity_id=index + 1,
                    action="audit.pagination.test",
                    details={"index": index},
                )

        token = login(client, actor["email"], password)
        headers = {"Authorization": f"Bearer {token}"}
        integrity = client.get(
            f"/api/audit/integrity?company_id={company}", headers=headers
        )
        assert integrity.status_code == 200
        payload = integrity.json()
        assert payload["chain_valid"] is True
        assert payload["coverage"] == "complete"
        assert payload["verified_events"] == 260
        assert payload["chain_head_event_id"] is not None
        assert payload["valid"] is False  # No externally stored checkpoint yet.
