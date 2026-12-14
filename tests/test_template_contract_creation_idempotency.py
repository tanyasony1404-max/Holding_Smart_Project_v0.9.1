from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient

from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def _publish_company_template(client, company_id):
    created = client.post("/api/templates", json={
        "company_id": company_id,
        "code": "TPL-IDEM",
        "name": "الگوی آزمون جلوگیری از ثبت تکراری",
        "body": "متن ثابت نسخه منتشرشده الگو",
        "category": "خدمات",
        "scope": "company",
    })
    assert created.status_code == 201, created.text
    template_id = created.json()["id"]
    for action in ("submit", "approve", "publish"):
        response = client.post(
            "/api/templates/" + str(template_id) + "/" + action + "?company_id=" + company_id
        )
        assert response.status_code == 200, response.text
    return template_id


def _contract_payload(company_id, contract_number="TPL-IDEM-001", title="قرارداد خدمات"):
    return {
        "company_id": company_id,
        "contract_number": contract_number,
        "title": title,
        "created_by": "dashboard-test",
        "contract_type": "service",
        "counterparty_name": "شرکت طرف قرارداد",
        "counterparty_registration_no": "14001234567",
        "responsible_person": "مدیر قرارداد",
        "amount_minor": 125000,
        "currency": "IRR",
        "start_date": "2027-01-01",
        "end_date": "2027-12-31",
        "notes": "ساخته‌شده از الگوی مصوب",
    }


def _create_from_template(client, template_id, payload, key):
    return client.post(
        "/api/templates/" + str(template_id) + "/contracts",
        json=payload,
        headers={"Idempotency-Key": key},
    )


def test_template_contract_creation_replays_exact_response_and_all_side_effects_once():
    company_id = "template-contract-idem-replay"
    with TestClient(app) as client:
        template_id = _publish_company_template(client, company_id)
        payload = _contract_payload(company_id)
        key = "template-contract-create-replay-0001"

        first = _create_from_template(client, template_id, payload, key)
        assert first.status_code == 201, first.text

        # A committed replay must remain recoverable after the source template is retired.
        retired = client.post(
            "/api/templates/" + str(template_id) + "/retire?company_id=" + company_id
        )
        assert retired.status_code == 200, retired.text

        replay = _create_from_template(client, template_id, payload, key)
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        contract_id = first.json()["id"]
        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=? AND contract_number=?",
                (company_id, payload["contract_number"]),
            ).fetchone()["n"] == 1
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?",
                (contract_id,),
            ).fetchone()["n"] == 1
            assert db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_id=?
                     AND action='contract.created_from_template'""",
                (company_id, str(contract_id)),
            ).fetchone()["n"] == 1
            assert db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation=? AND idempotency_key=?""",
                (company_id, "contracts.template.create:" + str(template_id), key),
            ).fetchone()["n"] == 1


def test_template_contract_creation_rejects_key_payload_mismatch_and_keeps_number_conflict():
    company_id = "template-contract-idem-conflict"
    with TestClient(app) as client:
        template_id = _publish_company_template(client, company_id)
        payload = _contract_payload(company_id, "TPL-IDEM-002", "قرارداد اولیه")
        key = "template-contract-create-mismatch-0001"

        first = _create_from_template(client, template_id, payload, key)
        assert first.status_code == 201, first.text

        mismatch = _create_from_template(
            client, template_id, {**payload, "title": "عنوان متفاوت"}, key
        )
        assert mismatch.status_code == 409, mismatch.text

        duplicate_number = _create_from_template(
            client, template_id, {**payload, "title": "درخواست مستقل"},
            "template-contract-create-other-0001",
        )
        assert duplicate_number.status_code == 409, duplicate_number.text

        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=?",
                (company_id,),
            ).fetchone()["n"] == 1
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?",
                (first.json()["id"],),
            ).fetchone()["n"] == 1
            assert db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND action='contract.created_from_template'""",
                (company_id,),
            ).fetchone()["n"] == 1


def test_concurrent_template_contract_creation_with_same_key_creates_one_contract():
    company_id = "template-contract-idem-concurrent"
    with TestClient(app) as client:
        template_id = _publish_company_template(client, company_id)
        payload = _contract_payload(company_id, "TPL-IDEM-003")
        key = "template-contract-create-concurrent-0001"
        barrier = Barrier(2)

        def create():
            barrier.wait(timeout=10)
            return _create_from_template(client, template_id, payload, key)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        contract_id = responses[0].json()["id"]
        with connect() as db:
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=?",
                (company_id,),
            ).fetchone()["n"] == 1
            assert db.execute(
                "SELECT COUNT(*) AS n FROM contract_versions WHERE contract_id=?",
                (contract_id,),
            ).fetchone()["n"] == 1
            assert db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND action='contract.created_from_template'""",
                (company_id,),
            ).fetchone()["n"] == 1


def test_template_contract_creation_dashboard_persists_retry_key_and_guards_double_submit():
    source = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "TEMPLATE_CONTRACT_CREATE_PENDING_KEYS" in source
    assert "templateContractCreateIdempotencyKey(scope, payload)" in source
    assert 'headers: { "Idempotency-Key": idempotencyKey }' in source
    assert "if (submit?.disabled) return;" in source
    assert "finally {" in source
