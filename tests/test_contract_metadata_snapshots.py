from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.main import app
from app.workflow import initialize_workflow


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def publish_template(client, company_id, code):
    created = client.post("/api/templates", json={
        "company_id": company_id,
        "code": code,
        "name": "الگوی آزمون snapshot",
        "category": "خدمات",
        "body": "متن منتشرشده الگو",
        "scope": "company",
    })
    assert created.status_code == 201, created.text
    template_id = created.json()["id"]
    for action in ("submit", "approve", "publish"):
        response = client.post(
            f"/api/templates/{template_id}/{action}?company_id={company_id}"
        )
        assert response.status_code == 200, response.text
    return template_id


def snapshots(contract_id):
    with connect() as db:
        return db.execute(
            """SELECT version_number,title_snapshot,body_snapshot,metadata_snapshot_json
               FROM contract_versions WHERE contract_id=? ORDER BY version_number""",
            (contract_id,),
        ).fetchall()


def test_direct_create_add_version_and_draft_metadata_edit_pin_each_snapshot():
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": "metadata-snapshot-direct",
            "contract_number": "META-DIRECT-001",
            "title": "قرارداد اول",
            "contract_type": "service",
            "counterparty_name": "شرکت الف",
            "counterparty_registration_no": "REG-A",
            "responsible_person": "مسئول الف",
            "amount_minor": 100000,
            "currency": "IRR",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "notes": "نسخه اولیه",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]
        v1 = json.loads(snapshots(contract_id)[0]["metadata_snapshot_json"])
        assert v1["counterparty_name"] == "شرکت الف"
        assert v1["currency"] == "IRR"

        version2 = client.post(
            f"/api/contracts/{contract_id}/versions?company_id=metadata-snapshot-direct",
            json={"title": "نسخه متنی دوم", "body": "متن حقوقی نسخه دوم", "created_by": "test"},
        )
        assert version2.status_code == 201, version2.text
        rows = snapshots(contract_id)
        v2 = json.loads(rows[1]["metadata_snapshot_json"])
        assert v2 == v1
        assert rows[1]["body_snapshot"] == "متن حقوقی نسخه دوم"

        edit = client.patch(
            f"/api/contracts/{contract_id}/metadata",
            json={
                "company_id": "metadata-snapshot-direct",
                "contract_number": "META-DIRECT-001",
                "title": "نسخه سوم با مشخصات جدید",
                "contract_type": "goods_purchase",
                "counterparty_name": "شرکت ب",
                "counterparty_registration_no": "REG-B",
                "responsible_person": "مسئول ب",
                "amount_minor": 250000,
                "currency": "usd",
                "start_date": "2026-02-01",
                "end_date": "2027-01-31",
                "notes": "اصلاح مشخصات نسخه سوم",
                "expected_current_version": 2,
            },
            headers={"Idempotency-Key": "metadata-snapshot-edit-key-0001"},
        )
        assert edit.status_code == 200, edit.text
        rows = snapshots(contract_id)
        assert [row["version_number"] for row in rows] == [1, 2, 3]
        assert json.loads(rows[0]["metadata_snapshot_json"]) == v1
        assert json.loads(rows[1]["metadata_snapshot_json"]) == v1
        v3 = json.loads(rows[2]["metadata_snapshot_json"])
        assert v3["contract_type"] == "goods_purchase"
        assert v3["counterparty_name"] == "شرکت ب"
        assert v3["currency"] == "USD"
        assert v3["notes"] == "اصلاح مشخصات نسخه سوم"
        assert rows[0]["title_snapshot"] == "قرارداد اول"
        assert rows[2]["title_snapshot"] == "نسخه سوم با مشخصات جدید"


def test_template_created_contract_pins_the_metadata_at_registration():
    with TestClient(app) as client:
        company = "metadata-snapshot-template"
        template_id = publish_template(client, company, "META-TPL-001")
        created = client.post(
            f"/api/templates/{template_id}/contracts",
            json={
                "company_id": company,
                "contract_number": "META-TPL-CTR-001",
                "title": "قرارداد از الگو",
                "contract_type": "service",
                "counterparty_name": "طرف الگو",
                "counterparty_registration_no": "TPL-REG",
                "responsible_person": "مدیر الگو",
                "amount_minor": 90000,
                "currency": "eur",
                "start_date": "2027-01-01",
                "end_date": "2027-06-30",
                "notes": "ایجاد از نسخه منتشرشده",
                "created_by": "test",
            },
        )
        assert created.status_code == 201, created.text
        row = snapshots(created.json()["id"])[0]
        metadata = json.loads(row["metadata_snapshot_json"])
        assert metadata["counterparty_name"] == "طرف الگو"
        assert metadata["currency"] == "EUR"
        assert row["body_snapshot"] == "متن منتشرشده الگو"


def test_approved_contract_request_conversion_pins_request_metadata():
    with TestClient(app) as client:
        company = "metadata-snapshot-request"
        template_id = publish_template(client, company, "META-REQ-TPL")
        request = client.post("/api/contract-requests", json={
            "company_id": company,
            "department": "معاونت فناوری",
            "requester_name": "کارشناس درخواست",
            "contract_type": "service",
            "subject": "خدمات پشتیبانی",
            "justification": "تداوم خدمت",
            "proposed_counterparty_name": "شرکت خدماتی",
            "budget_reference": "BUD-META",
            "amount_minor": 350000,
            "currency": "irr",
            "needed_by": "2027-03-01",
            "priority": "high",
            "conflict_of_interest": "not_declared",
        })
        assert request.status_code == 201, request.text
        request_id = request.json()["id"]
        assert client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id={company}"
        ).status_code == 200
        decision = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id={company}",
            json={"decision":"approved","comment":"تأیید تهیه پیش‌نویس"},
        )
        assert decision.status_code == 200, decision.text
        converted = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id={company}",
            headers={"Idempotency-Key":"metadata-request-convert-key-0001"},
            json={
                "template_id":template_id,
                "contract_number":"META-REQ-CTR-001",
                "title":"قرارداد از درخواست",
            },
        )
        assert converted.status_code == 201, converted.text
        contract_id = converted.json()["contract"]["id"]
        row = snapshots(contract_id)[0]
        metadata = json.loads(row["metadata_snapshot_json"])
        assert metadata["contract_type"] == "service"
        assert metadata["counterparty_name"] == "شرکت خدماتی"
        assert metadata["responsible_person"] == "کارشناس درخواست"
        assert metadata["currency"] == "IRR"
        assert metadata["amount_minor"] == 350000
        assert "درخواست مرتبط:" in metadata["notes"]


def test_amendment_child_pins_its_own_metadata_without_changing_parent():
    with TestClient(app) as client:
        company = "metadata-snapshot-amendment"
        template_id = publish_template(client, company, "META-AMD-TPL")
        parent = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number":"META-PARENT-001",
            "title":"قرارداد مادر",
            "contract_type":"service",
            "counterparty_name":"شرکت مادر",
            "counterparty_registration_no":"PARENT-REG",
            "responsible_person":"مسئول مادر",
            "amount_minor":500000,
            "currency":"IRR",
            "start_date":"2026-01-01",
            "end_date":"2026-12-31",
            "notes":"یادداشت مادر",
        })
        assert parent.status_code == 201, parent.text
        parent_id=parent.json()["id"]
        version=client.post(
            f"/api/contracts/{parent_id}/versions?company_id={company}",
            json={"title":"نسخه مبنای تأییدشده","body":"متن حقوقی مبنا","created_by":"test"},
        )
        assert version.status_code == 201, version.text
        with connect() as db:
            db.execute(
                "UPDATE contracts SET status='approved',approved_version=current_version WHERE id=?",
                (parent_id,),
            )
        created=client.post(
            f"/api/contracts/{parent_id}/amendments?company_id={company}",
            json={
                "template_id":template_id,
                "contract_number":"META-PARENT-AMD-001",
                "title":"الحاقیه اول",
                "amendment_type":"modifying",
                "reason":"تغییر توافق‌شده دامنه خدمات",
                "change_summary":"اصلاح زمان‌بندی و مبلغ",
                "before_text":"متن حقوقی مبنا",
                "after_text":"متن اصلاح‌شده الحاقیه",
                "amount_minor":650000,
                "currency":"usd",
                "start_date":"2026-02-01",
                "end_date":"2027-02-01",
            },
        )
        assert created.status_code == 201, created.text
        child_id=created.json()["amendment_contract_id"]
        child_row=snapshots(child_id)[0]
        metadata=json.loads(child_row["metadata_snapshot_json"])
        assert metadata["contract_type"] == "amendment"
        assert metadata["counterparty_name"] == "شرکت مادر"
        assert metadata["amount_minor"] == 650000
        assert metadata["currency"] == "USD"
        parent_v2=json.loads(snapshots(parent_id)[1]["metadata_snapshot_json"])
        assert parent_v2["counterparty_name"] == "شرکت مادر"


def test_sqlite_legacy_upgrade_only_backfills_current_metadata_snapshot():
    with TestClient(app) as client:
        created=client.post("/api/contracts",json={
            "company_id":"metadata-snapshot-legacy",
            "contract_number":"META-LEGACY-001",
            "title":"قرارداد قدیمی",
            "contract_type":"nda",
            "counterparty_name":"طرف فعلی",
            "responsible_person":"مسئول فعلی",
            "currency":"IRR",
        })
        assert created.status_code == 201, created.text
        contract_id=created.json()["id"]
        # Emulate an older SQLite file which predates the new snapshot column.
        with connect() as db:
            db.execute("ALTER TABLE contract_versions DROP COLUMN metadata_snapshot_json")
        initialize_workflow()
        with connect() as db:
            columns={row["name"] for row in db.execute("PRAGMA table_info(contract_versions)")}
            row=db.execute(
                "SELECT version_number,metadata_snapshot_json FROM contract_versions WHERE contract_id=?",
                (contract_id,),
            ).fetchone()
        assert "metadata_snapshot_json" in columns
        # Legacy rows cannot be reconstructed without altering the immutable ledger.
        assert json.loads(row["metadata_snapshot_json"]) == {}
        with connect() as db:
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                db.execute(
                    "UPDATE contract_versions SET metadata_snapshot_json=? "
                    "WHERE contract_id=? AND version_number=?",
                    ('{"counterparty_name":"guessed"}', contract_id, 1),
                )
