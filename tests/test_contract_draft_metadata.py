import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _create_contract(client, company="company-draft-metadata", **extra):
    payload = {
        "company_id": company,
        "contract_number": "DRAFT-META-001",
        "title": "قرارداد اولیه",
        "contract_type": "service",
        "counterparty_name": "شرکت الف",
        "counterparty_registration_no": "REG-001",
        "responsible_person": "مسئول قرارداد",
        "amount_minor": 120000,
        "currency": "IRR",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "notes": "یادداشت نسخه اول",
    }
    payload.update(extra)
    response = client.post("/api/contracts", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _patch(client, contract_id, company, version, changes, key="draft-meta-idempotency-0001", headers=None):
    return client.patch(
        f"/api/contracts/{contract_id}/draft-metadata?company_id={company}",
        headers={**(headers or {}), "Idempotency-Key": key},
        json={"expected_current_version": version, **changes},
    )


def test_draft_metadata_update_creates_immutable_version_and_metadata_snapshot():
    with TestClient(app) as client:
        created = _create_contract(client)
        contract_id = created["id"]
        updated = _patch(
            client,
            contract_id,
            created["company_id"],
            1,
            {
                "title": "قرارداد اصلاح‌شده",
                "counterparty_name": "شرکت ب",
                "currency": "usd",
                "amount_minor": 250000,
                "end_date": "2027-01-31",
            },
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["current_version"] == 2
        assert body["approved_version"] is None
        assert body["status"] == "draft"
        assert body["title"] == "قرارداد اصلاح‌شده"
        assert body["counterparty_name"] == "شرکت ب"
        assert body["currency"] == "USD"
        assert body["amount_minor"] == 250000
        assert body["end_date"] == "2027-01-31"

        with connect() as db:
            versions = db.execute(
                "SELECT * FROM contract_versions WHERE contract_id=? ORDER BY version_number",
                (contract_id,),
            ).fetchall()
            audit = db.execute(
                "SELECT action,version_number,details_json FROM audit_events "
                "WHERE entity_type='contract' AND entity_id=? AND action='contract.draft_metadata_updated'",
                (str(contract_id),),
            ).fetchone()
        assert [row["version_number"] for row in versions] == [1, 2]
        v1 = json.loads(versions[0]["metadata_snapshot_json"])
        v2 = json.loads(versions[1]["metadata_snapshot_json"])
        assert v1["counterparty_name"] == "شرکت الف"
        assert v1["currency"] == "IRR"
        assert v2["counterparty_name"] == "شرکت ب"
        assert v2["currency"] == "USD"
        assert versions[0]["title_snapshot"] == "قرارداد اولیه"
        assert versions[1]["title_snapshot"] == "قرارداد اصلاح‌شده"
        assert audit["version_number"] == 2
        audit_details = json.loads(audit["details_json"])
        assert audit_details["from_version"] == 1
        assert audit_details["to_version"] == 2
        assert set(audit_details["changed_fields"]) == {
            "title", "counterparty_name", "currency", "amount_minor", "end_date"
        }
        assert "شرکت ب" not in audit["details_json"]


def test_metadata_update_copies_current_legal_body_and_idempotency_replays():
    with TestClient(app) as client:
        created = _create_contract(client)
        contract_id = created["id"]
        version2 = client.post(
            f"/api/contracts/{contract_id}/versions?company_id={created['company_id']}",
            json={"title": "نسخه متنی دوم", "body": "متن حقوقی با حفظ فاصله‌ها  \nپاراگراف دوم", "created_by": "test"},
        )
        assert version2.status_code == 201, version2.text
        legal_body = "متن حقوقی با حفظ فاصله‌ها  \nپاراگراف دوم"
        first = _patch(
            client, contract_id, created["company_id"], 2,
            {"notes": "یادداشت جدید"}, key="draft-meta-replay-key-0001",
        )
        assert first.status_code == 200, first.text
        replay = _patch(
            client, contract_id, created["company_id"], 2,
            {"notes": "یادداشت جدید"}, key="draft-meta-replay-key-0001",
        )
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("Idempotency-Replayed") == "true"
        assert replay.json()["current_version"] == 3
        conflict = _patch(
            client, contract_id, created["company_id"], 2,
            {"notes": "محتوای متفاوت"}, key="draft-meta-replay-key-0001",
        )
        assert conflict.status_code == 409

        with connect() as db:
            rows = db.execute(
                "SELECT version_number,title_snapshot,body_snapshot,metadata_snapshot_json "
                "FROM contract_versions WHERE contract_id=? ORDER BY version_number",
                (contract_id,),
            ).fetchall()
        assert [row["version_number"] for row in rows] == [1, 2, 3]
        assert rows[1]["body_snapshot"] == legal_body
        assert rows[2]["body_snapshot"] == legal_body
        assert json.loads(rows[2]["metadata_snapshot_json"])["notes"] == "یادداشت جدید"


def test_metadata_update_rejects_stale_version_and_non_draft_state():
    with TestClient(app) as client:
        created = _create_contract(client)
        contract_id, company = created["id"], created["company_id"]
        current = _patch(client, contract_id, company, 1, {"notes": "نسخه دوم"}, key="draft-meta-stale-test-0001")
        assert current.status_code == 200
        stale = _patch(client, contract_id, company, 1, {"notes": "ویرایش قدیمی"}, key="draft-meta-stale-test-0002")
        assert stale.status_code == 409
        submitted = client.post(f"/api/contracts/{contract_id}/transition?target=review&company_id={company}")
        assert submitted.status_code == 200, submitted.text
        locked = _patch(client, contract_id, company, 2, {"notes": "نباید ویرایش شود"}, key="draft-meta-nondraft-0001")
        assert locked.status_code == 409
        with connect() as db:
            count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?", (contract_id,)
            ).fetchone()["n"]
        assert count == 2


def test_metadata_update_validates_fields_and_date_range_without_side_effects():
    with TestClient(app) as client:
        created = _create_contract(client)
        contract_id, company = created["id"], created["company_id"]
        reversed_dates = _patch(
            client, contract_id, company, 1,
            {"start_date": "2027-02-01", "end_date": "2027-01-01"},
            key="draft-meta-bad-dates-0001",
        )
        assert reversed_dates.status_code == 422
        empty_title = _patch(
            client, contract_id, company, 1, {"title": "   "},
            key="draft-meta-empty-title-0001",
        )
        assert empty_title.status_code == 422
        null_currency = _patch(
            client, contract_id, company, 1, {"currency": None},
            key="draft-meta-null-currency-001",
        )
        assert null_currency.status_code == 422
        unexpected = _patch(
            client, contract_id, company, 1, {"contract_number": "CHANGE-ME"},
            key="draft-meta-extra-field-0001",
        )
        assert unexpected.status_code == 422
        empty_patch = _patch(
            client, contract_id, company, 1, {},
            key="draft-meta-empty-patch-0001",
        )
        assert empty_patch.status_code == 422
        with connect() as db:
            count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?", (contract_id,)
            ).fetchone()["n"]
        assert count == 1


def test_metadata_update_requires_specialist_role_and_company_membership(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    with TestClient(app) as client:
        create_user_membership(
            "draft-reader@example.com", "Draft Reader", "Reader-Strong-Password-2026",
            "company-secure-draft", "user",
        )
        create_user_membership(
            "draft-specialist@example.com", "Draft Specialist", "Specialist-Strong-Password-2026",
            "company-secure-draft", "specialist",
        )
        reader_token = client.post("/api/auth/login", json={
            "email": "draft-reader@example.com", "password": "Reader-Strong-Password-2026"
        }).json()["access_token"]
        specialist_token = client.post("/api/auth/login", json={
            "email": "draft-specialist@example.com", "password": "Specialist-Strong-Password-2026"
        }).json()["access_token"]
        reader = {"Authorization": f"Bearer {reader_token}"}
        specialist = {"Authorization": f"Bearer {specialist_token}"}
        create_payload = {
            "company_id": "company-secure-draft",
            "contract_number": "DRAFT-META-001",
            "title": "قرارداد اولیه",
        }
        created_response = client.post("/api/contracts", headers=specialist, json=create_payload)
        assert created_response.status_code == 201, created_response.text
        created = created_response.json()

        denied = _patch(
            client, created["id"], created["company_id"], 1, {"notes": "نباید"},
            key="draft-meta-role-denied-0001", headers=reader,
        )
        assert denied.status_code == 403
        allowed = _patch(
            client, created["id"], created["company_id"], 1, {"notes": "تغییر مجاز"},
            key="draft-meta-role-allowed-001", headers=specialist,
        )
        assert allowed.status_code == 200, allowed.text
        cross_company = _patch(
            client, created["id"], "another-company", 2, {"notes": "نباید"},
            key="draft-meta-cross-tenant-01", headers=specialist,
        )
        assert cross_company.status_code == 403


def test_concurrent_metadata_updates_with_same_expected_version_serialize():
    with TestClient(app) as client:
        created = _create_contract(client)
        contract_id, company = created["id"], created["company_id"]
        barrier = Barrier(2)

        def update(index):
            barrier.wait(timeout=5)
            return _patch(
                client, contract_id, company, 1, {"notes": f"هم‌زمان {index}"},
                key=f"draft-meta-concurrent-{index:04d}",
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(update, (1, 2)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        with connect() as db:
            row = db.execute(
                "SELECT current_version FROM contracts WHERE id=?", (contract_id,)
            ).fetchone()
            count = db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?", (contract_id,)
            ).fetchone()["n"]
        assert row["current_version"] == 2
        assert count == 2
