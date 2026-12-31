from __future__ import annotations

from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _raise_audit_outage(*_args, **_kwargs):
    raise OSError("simulated contract audit store outage")


def test_contract_creation_fails_closed_when_audit_cannot_be_committed(monkeypatch):
    company = "contract-create-audit-outage"
    idempotency_key = "contract-create-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr("app.audit.write_audit", _raise_audit_outage)
        response = client.post(
            "/api/contracts",
            headers={"Idempotency-Key": idempotency_key},
            json={
                "company_id": company,
                "contract_number": "AUDIT-CREATE-001",
                "title": "قرارداد آزمون اختلال ممیزی",
            },
        )

        assert response.status_code == 503, response.text
        assert "تغییرات قرارداد ذخیره نشد" in response.json()["detail"]
        assert "simulated contract audit store outage" not in response.text

        with connect() as db:
            contracts = db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            versions = db.execute(
                """SELECT COUNT(*) AS n FROM contract_versions cv
                   JOIN contracts c ON c.id=cv.contract_id
                   WHERE c.company_id=?""",
                (company,),
            ).fetchone()["n"]
            audit_events = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND action='contract.created'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.create'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]

        assert contracts == 0
        assert versions == 0
        assert audit_events == 0
        assert idempotency == 0


def test_contract_metadata_update_fails_closed_when_audit_cannot_be_committed(monkeypatch):
    company = "contract-metadata-audit-outage"
    idempotency_key = "contract-metadata-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        created = client.post(
            "/api/contracts",
            json={
                "company_id": company,
                "contract_number": "AUDIT-META-001",
                "title": "پیش‌نویس اولیه",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        monkeypatch.setattr("app.audit.write_audit", _raise_audit_outage)
        response = client.patch(
            f"/api/contracts/{contract_id}/metadata",
            headers={"Idempotency-Key": idempotency_key},
            json={
                "company_id": company,
                "expected_current_version": 1,
                "contract_number": "AUDIT-META-001-REV",
                "title": "عنوان اصلاح‌شده",
                "contract_type": "service",
                "counterparty_name": "طرف آزمون",
                "counterparty_registration_no": "REG-AUDIT-001",
                "responsible_person": "واحد قراردادها",
                "amount_minor": 150000,
                "currency": "IRR",
                "notes": "ثبت باید هنگام اختلال ممیزی بازگردانی شود",
            },
        )

        assert response.status_code == 503, response.text
        assert "تغییرات قرارداد ذخیره نشد" in response.json()["detail"]
        assert "simulated contract audit store outage" not in response.text

        with connect() as db:
            contract = db.execute(
                """SELECT contract_number,title,current_version,status,archive_status
                   FROM contracts WHERE id=? AND company_id=?""",
                (contract_id, company),
            ).fetchone()
            versions = db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?",
                (contract_id,),
            ).fetchone()["n"]
            audit_events = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.metadata_updated'""",
                (company, str(contract_id)),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation=?
                     AND idempotency_key=?""",
                (company, f"contracts.metadata.update:{contract_id}", idempotency_key),
            ).fetchone()["n"]

        assert contract["contract_number"] == "AUDIT-META-001"
        assert contract["title"] == "پیش‌نویس اولیه"
        assert contract["current_version"] == 1
        assert contract["status"] == "draft"
        assert contract["archive_status"] == "active"
        assert versions == 1
        assert audit_events == 0
        assert idempotency == 0

def test_contract_submission_fails_closed_when_audit_cannot_be_committed(monkeypatch):
    company = "contract-submit-audit-outage"
    idempotency_key = "contract-submit-audit-failure-001"

    with TestClient(app, raise_server_exceptions=False) as client:
        created = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "AUDIT-SUBMIT-001",
            "title": "قرارداد آزمون توقف ارسال برای تأیید",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        monkeypatch.setattr("app.audit.write_audit", _raise_audit_outage)
        response = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=1",
            headers={"Idempotency-Key": idempotency_key},
        )

        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated contract audit store outage" not in response.text

        with connect() as db:
            contract = db.execute(
                "SELECT status,current_version FROM contracts WHERE id=? AND company_id=?",
                (contract_id, company),
            ).fetchone()
            submitted_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract'
                     AND entity_id=? AND action='contract.submitted'""",
                (company, str(contract_id)),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.submit_for_approval'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]

        assert contract["status"] == "draft"
        assert contract["current_version"] == 1
        assert submitted_audits == 0
        assert idempotency == 0


def test_supplier_creation_fails_closed_when_audit_cannot_be_committed(monkeypatch):
    company = "supplier-create-audit-outage"
    idempotency_key = "supplier-create-audit-failure-001"

    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr("app.audit.write_audit", _raise_audit_outage)
        response = client.post(
            "/api/commercial/suppliers",
            headers={"Idempotency-Key": idempotency_key},
            json={
                "company_id": company,
                "supplier_code": "AUDIT-SUPPLIER-001",
                "name": "تأمین‌کننده آزمون اختلال ممیزی",
                "email": "audit-supplier@example.com",
            },
        )

        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated contract audit store outage" not in response.text

        with connect() as db:
            suppliers = db.execute(
                "SELECT COUNT(*) AS n FROM suppliers WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            supplier_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='supplier'
                     AND action='supplier.created'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='commercial.supplier.create'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]

        assert suppliers == 0
        assert supplier_audits == 0
        assert idempotency == 0

