import base64
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path

from pydantic import ValidationError

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import DB_PATH, connect
from app.main import app


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def publish_template(client, company_id):
    created = client.post("/api/templates", json={
        "company_id": company_id,
        "code": "AMD-TEMPLATE-01",
        "name": "الگوی الحاقیه",
        "body": "متن الگوی الحاقیه",
        "category": "الحاقیه",
        "scope": "company",
    })
    assert created.status_code == 201, created.text
    template_id = created.json()["id"]
    for action in ("submit", "approve", "publish"):
        result = client.post(f"/api/templates/{template_id}/{action}?company_id={company_id}")
        assert result.status_code == 200, result.text
    return template_id


PARENT_BASE_TEXT = "متن کامل و دقیق نسخه مبنای قرارداد مادر برای آزمون الحاقیه"


def create_approved_parent(client, company_id, number="PARENT-001", body_text=PARENT_BASE_TEXT):
    created = client.post("/api/contracts", json={
        "company_id": company_id,
        "contract_number": number,
        "title": "قرارداد مادر",
        "contract_type": "service",
        "counterparty_name": "طرف قرارداد",
        "amount_minor": 1250000,
        "currency": "IRR",
    })
    assert created.status_code == 201, created.text
    parent = created.json()
    version = client.post(
        f"/api/contracts/{parent['id']}/versions?company_id={company_id}",
        json={
            "title": "نسخه مبنای قرارداد مادر",
            "body": body_text,
            "created_by": "amendment-test",
        },
    )
    assert version.status_code == 201, version.text
    version_number = int(version.json()["version_number"])
    submitted = client.post(
        f"/api/contracts/{parent['id']}/transition?target=review&company_id={company_id}"
    )
    assert submitted.status_code == 200, submitted.text
    for stage in ("legal", "finance", "executive"):
        decision = client.post(
            f"/api/contracts/{parent['id']}/approvals?company_id={company_id}",
            json={
                "stage": stage,
                "approver_id": f"{stage}-amendment-parent-reviewer",
                "decision": "approved",
            },
        )
        assert decision.status_code == 200, decision.text
    current = client.get(f"/api/contracts?company_id={company_id}")
    assert current.status_code == 200, current.text
    parent = next(item for item in current.json() if item["id"] == parent["id"])
    assert parent["status"] == "approved"
    assert parent["current_version"] == version_number
    assert parent["approved_version"] == version_number
    return parent


def test_amendment_creates_new_child_and_keeps_parent_version_immutable(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-test"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company)
        parent_id = int(parent["id"])

        document_key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", document_key)
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "archived-parent-documents"))
        uploaded = client.post(
            f"/api/contracts/{parent_id}/documents?company_id={company}",
            files={"file": ("parent-signed.pdf", b"%PDF-1.7\\nSigned parent contract\\n", "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        evidence = client.post(
            f"/api/contracts/{parent_id}/signatures?company_id={company}",
            json={
                "signer_name": "نماینده قرارداد مادر",
                "signer_capacity": "نماینده مجاز",
                "authority_reference": "مرجع اختیار آزمون",
                "signing_method": "manual",
                "signed_at": "2026-12-08T12:00:00+03:30",
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert evidence.status_code == 201, evidence.text
        reviewer_email = "reviewer-" + __import__("uuid").uuid4().hex[:12] + "@example.com"
        reviewer_password = __import__("uuid").uuid4().hex + "A!"
        create_user_membership(
            reviewer_email, "Amendment Parent Reviewer", reviewer_password, company, "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": reviewer_password
        })
        assert login.status_code == 200, login.text
        reviewed = client.post(
            f"/api/contracts/{parent_id}/signatures/{evidence.json()['id']}/review?company_id={company}",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
            json={"decision": "accepted", "review_note": "مدرک نسخه مبنا بررسی شد"},
        )
        assert reviewed.status_code == 200, reviewed.text
        archived = client.post(
            f"/api/contracts/{parent_id}/transition?target=archived&company_id={company}"
        )
        assert archived.status_code == 200, archived.text
        parent = archived.json()
        assert parent["archive_status"] == "archived"
        assert parent["status"] == "approved"

        with connect() as db:
            before_parent = dict(db.execute(
                "SELECT * FROM contracts WHERE id=?", (parent_id,)
            ).fetchone())
            before_version = dict(db.execute(
                "SELECT * FROM contract_versions WHERE contract_id=? AND version_number=?",
                (parent_id, parent["approved_version"]),
            ).fetchone())

        payload = {
            "template_id": template_id,
            "contract_number": "PARENT-001-AMD-01",
            "title": "الحاقیه اول",
            "amendment_type": "modifying",
            "reason": "تغییر توافق‌شده در دامنه خدمات",
            "change_summary": "اصلاح دامنه و زمان‌بندی",
            "before_text": PARENT_BASE_TEXT,
            "after_text": "ارائه خدمات طبق برنامه پیوست و در همه روزهای تقویمی انجام می‌شود.",
        }
        created = client.post(
            f"/api/contracts/{parent_id}/amendments?company_id={company}",
            json=payload,
        )
        assert created.status_code == 201, created.text
        amendment = created.json()
        child_id = int(amendment["amendment_contract_id"])
        assert amendment["parent_contract_id"] == parent_id
        assert amendment["parent_version_number"] == parent["approved_version"]
        assert amendment["amendment_number"] == 1
        assert amendment["amendment_contract_number"] == payload["contract_number"]
        assert amendment["amendment_type"] == "modifying"
        assert len(amendment["parent_version_sha256"]) == 64
        assert amendment["amendment_status"] == "draft"
        assert amendment["amendment_archive_status"] == "active"

        with connect() as db:
            after_parent = dict(db.execute(
                "SELECT * FROM contracts WHERE id=?", (parent_id,)
            ).fetchone())
            after_version = dict(db.execute(
                "SELECT * FROM contract_versions WHERE contract_id=? AND version_number=?",
                (parent_id, parent["approved_version"]),
            ).fetchone())
            child = dict(db.execute(
                "SELECT * FROM contracts WHERE id=?", (child_id,)
            ).fetchone())
            child_version = dict(db.execute(
                "SELECT * FROM contract_versions WHERE contract_id=? AND version_number=1",
                (child_id,),
            ).fetchone())
            assert after_parent == before_parent
            assert after_version == before_version
            assert child["contract_type"] == "amendment"
            assert child["status"] == "draft"
            assert child["archive_status"] == "active"
            assert child_version["body_snapshot"] == payload["after_text"]
            with pytest.raises(sqlite3.IntegrityError, match="contract amendment lineage is immutable"):
                db.execute(
                    "UPDATE contract_amendments SET reason='tampered' WHERE amendment_contract_id=?",
                    (child_id,),
                )
            with pytest.raises(sqlite3.IntegrityError, match="contract version snapshots are immutable"):
                db.execute(
                    "UPDATE contract_versions SET body_snapshot='tampered' WHERE contract_id=? AND version_number=?",
                    (parent_id, parent["approved_version"]),
                )

        listed = client.get(f"/api/contracts/{parent_id}/amendments?company_id={company}")
        assert listed.status_code == 200, listed.text
        assert [row["amendment_contract_id"] for row in listed.json()] == [child_id]
        lineage = client.get(f"/api/contracts/{child_id}/amendment?company_id={company}")
        assert lineage.status_code == 200, lineage.text
        assert lineage.json()["parent_contract_number"] == parent["contract_number"]

        child_signatures = client.get(f"/api/contracts/{child_id}/signatures?company_id={company}")
        assert child_signatures.status_code == 200, child_signatures.text
        assert child_signatures.json() == []
        blocked_archive = client.post(
            f"/api/contracts/{child_id}/transition?target=archived&company_id={company}"
        )
        assert blocked_archive.status_code == 409


def test_amendment_rejects_unapproved_or_stale_parent_and_cross_company_access(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-gates"
        template_id = publish_template(client, company)
        parent = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "DRAFT-PARENT-001",
            "title": "قرارداد تأییدنشده",
        }).json()
        payload = {
            "template_id": template_id,
            "contract_number": "DRAFT-PARENT-AMD-01",
            "title": "الحاقیه مسدود",
            "amendment_type": "supplemental",
            "reason": "دلیل تغییر",
            "change_summary": "خلاصه تغییر",
            "before_text": PARENT_BASE_TEXT,
            "after_text": "متن پیشنهادی",
        }

        unapproved = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json=payload,
        )
        assert unapproved.status_code == 409

        with connect() as db:
            db.execute(
                "UPDATE contracts SET status='approved',approved_version=1,current_version=2 WHERE id=?",
                (parent["id"],),
            )
        stale = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json={**payload, "contract_number": "DRAFT-PARENT-AMD-02"},
        )
        assert stale.status_code == 409

        hidden = client.get(
            f"/api/contracts/{parent['id']}/amendments?company_id=company-not-the-owner"
        )
        assert hidden.status_code == 404


def test_amendment_numbers_are_sequential_and_duplicate_contract_numbers_conflict(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-numbering"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-NUM-001")
        payload = {
            "template_id": template_id,
            "title": "الحاقیه تکمیلی",
            "amendment_type": "supplemental",
            "reason": "تکمیل مفاد قرارداد",
            "change_summary": "افزودن پیوست",
            "before_text": PARENT_BASE_TEXT,
            "after_text": "پیوست شماره یک",
        }
        first = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json={**payload, "contract_number": "PARENT-NUM-AMD-01"},
        )
        second = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json={**payload, "contract_number": "PARENT-NUM-AMD-02", "title": "الحاقیه دوم"},
        )
        assert first.status_code == 201, first.text
        assert second.status_code == 201, second.text
        assert first.json()["amendment_number"] == 1
        assert second.json()["amendment_number"] == 2

        duplicate = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json={**payload, "contract_number": "PARENT-NUM-AMD-01", "title": "شماره تکراری"},
        )
        assert duplicate.status_code == 409


def test_amendment_rejects_before_text_that_does_not_match_approved_parent_snapshot(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-before-text"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-BEFORE-001")
        payload = {
            "template_id": template_id,
            "contract_number": "PARENT-BEFORE-AMD-01",
            "title": "الحاقیه با متن مبنای نامعتبر",
            "amendment_type": "modifying",
            "reason": "دلیل تغییر",
            "change_summary": "خلاصه تغییر",
            "before_text": "این متن در نسخه تأییدشده قرارداد مادر وجود ندارد",
            "after_text": "متن جدید الحاقیه",
        }
        response = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json=payload,
        )
        assert response.status_code == 409
        assert "Snapshot" in response.text or "نسخه مبنا" in response.text

        with connect() as db:
            count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_amendments WHERE parent_contract_id=?",
                (parent["id"],),
            ).fetchone()["total"]
        assert count == 0


def test_amendment_rejects_effective_date_range_inherited_from_parent(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-date-range"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-DATE-001")
        with connect() as db:
            db.execute(
                "UPDATE contracts SET start_date='2026-03-01',end_date='2026-06-30' WHERE id=?",
                (parent["id"],),
            )

        payload = {
            "template_id": template_id,
            "contract_number": "PARENT-DATE-AMD-01",
            "title": "الحاقیه با بازه نامعتبر",
            "amendment_type": "modifying",
            "reason": "تغییر تاریخ شروع",
            "change_summary": "شروع جدید پس از تاریخ پایان فعلی",
            "before_text": PARENT_BASE_TEXT,
            "after_text": "متن جدید الحاقیه",
            "start_date": "2026-07-01",
        }
        response = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json=payload,
        )
        assert response.status_code == 422
        with connect() as db:
            count = db.execute(
                "SELECT COUNT(*) AS total FROM contract_amendments WHERE parent_contract_id=?",
                (parent["id"],),
            ).fetchone()["total"]
        assert count == 0


def test_template_registry_exposes_published_snapshot_for_amendment_prefill(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-template-prefill"
        template_id = publish_template(client, company)
        rows = client.get(f"/api/templates?company_id={company}")
        assert rows.status_code == 200, rows.text
        selected = next(row for row in rows.json() if int(row["id"]) == int(template_id))
        assert selected["published_version"] == 1
        assert selected["published_body"] == "متن الگوی الحاقیه"


def test_amendment_accepts_snapshots_larger_than_50000_characters(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-large-snapshot"
        template_id = publish_template(client, company)
        base_text = "متن مبنای بلند قرارداد:" + ("ب" * 50001)
        after_text = "متن اصلاح‌شده بلند:" + ("ج" * 50001)
        parent = create_approved_parent(
            client, company, "PARENT-LARGE-001", body_text=base_text
        )
        response = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            json={
                "template_id": template_id,
                "contract_number": "PARENT-LARGE-AMD-01",
                "title": "الحاقیه با متن بلند",
                "amendment_type": "modifying",
                "reason": "آزمون متن قراردادی بلند",
                "change_summary": "اطمینان از حفظ Snapshotهای بزرگ‌تر از پنجاه‌هزار نویسه",
                "before_text": base_text,
                "after_text": after_text,
            },
        )
        assert response.status_code == 201, response.text
        with connect() as db:
            row = db.execute(
                "SELECT before_text,after_text FROM contract_amendments WHERE amendment_contract_id=?",
                (response.json()["amendment_contract_id"],),
            ).fetchone()
        assert row["before_text"] == base_text
        assert row["after_text"] == after_text

        register = client.get(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}"
        )
        assert register.status_code == 200, register.text
        assert len(register.json()) == 1
        register_row = register.json()[0]
        assert "before_text" not in register_row
        assert "after_text" not in register_row
        assert register_row["parent_version_sha256"]

        detail = client.get(
            f"/api/contracts/{response.json()['amendment_contract_id']}/amendment?company_id={company}"
        )
        assert detail.status_code == 200, detail.text
        assert detail.json()["before_text"] == base_text
        assert detail.json()["after_text"] == after_text


def test_amount_minor_preserves_exact_signed_bigint_and_rejects_overflow():
    from app.contract_amendments import ContractAmendmentCreate

    payload = {
        "template_id": 1,
        "contract_number": "AMENDMENT-INT64",
        "title": "آزمون دقت مبلغ",
        "reason": "آزمون مرز عدد صحیح",
        "change_summary": "کنترل دقت مبلغ",
        "before_text": "متن مبنا",
        "after_text": "متن اصلاح‌شده",
    }
    maximum = "9223372036854775807"
    accepted = ContractAmendmentCreate(**payload, amount_minor=maximum)
    assert accepted.amount_minor == 9223372036854775807

    with pytest.raises(ValidationError):
        ContractAmendmentCreate(**payload, amount_minor="9223372036854775808")


def test_amendment_workbench_keeps_long_snapshots_and_exact_amount_strings():
    root = Path(__file__).resolve().parents[1]
    script = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    markup = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
    start = script.index('$("#{0}").addEventListener'.format("contract-amendment-form"))
    end = script.index('$("#{0}").addEventListener'.format("contracts-table"), start)
    handler = script[start:end]

    assert 'amount_minor:normalizedAmount===""?null:normalizedAmount' in handler
    assert "Number(data.amount_minor)" not in handler
    assert 'name="amount_minor" type="text" inputmode="numeric"' in markup
    assert 'name="before_text" rows="5" required' in markup
    assert 'name="after_text" rows="7" required' in markup
    assert 'name="before_text" rows="5" maxlength="50000"' not in markup
    assert 'name="after_text" rows="7" maxlength="50000"' not in markup



def _amendment_idempotency_payload(template_id):
    return {
        "template_id": template_id,
        "contract_number": "PARENT-IDEM-AMD-01",
        "title": "الحاقیه آزمون تکرارناپذیری",
        "amendment_type": "modifying",
        "reason": "اصلاح توافق‌شده دامنه خدمات",
        "change_summary": "ثبت فقط یک الحاقیه در برابر ارسال مجدد",
        "before_text": PARENT_BASE_TEXT,
        "after_text": "متن اصلاح‌شده الحاقیه برای آزمون تکرارناپذیری",
    }


def test_amendment_creation_idempotency_replays_and_rejects_payload_mismatch(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-idempotency"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-IDEM-001")
        url = f"/api/contracts/{parent['id']}/amendments?company_id={company}"
        headers = {"Idempotency-Key": "contract-amendment-idempotency-2026"}
        payload = _amendment_idempotency_payload(template_id)

        first = client.post(url, headers=headers, json=payload)
        assert first.status_code == 201, first.text
        replay = client.post(url, headers=headers, json=payload)
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        # The exact committed response remains replayable even if the parent's
        # lifecycle changes before a delayed client retry arrives.
        with connect() as db:
            db.execute(
                "UPDATE contracts SET status='draft',approved_version=NULL WHERE id=?",
                (parent["id"],),
            )
        replay_after_parent_change = client.post(url, headers=headers, json=payload)
        assert replay_after_parent_change.status_code == 201, replay_after_parent_change.text
        assert replay_after_parent_change.headers.get("idempotency-replayed") == "true"
        assert replay_after_parent_change.json() == first.json()

        mismatch = client.post(
            url,
            headers=headers,
            json={**payload, "after_text": "متن متفاوت برای همان کلید"},
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            amendments = db.execute(
                "SELECT COUNT(*) AS total FROM contract_amendments WHERE parent_contract_id=?",
                (parent["id"],),
            ).fetchone()["total"]
            audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE entity_type='contract_amendment' AND action='contract.amendment_created' "
                "AND company_id=?",
                (company,),
            ).fetchone()["total"]
            idempotency_rows = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.amendment.create'",
                (company,),
            ).fetchone()["total"]
        assert amendments == 1
        assert audits == 1
        assert idempotency_rows == 1


def test_amendment_creation_idempotency_serializes_concurrent_sqlite_requests(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    with TestClient(app) as client:
        company = "company-amendment-idempotency-race"
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-IDEM-RACE-001")
        url = f"/api/contracts/{parent['id']}/amendments?company_id={company}"
        headers = {"Idempotency-Key": "contract-amendment-race-2026"}
        payload = _amendment_idempotency_payload(template_id)
        barrier = Barrier(2)

        def create_amendment():
            barrier.wait(timeout=10)
            return client.post(url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_amendment) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with connect() as db:
            amendments = db.execute(
                "SELECT COUNT(*) AS total FROM contract_amendments WHERE parent_contract_id=?",
                (parent["id"],),
            ).fetchone()["total"]
            audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE entity_type='contract_amendment' AND action='contract.amendment_created' "
                "AND company_id=?",
                (company,),
            ).fetchone()["total"]
        assert amendments == 1
        assert audits == 1


def test_amendment_creation_rolls_back_when_audit_cannot_be_committed(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    company = "company-amendment-audit-outage"
    idempotency_key = "amendment-audit-failure-001"

    with TestClient(app, raise_server_exceptions=False) as client:
        template_id = publish_template(client, company)
        parent = create_approved_parent(client, company, "PARENT-AUDIT-001")
        payload = {
            "template_id": template_id,
            "contract_number": "PARENT-AUDIT-AMD-01",
            "title": "الحاقیه آزمون توقف در اختلال ممیزی",
            "amendment_type": "modifying",
            "reason": "آزمون بازگشت تراکنش در صورت عدم ثبت ممیزی",
            "change_summary": "هیچ الحاقیه ناقصی نباید باقی بماند",
            "before_text": PARENT_BASE_TEXT,
            "after_text": "متن اصلاحی برای آزمون rollback",
        }

        monkeypatch.setattr(
            "app.audit.write_audit",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                OSError("simulated amendment audit store outage")
            ),
        )
        response = client.post(
            f"/api/contracts/{parent['id']}/amendments?company_id={company}",
            headers={"Idempotency-Key": idempotency_key},
            json=payload,
        )

        assert response.status_code == 503, response.text
        assert "ثبت رخداد ممیزی در دسترس نیست" in response.json()["detail"]
        assert "simulated amendment audit store outage" not in response.text

        with connect() as db:
            child_contracts = db.execute(
                "SELECT COUNT(*) AS n FROM contracts WHERE company_id=? AND contract_number=?",
                (company, payload["contract_number"]),
            ).fetchone()["n"]
            amendment_rows = db.execute(
                """SELECT COUNT(*) AS n FROM contract_amendments
                   WHERE company_id=? AND parent_contract_id=?""",
                (company, parent["id"]),
            ).fetchone()["n"]
            amendment_audits = db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id=? AND entity_type='contract_amendment'
                     AND action='contract.amendment_created'""",
                (company,),
            ).fetchone()["n"]
            idempotency_rows = db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id=? AND operation='contracts.amendment.create'
                     AND idempotency_key=?""",
                (company, idempotency_key),
            ).fetchone()["n"]

        assert child_contracts == 0
        assert amendment_rows == 0
        assert amendment_audits == 0
        assert idempotency_rows == 0
