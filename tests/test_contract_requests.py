from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def publish_company_template(client, template_id, company_id):
    assert client.post(f"/api/templates/{template_id}/submit?company_id={company_id}").status_code == 200
    assert client.post(f"/api/templates/{template_id}/approve?company_id={company_id}").status_code == 200
    assert client.post(f"/api/templates/{template_id}/publish?company_id={company_id}").status_code == 200


def request_payload(**overrides):
    payload = {
        "company_id": "request-company",
        "department": "معاونت فناوری",
        "requester_name": "کارشناس درخواست",
        "contract_type": "service",
        "subject": "خدمات پشتیبانی سامانه",
        "justification": "تداوم خدمت و رفع نیاز عملیاتی",
        "proposed_counterparty_name": "شرکت خدماتی نمونه",
        "budget_reference": "BUD-1405-07",
        "amount_minor": 2500000,
        "currency": "irr",
        "needed_by": "2027-01-15",
        "priority": "high",
        "conflict_of_interest": "not_declared",
    }
    payload.update(overrides)
    return payload


def test_request_creation_tracking_search_and_tenant_scope():
    with TestClient(app) as client:
        created = client.post("/api/contract-requests", json=request_payload())
        assert created.status_code == 201
        row = created.json()
        assert row["request_number"].startswith("CR-")
        assert row["status"] == "submitted"
        assert row["currency"] == "IRR"
        assert row["needed_by"] == "2027-01-15"
        assert row["amount_minor"] == 2500000
        assert row["created_by"] == "anonymous-development"

        second = client.post(
            "/api/contract-requests",
            json=request_payload(
                company_id="request-company",
                subject="خرید تجهیزات",
                contract_type="goods_purchase",
                priority="urgent",
            ),
        )
        assert second.status_code == 201

        filtered = client.get(
            "/api/contract-requests?company_id=request-company&status=submitted&contract_type=service"
        )
        assert filtered.status_code == 200
        assert [item["id"] for item in filtered.json()] == [row["id"]]

        searched = client.get(
            "/api/contract-requests?company_id=request-company&q=%D8%B3%D8%A7%D9%85%D8%A7%D9%86%D9%87"
        )
        assert searched.status_code == 200
        assert [item["id"] for item in searched.json()] == [row["id"]]

        other_tenant = client.get(
            "/api/contract-requests?company_id=other-company"
        )
        assert other_tenant.status_code == 200
        assert other_tenant.json() == []


def test_contract_request_creation_idempotency_replays_and_rejects_payload_mismatch():
    with TestClient(app) as client:
        headers = {"Idempotency-Key": "contract-request-idempotency-2026"}
        payload = request_payload(subject="  خرید خدمات پشتیبانی  ")
        first = client.post("/api/contract-requests", headers=headers, json=payload)
        assert first.status_code == 201, first.text

        replay = client.post(
            "/api/contract-requests",
            headers=headers,
            json=request_payload(subject="خرید خدمات پشتیبانی"),
        )
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.post(
            "/api/contract-requests",
            headers=headers,
            json=request_payload(subject="درخواست متفاوت"),
        )
        assert mismatch.status_code == 409, mismatch.text

        rows = client.get("/api/contract-requests?company_id=request-company")
        assert rows.status_code == 200
        assert len(rows.json()) == 1
        request_id = first.json()["id"]
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE entity_type='contract_request' AND entity_id=?",
                (request_id,),
            ).fetchone()["total"]
        assert audit_count == 1


def test_contract_request_sqlite_idempotency_serializes_concurrent_same_key_requests():
    with TestClient(app) as client:
        headers = {"Idempotency-Key": "contract-request-sqlite-race-2026"}
        payload = request_payload(subject="درخواست هم‌زمان قرارداد")
        barrier = Barrier(2)

        def submit_same_request():
            barrier.wait(timeout=10)
            return client.post("/api/contract-requests", headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit_same_request),
                executor.submit(submit_same_request),
            ]
            responses = [future.result(timeout=20) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        rows = client.get("/api/contract-requests?company_id=request-company")
        assert rows.status_code == 200
        assert len(rows.json()) == 1


def test_request_review_requires_order_and_rejection_reason():
    with TestClient(app) as client:
        row = client.post(
            "/api/contract-requests", json=request_payload()
        ).json()
        request_id = row["id"]

        direct_decision = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "باید رد شود"},
        )
        assert direct_decision.status_code == 409

        started = client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id=request-company"
        )
        assert started.status_code == 200
        assert started.json()["status"] == "under_review"

        missing_rejection_reason = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "rejected", "comment": "   "},
        )
        assert missing_rejection_reason.status_code == 422

        rejected = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "rejected", "comment": "بودجه یا مستند پشتیبان ارائه نشده است"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["decision_comment"] == "بودجه یا مستند پشتیبان ارائه نشده است"

        repeated = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "تغییر تصمیم"},
        )
        assert repeated.status_code == 409


def test_request_validation_rejects_invalid_amount_currency_and_conflict_declaration():
    with TestClient(app) as client:
        assert client.post(
            "/api/contract-requests",
            json=request_payload(amount_minor=-1),
        ).status_code == 422
        assert client.post(
            "/api/contract-requests",
            json=request_payload(currency="RIAL"),
        ).status_code == 422
        assert client.post(
            "/api/contract-requests",
            json=request_payload(conflict_of_interest="declared", conflict_details=""),
        ).status_code == 422
        for field in ("requester_name", "subject", "justification"):
            assert client.post(
                "/api/contract-requests",
                json=request_payload(**{field: "   "}),
            ).status_code == 422


def test_request_review_requires_manager_role(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    email = "request-specialist@example.com"
    password = "Request-Role-Test-Password-2026"
    with TestClient(app) as client:
        create_user_membership(
            email, "Contract Request Specialist", password,
            "request-company", "specialist"
        )
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        created = client.post(
            "/api/contract-requests",
            headers=headers,
            json=request_payload(),
        )
        assert created.status_code == 201
        denied = client.post(
            f"/api/contract-requests/{created.json()['id']}/start-review?company_id=request-company",
            headers=headers,
        )
        assert denied.status_code == 403



def test_approved_request_converts_to_one_draft_contract_from_selected_template():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "request-company",
            "code": "SERVICE-BASE",
            "name": "الگوی خدمات",
            "category": "خدمات",
            "body": "متن پایه قرارداد خدمات",
            "scope": "company",
        })
        assert template.status_code == 201
        publish_company_template(client, template.json()["id"], "request-company")

        request_row = client.post(
            "/api/contract-requests", json=request_payload()
        ).json()
        request_id = request_row["id"]
        assert client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id=request-company"
        ).status_code == 200
        approved = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "تأیید برای تهیه پیش‌نویس"},
        )
        assert approved.status_code == 200
        assert approved.json()["contract_id"] is None

        conversion_headers = {
            "Idempotency-Key": "contract-request-convert-idempotency-2026"
        }
        conversion_payload = {
            "template_id": template.json()["id"],
            "contract_number": "CTR-REQUEST-001",
            "title": "قرارداد خدمات پشتیبانی",
        }
        converted = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id=request-company",
            headers=conversion_headers,
            json=conversion_payload,
        )
        assert converted.status_code == 201, converted.text

        replayed = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id=request-company",
            headers=conversion_headers,
            json=conversion_payload,
        )
        assert replayed.status_code == 201, replayed.text
        assert replayed.headers.get("idempotency-replayed") == "true"
        assert replayed.json() == converted.json()

        key_mismatch = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id=request-company",
            headers=conversion_headers,
            json={**conversion_payload, "title": "عنوان متفاوت"},
        )
        assert key_mismatch.status_code == 409, key_mismatch.text
        request_link = converted.json()["request"]
        contract = converted.json()["contract"]
        assert request_link["contract_id"] == contract["id"]
        assert request_link["status"] == "approved"
        assert contract["status"] == "draft"
        assert contract["contract_number"] == "CTR-REQUEST-001"
        assert contract["contract_type"] == "service"
        assert contract["counterparty_name"] == "شرکت خدماتی نمونه"
        assert contract["responsible_person"] == "کارشناس درخواست"
        assert contract["amount_minor"] == 2500000
        assert contract["currency"] == "IRR"
        assert contract["source_template_id"] == template.json()["id"]
        assert contract["source_template_version"] == 1
        assert "درخواست مرتبط: " + request_row["request_number"] in contract["notes"]

        versions = client.get(
            f"/api/contracts/{contract['id']}/versions?company_id=request-company"
        )
        assert versions.status_code == 200
        assert versions.json()[0]["body_snapshot"] == "متن پایه قرارداد خدمات"

        listed = client.get("/api/contract-requests?company_id=request-company")
        assert listed.status_code == 200
        assert listed.json()[0]["contract_id"] == contract["id"]

        duplicate = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id=request-company",
            json={
                "template_id": template.json()["id"],
                "contract_number": "CTR-REQUEST-DUP",
                "title": "قرارداد تکراری",
            },
        )
        assert duplicate.status_code == 409
        contracts = client.get("/api/contracts?company_id=request-company")
        assert len(contracts.json()) == 1
        with connect() as db:
            conversion_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.request.convert'",
                ("request-company",),
            ).fetchone()["total"]
        assert conversion_count == 1


def test_request_conversion_requires_approval_and_company_owned_template():
    with TestClient(app) as client:
        request_row = client.post(
            "/api/contract-requests", json=request_payload()
        ).json()
        own_template = client.post("/api/templates", json={
            "company_id": "request-company", "code": "OWN-1",
            "name": "الگوی شرکت", "body": "متن الگو",
        }).json()
        other_template = client.post("/api/templates", json={
            "company_id": "another-company", "code": "OTHER-1",
            "name": "الگوی شرکت دیگر", "body": "نباید استفاده شود",
        }).json()

        not_approved = client.post(
            f"/api/contract-requests/{request_row['id']}/create-contract?company_id=request-company",
            json={"template_id": own_template["id"], "contract_number": "CTR-NO", "title": "نباید ساخته شود"},
        )
        assert not_approved.status_code == 409

        client.post(
            f"/api/contract-requests/{request_row['id']}/start-review?company_id=request-company"
        )
        client.post(
            f"/api/contract-requests/{request_row['id']}/decision?company_id=request-company",
            json={"decision": "approved", "comment": "تأیید شد"},
        )

        wrong_company_template = client.post(
            f"/api/contract-requests/{request_row['id']}/create-contract?company_id=request-company",
            json={"template_id": other_template["id"], "contract_number": "CTR-WRONG", "title": "الگوی غیرمجاز"},
        )
        assert wrong_company_template.status_code == 404

        publish_company_template(client, own_template["id"], "request-company")
        created = client.post(
            f"/api/contract-requests/{request_row['id']}/create-contract?company_id=request-company",
            json={"template_id": own_template["id"], "contract_number": "CTR-OWN", "title": "قرارداد مجاز"},
        )
        assert created.status_code == 201
        assert created.json()["request"]["contract_id"] == created.json()["contract"]["id"]


def test_contract_request_sqlite_upgrade_adds_contract_link_to_existing_table():
    from app.database import connect, initialize
    from app.contract_requests import initialize_contract_requests

    initialize()
    with connect() as db:
        db.execute("""CREATE TABLE contract_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_number TEXT,
            company_id TEXT NOT NULL,
            department TEXT NOT NULL DEFAULT '',
            requester_name TEXT NOT NULL,
            contract_type TEXT NOT NULL DEFAULT 'other',
            subject TEXT NOT NULL,
            justification TEXT NOT NULL,
            needed_by TEXT,
            priority TEXT NOT NULL DEFAULT 'normal',
            created_by TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'submitted'
        )""")
        db.execute(
            """INSERT INTO contract_requests(
                   request_number,company_id,requester_name,subject,justification,created_by
               ) VALUES(?,?,?,?,?,?)""",
            ("CR-LEGACY-001", "request-company", "درخواست‌کننده", "موضوع", "شرح", "legacy-user"),
        )
    initialize_contract_requests()
    with connect() as db:
        columns = {row["name"] for row in db.execute("PRAGMA table_info(contract_requests)")}
        assert "contract_id" in columns
        old = db.execute(
            "SELECT contract_id FROM contract_requests WHERE request_number=?",
            ("CR-LEGACY-001",),
        ).fetchone()
        assert old["contract_id"] is None


def test_contract_request_start_review_idempotency_replays_and_conflicts_on_other_request():
    with TestClient(app) as client:
        first_request = client.post(
            "/api/contract-requests", json=request_payload(subject="درخواست نخست")
        ).json()
        second_request = client.post(
            "/api/contract-requests", json=request_payload(subject="درخواست دوم")
        ).json()
        key = "contract-request-start-review-idem-2026"
        headers = {"Idempotency-Key": key}
        url = f"/api/contract-requests/{first_request['id']}/start-review?company_id=request-company"
        first = client.post(url, headers=headers)
        assert first.status_code == 200, first.text
        replay = client.post(url, headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()
        other_request_reuse = client.post(
            f"/api/contract-requests/{second_request['id']}/start-review?company_id=request-company",
            headers=headers,
        )
        assert other_request_reuse.status_code == 409, other_request_reuse.text
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE entity_type='contract_request' AND entity_id=? "
                "AND action='contract_request.review_started'",
                (first_request["id"],),
            ).fetchone()["total"]
            idempotency_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.request.start_review'",
                ("request-company",),
            ).fetchone()["total"]
        assert audit_count == 1
        assert idempotency_count == 1


def test_contract_request_decision_idempotency_replays_and_rejects_payload_mismatch():
    with TestClient(app) as client:
        request_row = client.post(
            "/api/contract-requests", json=request_payload()
        ).json()
        request_id = request_row["id"]
        started = client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id=request-company"
        )
        assert started.status_code == 200, started.text
        url = f"/api/contract-requests/{request_id}/decision?company_id=request-company"
        headers = {"Idempotency-Key": "contract-request-decision-idem-2026"}
        payload = {"decision": "approved", "comment": "تأیید برای انعقاد"}
        first = client.post(url, headers=headers, json=payload)
        assert first.status_code == 200, first.text
        replay = client.post(url, headers=headers, json=payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()
        mismatch = client.post(
            url, headers=headers, json={**payload, "comment": "متن متفاوت"}
        )
        assert mismatch.status_code == 409, mismatch.text
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE entity_type='contract_request' AND entity_id=? "
                "AND action='contract_request.approved'",
                (request_id,),
            ).fetchone()["total"]
            idempotency_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.request.decision'",
                ("request-company",),
            ).fetchone()["total"]
        assert audit_count == 1
        assert idempotency_count == 1


def _raise_request_audit_outage(*args, **kwargs):
    raise OSError("simulated request audit store outage")


def test_contract_request_submission_rolls_back_when_audit_fails(monkeypatch):
    company = "request-submit-audit-outage"
    idempotency_key = "request-submit-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr("app.audit.write_audit", _raise_request_audit_outage)
        response = client.post(
            "/api/contract-requests",
            headers={"Idempotency-Key": idempotency_key},
            json=request_payload(company_id=company),
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated request audit store outage" not in response.text
        with connect() as db:
            requests = db.execute(
                "SELECT COUNT(*) AS n FROM contract_requests WHERE company_id=?",
                (company,),
            ).fetchone()["n"]
            audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_request'
                     AND action='contract_request.submitted'""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.request.create'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]
        assert requests == 0
        assert audits == 0
        assert idempotency == 0


def test_request_to_contract_conversion_rolls_back_both_audits_when_second_audit_fails(monkeypatch):
    company = "request-convert-audit-outage"
    idempotency_key = "request-convert-audit-failure-001"
    with TestClient(app, raise_server_exceptions=False) as client:
        template = client.post("/api/templates", json={
            "company_id": company,
            "code": "AUDIT-CONVERT-TEMPLATE",
            "name": "الگوی تبدیل آزمون ممیزی",
            "category": "خدمات",
            "body": "متن الگوی پایه",
            "scope": "company",
        })
        assert template.status_code == 201, template.text
        publish_company_template(client, template.json()["id"], company)
        created = client.post("/api/contract-requests", json=request_payload(company_id=company))
        assert created.status_code == 201, created.text
        request_id = created.json()["id"]
        started = client.post(
            f"/api/contract-requests/{request_id}/start-review?company_id={company}"
        )
        assert started.status_code == 200, started.text
        approved = client.post(
            f"/api/contract-requests/{request_id}/decision?company_id={company}",
            json={"decision": "approved", "comment": "تأیید برای ساخت پیش‌نویس"},
        )
        assert approved.status_code == 200, approved.text

        from app.audit import write_audit as real_write_audit

        def fail_second_audit(db, **kwargs):
            if kwargs.get("action") == "contract_request.converted_to_contract":
                raise OSError("simulated second conversion audit outage")
            return real_write_audit(db, **kwargs)

        monkeypatch.setattr("app.audit.write_audit", fail_second_audit)
        response = client.post(
            f"/api/contract-requests/{request_id}/create-contract?company_id={company}",
            headers={"Idempotency-Key": idempotency_key},
            json={
                "template_id": template.json()["id"],
                "contract_number": "CTR-AUDIT-CONVERT-001",
                "title": "قرارداد تبدیل آزمون ممیزی",
            },
        )
        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated second conversion audit outage" not in response.text

        with connect() as db:
            request_row = db.execute(
                "SELECT contract_id,status FROM contract_requests WHERE id=? AND company_id=?",
                (request_id, company),
            ).fetchone()
            contracts = db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=? AND contract_number=?",
                (company, "CTR-AUDIT-CONVERT-001"),
            ).fetchone()["n"]
            conversion_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND action IN (
                     'contract.created_from_request',
                     'contract_request.converted_to_contract'
                   )""",
                (company,),
            ).fetchone()["n"]
            idempotency = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.request.convert'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]
        assert request_row["contract_id"] is None
        assert request_row["status"] == "approved"
        assert contracts == 0
        assert conversion_audits == 0
        assert idempotency == 0
