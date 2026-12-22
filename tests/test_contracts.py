import base64
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from datetime import date, timedelta
from threading import Barrier

from app.auth import create_user_membership
import app.contract_obligations as contract_obligations

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH, connect


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_contract_creation_listing_and_company_scope():
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": "company-a", "contract_number": "C-001", "title": "قرارداد نمونه"
        })
        assert created.status_code == 201
        assert created.json()["status"] == "draft"
        assert len(client.get("/api/contracts?company_id=company-a").json()) == 1
        assert client.get("/api/contracts?company_id=company-b").json() == []


def test_contract_catalog_pagination_keeps_filters_and_company_scope_consistent():
    company = "company-contract-catalog"
    with TestClient(app) as client:
        created_ids = []
        for index in range(5):
            created = client.post("/api/contracts", json={
                "company_id": company,
                "contract_number": f"CATALOG-{index:03d}",
                "title": f"قرارداد کاتالوگ {index}",
                "contract_type": "service" if index < 3 else "goods_purchase",
                "counterparty_name": "پیمانکار نمونه" if index % 2 == 0 else "تأمین‌کننده نمونه",
            })
            assert created.status_code == 201, created.text
            created_ids.append(created.json()["id"])

        first = client.get(f"/api/contracts?company_id={company}&limit=2&offset=0")
        assert first.status_code == 200, first.text
        assert first.headers["x-total-count"] == "5"
        assert first.headers["x-page-limit"] == "2"
        assert first.headers["x-page-offset"] == "0"
        assert first.headers["x-has-more"] == "true"
        assert [row["id"] for row in first.json()] == sorted(created_ids, reverse=True)[:2]

        second = client.get(f"/api/contracts?company_id={company}&limit=2&offset=2")
        assert second.status_code == 200, second.text
        assert second.headers["x-total-count"] == "5"
        assert second.headers["x-has-more"] == "true"
        assert [row["id"] for row in second.json()] == sorted(created_ids, reverse=True)[2:4]

        final = client.get(f"/api/contracts?company_id={company}&limit=2&offset=4")
        assert final.status_code == 200, final.text
        assert final.headers["x-has-more"] == "false"
        assert len(final.json()) == 1

        filtered = client.get(
            f"/api/contracts?company_id={company}&contract_type=service&q=CATALOG-00&limit=1"
        )
        assert filtered.status_code == 200, filtered.text
        assert filtered.headers["x-total-count"] == "3"
        assert filtered.headers["x-has-more"] == "true"
        assert all(row["contract_type"] == "service" for row in filtered.json())

        assert client.get(f"/api/contracts?company_id={company}&limit=0").status_code == 422
        assert client.get(f"/api/contracts?company_id={company}&limit=1001").status_code == 422
        assert client.get(f"/api/contracts?company_id={company}&offset=-1").status_code == 422
        assert client.get(f"/api/contracts?company_id={company}&offset=1000001").status_code == 422
        assert client.get("/api/contracts?company_id=another-company&limit=1").json() == []


def test_archive_is_blocked_until_current_version_approved_and_signature_reviewed(monkeypatch, tmp_path):
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "company-a", "contract_number": "C-002", "title": "قرارداد دوم"
        }).json()
        blocked = client.post(f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a")
        assert blocked.status_code == 409
        assert client.post(f"/api/contracts/{item['id']}/transition?target=review&company_id=company-a").status_code == 200
        # Approval cannot be bypassed through the generic transition endpoint.
        approved = client.post(f"/api/contracts/{item['id']}/transition?target=approved&company_id=company-a")
        assert approved.status_code == 409
        # All configured approval stages must approve the current version first.
        for stage in ("legal", "finance", "executive"):
            decision = client.post(f"/api/contracts/{item['id']}/approvals?company_id=company-a", json={
                "stage": stage, "approver_id": f"{stage}-tester", "decision": "approved"
            })
            assert decision.status_code == 200
        # Store a signed-copy artifact, bind it to the approved version, and require a second user to review it.
        document_key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_KEY", document_key)
        monkeypatch.setenv("HOLDING_SMART_DOCUMENT_ROOT", str(tmp_path / "contract-documents"))
        uploaded = client.post(
            f"/api/contracts/{item['id']}/documents?company_id=company-a",
            files={"file": ("signed-copy.pdf", b"%PDF-1.7\\nSigned contract copy\\n", "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        signature = client.post(
            f"/api/contracts/{item['id']}/signatures?company_id=company-a",
            json={
                "signer_name": "نماینده امضاکننده",
                "signer_capacity": "مدیرعامل",
                "authority_reference": "مصوبه اختیار امضا ۰۰۱",
                "signing_method": "manual",
                "signed_at": "2026-12-08T12:00:00+03:30",
                "evidence_document_id": uploaded.json()["id"],
            },
        )
        assert signature.status_code == 201, signature.text
        blocked_without_review = client.post(
            f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a"
        )
        assert blocked_without_review.status_code == 409

        reviewer_email = "contract-reviewer@example.com"
        create_user_membership(
            reviewer_email, "Contract Reviewer", "Contract-Reviewer-Password-2026",
            "company-a", "manager"
        )
        login = client.post("/api/auth/login", json={
            "email": reviewer_email, "password": "Contract-Reviewer-Password-2026"
        })
        assert login.status_code == 200, login.text
        reviewer_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        reviewed = client.post(
            f"/api/contracts/{item['id']}/signatures/{signature.json()['id']}/review?company_id=company-a",
            headers=reviewer_headers,
            json={"decision": "accepted", "review_note": "نسخه امضاشده با نسخه تأییدشده تطبیق داده شد"},
        )
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()["review_status"] == "accepted"

        # A direct database caller must not archive a contract after its lifecycle
        # status has been moved away from approved, even when signature reviews exist.
        with pytest.raises(sqlite3.IntegrityError, match="currently approved"):
            with connect() as db:
                db.execute("UPDATE contracts SET status='draft' WHERE id=?", (item["id"],))
                db.execute(
                    "UPDATE contracts SET archive_status='archived' WHERE id=?",
                    (item["id"],),
                )
        with connect() as db:
            unchanged = db.execute(
                "SELECT status,approved_version,current_version,archive_status FROM contracts WHERE id=?",
                (item["id"],),
            ).fetchone()
        assert unchanged["status"] == "approved"
        assert unchanged["approved_version"] == unchanged["current_version"]
        assert unchanged["archive_status"] == "active"

        archive_key = "contract-archive-version-precondition-0001"
        archive_url = (
            f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a"
        )
        missing_version = client.post(
            archive_url,
            headers={"Idempotency-Key": archive_key},
        )
        assert missing_version.status_code == 422, missing_version.text
        with connect() as db:
            assert db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id='company-a' AND actor_id=0
                     AND operation='contracts.archive' AND idempotency_key=?""",
                (archive_key,),
            ).fetchone()["n"] == 0

        stale_readiness = client.post(
            archive_url + "&expected_current_version=2",
            headers={"Idempotency-Key": archive_key},
        )
        assert stale_readiness.status_code == 409
        with connect() as db:
            assert db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id='company-a' AND actor_id=0
                     AND operation='contracts.archive' AND idempotency_key=?""",
                (archive_key,),
            ).fetchone()["n"] == 0

        expected_version = item["current_version"]
        archived_url = archive_url + f"&expected_current_version={expected_version}"
        archived = client.post(
            archived_url,
            headers={"Idempotency-Key": archive_key},
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["status"] == "approved"
        assert archived.json()["archive_status"] == "archived"
        assert archived.json()["archived_at"]
        assert archived.json()["archived_by"] == "development-archive"

        # A retry after the committed archive returns the original body.
        replayed_archive = client.post(
            archived_url,
            headers={"Idempotency-Key": archive_key},
        )
        assert replayed_archive.status_code == 200, replayed_archive.text
        assert replayed_archive.headers.get("idempotency-replayed") == "true"
        assert replayed_archive.json() == archived.json()

        with connect() as db:
            assert db.execute(
                """SELECT COUNT(*) AS n FROM api_idempotency_records
                   WHERE company_id='company-a' AND actor_id=0
                     AND operation='contracts.archive' AND idempotency_key=?""",
                (archive_key,),
            ).fetchone()["n"] == 1
            assert db.execute(
                """SELECT COUNT(*) AS n FROM audit_events
                   WHERE company_id='company-a' AND entity_type='contract'
                     AND entity_id=? AND action='contract.archived'""",
                (str(item["id"]),),
            ).fetchone()["n"] == 1

        assert client.get("/api/contracts?company_id=company-a&status=archived").json()[0]["id"] == item["id"]
        assert client.get("/api/contracts?company_id=company-a&archive_status=archived").json()[0]["id"] == item["id"]
        assert client.get("/api/contracts?company_id=company-a&archive_status=active").json() == []
        duplicate_archive = client.post(archive_url)
        assert duplicate_archive.status_code == 409
        post_archive_transition = client.post(f"/api/contracts/{item['id']}/transition?target=review&company_id=company-a")
        assert post_archive_transition.status_code == 409


def test_archive_readiness_ui_sends_the_version_precondition_and_fails_closed():
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    render_start = source.index("function renderContractArchiveReadiness(readiness){")
    render_end = source.index("let contractArchiveReadinessRequestVersion=0;", render_start)
    readiness_renderer = source[render_start:render_end]
    assert 'archiveButton.classList.toggle("hidden",!readiness.ready)' in readiness_renderer
    assert 'archiveButton.disabled=!readiness.ready' in readiness_renderer

    start = source.index('$("#archive-contract-from-readiness").addEventListener("click",async e=>{')
    end = source.index('$("#contract-signatures-table").addEventListener("click",e=>{', start)
    handler = source[start:end]
    assert 'expected_current_version="+encodeURIComponent(String(readiness.current_version))' in handler
    assert 'current_version:Number(readiness.current_version)' in handler
    assert 'headers:{"Idempotency-Key":archiveKey}' in handler


def test_duplicate_contract_number_within_company_is_rejected():
    with TestClient(app) as client:
        payload = {"company_id": "company-a", "contract_number": "C-003", "title": "اول"}
        assert client.post("/api/contracts", json=payload).status_code == 201
        assert client.post("/api/contracts", json={**payload, "title": "دوم"}).status_code == 409



def test_contract_obligation_register_tracks_overdue_due_today_and_resolution():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "company-obligations",
            "contract_number": "OBL-LOCAL-001",
            "title": "قرارداد خدمات دوره‌ای",
        })
        assert contract.status_code == 201
        contract_id = contract.json()["id"]

        overdue_due = date.today() - timedelta(days=2)
        overdue_reminder = date.today() - timedelta(days=5)
        overdue = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "پرداخت مرحله اول",
                "obligation_type": "payment",
                "responsible_person": "واحد مالی",
                "due_date": overdue_due.isoformat(),
                "reminder_date": overdue_reminder.isoformat(),
            },
        )
        assert overdue.status_code == 201
        assert overdue.json()["due_state"] == "overdue"
        assert overdue.json()["days_to_due"] == -2

        due_today = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "ارسال صورت‌جلسه",
                "obligation_type": "report",
                "due_date": date.today().isoformat(),
                "reminder_date": (date.today() - timedelta(days=1)).isoformat(),
            },
        )
        assert due_today.status_code == 201
        assert due_today.json()["due_state"] == "due_today"

        invalid_reminder = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligations",
            json={
                "title": "یادآوری نامعتبر",
                "due_date": date.today().isoformat(),
                "reminder_date": (date.today() + timedelta(days=1)).isoformat(),
            },
        )
        assert invalid_reminder.status_code == 422

        register = client.get(
            "/api/contract-obligations?company_id=company-obligations&overdue_only=true"
        )
        assert register.status_code == 200
        assert [row["id"] for row in register.json()] == [overdue.json()["id"]]

        company_other = client.get("/api/contract-obligations?company_id=another-company")
        assert company_other.status_code == 200
        assert company_other.json() == []
        wrong_scope = client.get(
            f"/api/contracts/{contract_id}/obligations?company_id=another-company"
        )
        assert wrong_scope.status_code == 404

        started = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=in_progress",
            json={},
        )
        assert started.status_code == 200
        assert started.json()["status"] == "in_progress"

        no_note = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=completed",
            json={},
        )
        assert no_note.status_code == 422

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=completed",
            json={"resolution_note": "تعهد انجام و مستند دریافت شد"},
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["due_state"] == "resolved"
        assert completed.json()["resolution_note"] == "تعهد انجام و مستند دریافت شد"

        terminal = client.post(
            f"/api/contracts/{contract_id}/obligations/{overdue.json()['id']}/transition"
            "?company_id=company-obligations&target=in_progress",
            json={},
        )
        assert terminal.status_code == 409

        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "DELETE FROM contract_obligations WHERE id=?",
                    (overdue.json()["id"],),
                )



def test_contract_obligation_partial_update_validates_scope_dates_and_terminal_state():
    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": "company-obligation-edit",
            "contract_number": "OBL-EDIT-001",
            "title": "قرارداد ویرایش تعهد",
        }).json()
        contract_id = contract["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id=company-obligation-edit",
            json={
                "title": "عنوان اولیه", "obligation_type": "report",
                "description": "شرح اولیه", "responsible_person": "مسئول اولیه",
                "due_date": (date.today() + timedelta(days=20)).isoformat(),
                "reminder_date": (date.today() + timedelta(days=10)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]

        new_due_date = (date.today() + timedelta(days=25)).isoformat()
        edited = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=company-obligation-edit",
            json={
                "title": "عنوان اصلاح‌شده",
                "responsible_person": "مسئول جدید",
                "due_date": new_due_date,
                "reminder_date": None,
            },
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["title"] == "عنوان اصلاح‌شده"
        assert edited.json()["responsible_person"] == "مسئول جدید"
        assert edited.json()["description"] == "شرح اولیه"
        assert edited.json()["due_date"] == new_due_date
        assert edited.json()["reminder_date"] is None

        no_op = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=company-obligation-edit",
            json={"title": "عنوان اصلاح‌شده"},
        )
        assert no_op.status_code == 200
        with connect() as db:
            audit = db.execute(
                """SELECT action,details_json FROM audit_events
                   WHERE company_id=? AND entity_type='contract_obligation' AND entity_id=?
                   ORDER BY id""",
                ("company-obligation-edit", str(obligation_id)),
            ).fetchall()
        assert [row["action"] for row in audit] == [
            "contract_obligation.created", "contract_obligation.updated"
        ]
        assert "عنوان اصلاح‌شده" not in audit[-1]["details_json"]
        assert "responsible_person" in audit[-1]["details_json"]
        audit_details = json.loads(audit[-1]["details_json"])
        assert audit_details["date_changes"] == {
            "due_date": {
                "before": created.json()["due_date"],
                "after": new_due_date,
            },
            "reminder_date": {
                "before": created.json()["reminder_date"],
                "after": None,
            },
        }

        invalid_reminder = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=company-obligation-edit",
            json={"reminder_date": (date.today() + timedelta(days=30)).isoformat()},
        )
        assert invalid_reminder.status_code == 422
        empty = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=company-obligation-edit",
            json={},
        )
        assert empty.status_code == 422
        wrong_company = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=other-company",
            json={"title": "نباید تغییر کند"},
        )
        assert wrong_company.status_code == 404

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            "?company_id=company-obligation-edit&target=completed",
            json={"resolution_note": "تعهد انجام شد"},
        )
        assert completed.status_code == 200
        terminal_edit = client.patch(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id=company-obligation-edit",
            json={"title": "ویرایش پس از اختتام"},
        )
        assert terminal_edit.status_code == 409


def test_contract_obligation_database_prevents_cross_contract_reassignment():
    with TestClient(app) as client:
        first = client.post("/api/contracts", json={
            "company_id": "company-obligation-guards",
            "contract_number": "OBL-GUARD-1", "title": "قرارداد اول",
        }).json()
        second = client.post("/api/contracts", json={
            "company_id": "company-obligation-guards",
            "contract_number": "OBL-GUARD-2", "title": "قرارداد دوم",
        }).json()
        created = client.post(
            f"/api/contracts/{first['id']}/obligations?company_id=company-obligation-guards",
            json={"title": "تعهد ثابت", "due_date": (date.today() + timedelta(days=12)).isoformat()},
        )
        assert created.status_code == 201
        with connect() as db:
            with pytest.raises(Exception):
                db.execute(
                    "UPDATE contract_obligations SET contract_id=? WHERE id=?",
                    (second["id"], created.json()["id"]),
                )


def _approve_contract_for_expiry_test(client, company_id, contract_id):
    assert client.post(
        f"/api/contracts/{contract_id}/submit?company_id={company_id}"
    ).status_code == 200
    for stage in ("legal", "finance", "executive"):
        response = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company_id}",
            json={"stage": stage, "approver_id": stage + "-expiry-test", "decision": "approved"},
        )
        assert response.status_code == 200


def test_contract_expiry_watch_shows_active_end_dates_and_renewal_follow_up():
    with TestClient(app) as client:
        company_id = "company-expiry-watch"
        past_end = date.today() - timedelta(days=5)
        future_end = date.today() + timedelta(days=20)

        expired = client.post("/api/contracts", json={
            "company_id": company_id, "contract_number": "EXP-001",
            "title": "قرارداد منقضی‌شده", "end_date": past_end.isoformat(),
        })
        assert expired.status_code == 201
        _approve_contract_for_expiry_test(client, company_id, expired.json()["id"])

        ending = client.post("/api/contracts", json={
            "company_id": company_id, "contract_number": "EXP-002",
            "title": "قرارداد نزدیک به پایان", "end_date": future_end.isoformat(),
        })
        assert ending.status_code == 201
        _approve_contract_for_expiry_test(client, company_id, ending.json()["id"])

        draft = client.post("/api/contracts", json={
            "company_id": company_id, "contract_number": "EXP-DRAFT",
            "title": "پیش‌نویس خارج از پایش", "end_date": (date.today() + timedelta(days=8)).isoformat(),
        })
        assert draft.status_code == 201

        renewal = client.post(
            f"/api/contracts/{ending.json()['id']}/obligations?company_id={company_id}",
            json={"title": "بررسی و مذاکره تمدید", "obligation_type": "renewal", "due_date": future_end.isoformat()},
        )
        assert renewal.status_code == 201

        response = client.get(
            f"/api/contracts/expiry-watch?company_id={company_id}&expired_days=30&days_ahead=60"
        )
        assert response.status_code == 200
        rows = response.json()
        assert {row["contract_number"] for row in rows} == {"EXP-001", "EXP-002"}
        by_number = {row["contract_number"]: row for row in rows}
        assert by_number["EXP-001"]["expiry_state"] == "expired"
        assert by_number["EXP-001"]["renewal_action_required"] is True
        assert by_number["EXP-002"]["expiry_state"] == "ending_soon"
        assert by_number["EXP-002"]["has_open_renewal_obligation"] is True
        assert by_number["EXP-002"]["open_renewal_obligation_count"] == 1
        assert by_number["EXP-002"]["renewal_action_required"] is False

        too_small = client.get(
            f"/api/contracts/expiry-watch?company_id={company_id}&expired_days=0&days_ahead=10"
        )
        assert too_small.status_code == 200
        assert [row["contract_number"] for row in too_small.json()] == []

        other_company = client.get("/api/contracts/expiry-watch?company_id=another-expiry-company")
        assert other_company.status_code == 200
        assert other_company.json() == []


def test_contract_expiry_watch_uses_iso_date_parameters_for_sqlite(monkeypatch):
    """SQLite receives ISO strings rather than deprecated sqlite3 date adapters."""
    class EmptyCursor:
        def fetchall(self):
            return []

    class CaptureDatabase:
        def __init__(self):
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def execute(self, statement, parameters):
            self.calls.append((statement, tuple(parameters)))
            return EmptyCursor()

    db = CaptureDatabase()
    monkeypatch.setattr(contract_obligations, "connect", lambda: db)
    monkeypatch.setattr(contract_obligations, "is_postgres", lambda: False)
    result = contract_obligations.list_contract_expiry_watch(
        company_id="company-date-adapter",
        days_ahead=90,
        expired_days=30,
        limit=200,
        actor=None,
    )
    assert result == []
    assert len(db.calls) == 1
    parameters = db.calls[0][1]
    assert parameters[0] == "company-date-adapter"
    assert isinstance(parameters[1], str)
    assert isinstance(parameters[2], str)
    from datetime import date
    assert (date.fromisoformat(parameters[2]) - date.fromisoformat(parameters[1])).days == 120
    assert parameters[3] == 200


def test_contract_expiry_watch_rejects_invalid_windows():
    with TestClient(app) as client:
        response = client.get(
            "/api/contracts/expiry-watch?company_id=company-expiry-invalid&days_ahead=731"
        )
        assert response.status_code == 422



def test_contract_obligation_register_filters_due_reminders_only_for_open_items():
    with TestClient(app) as client:
        company = "company-reminder-filter"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "REM-001",
            "title": "قرارداد آزمون یادآوری",
        }).json()
        contract_id = contract["id"]
        due = date.today() + timedelta(days=5)

        due_reminder = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "یادآوری موعدشده",
                "due_date": due.isoformat(),
                "reminder_date": (date.today() - timedelta(days=1)).isoformat(),
            },
        )
        assert due_reminder.status_code == 201

        future_reminder = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "یادآوری آینده",
                "due_date": due.isoformat(),
                "reminder_date": (date.today() + timedelta(days=1)).isoformat(),
            },
        )
        assert future_reminder.status_code == 201

        without_reminder = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={"title": "بدون یادآوری", "due_date": due.isoformat()},
        )
        assert without_reminder.status_code == 201

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "یادآوری مختومه",
                "due_date": due.isoformat(),
                "reminder_date": (date.today() - timedelta(days=1)).isoformat(),
            },
        )
        assert completed.status_code == 201
        closed = client.post(
            f"/api/contracts/{contract_id}/obligations/{completed.json()['id']}/transition"
            f"?company_id={company}&target=completed",
            json={"resolution_note": "انجام شد"},
        )
        assert closed.status_code == 200

        filtered = client.get(
            f"/api/contract-obligations?company_id={company}&reminder_due_only=true"
        )
        assert filtered.status_code == 200
        assert [row["id"] for row in filtered.json()] == [due_reminder.json()["id"]]
        assert filtered.json()[0]["due_state"] == "reminder_due"

        unfiltered = client.get(f"/api/contract-obligations?company_id={company}")
        assert unfiltered.status_code == 200
        assert len(unfiltered.json()) == 4

        other_company = client.get(
            "/api/contract-obligations?company_id=other-company&reminder_due_only=true"
        )
        assert other_company.status_code == 200
        assert other_company.json() == []
def test_contract_obligation_register_pagination_and_filter_metadata():
    company = "company-obligation-page"
    today = date.today()
    offsets = [2, -2, 0, 1, -1, 4, 0]

    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-PAGE-001",
            "title": "قرارداد آزمون صفحه‌بندی تعهدات",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = []
        for index, day_offset in enumerate(offsets):
            due = today + timedelta(days=day_offset)
            item = client.post(
                f"/api/contracts/{contract_id}/obligations?company_id={company}",
                json={
                    "title": f"OBL-PAGE-{index:02d}",
                    "obligation_type": "report",
                    "due_date": due.isoformat(),
                    "reminder_date": (due - timedelta(days=1)).isoformat(),
                },
            )
            assert item.status_code == 201, item.text
            created.append(item.json())

        expected_ids = [row["id"] for row in sorted(
            created, key=lambda row: (row["due_date"], row["id"])
        )]
        collected = []
        for offset in (0, 3, 6):
            page = client.get(
                f"/api/contract-obligations?company_id={company}&limit=3&offset={offset}"
            )
            assert page.status_code == 200, page.text
            assert page.headers["x-total-count"] == "7"
            assert page.headers["x-page-limit"] == "3"
            assert page.headers["x-page-offset"] == str(offset)
            assert page.headers["x-has-more"] == ("true" if offset < 6 else "false")
            collected.extend(row["id"] for row in page.json())
        assert collected == expected_ids

        empty_page = client.get(
            f"/api/contract-obligations?company_id={company}&limit=3&offset=99"
        )
        assert empty_page.status_code == 200
        assert empty_page.json() == []
        assert empty_page.headers["x-total-count"] == "7"
        assert empty_page.headers["x-has-more"] == "false"

        due_today_or_tomorrow = client.get(
            f"/api/contract-obligations?company_id={company}"
            f"&due_from={today.isoformat()}&due_to={(today + timedelta(days=1)).isoformat()}"
        )
        assert due_today_or_tomorrow.status_code == 200
        assert len(due_today_or_tomorrow.json()) == 3

        overdue = client.get(
            f"/api/contract-obligations?company_id={company}&overdue_only=true"
        )
        assert overdue.status_code == 200
        assert len(overdue.json()) == 2
        closed_id = overdue.json()[0]["id"]
        closed = client.post(
            f"/api/contracts/{contract_id}/obligations/{closed_id}/transition"
            f"?company_id={company}&target=completed",
            json={"resolution_note": "انجام شد"},
        )
        assert closed.status_code == 200, closed.text
        overdue_after_close = client.get(
            f"/api/contract-obligations?company_id={company}&overdue_only=true"
        )
        assert overdue_after_close.status_code == 200
        assert len(overdue_after_close.json()) == 1

        assert client.get(
            f"/api/contract-obligations?company_id={company}&limit=0"
        ).status_code == 422
        assert client.get(
            f"/api/contract-obligations?company_id={company}&offset=-1"
        ).status_code == 422
        assert client.get("/api/contract-obligations?company_id=other-obligation-company").json() == []


def test_contract_allows_only_one_active_renewal_follow_up_and_reopens_after_resolution():
    company = "company-single-renewal"
    due_date = (date.today() + timedelta(days=30)).isoformat()

    with TestClient(app) as client:
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "RENEWAL-UNIQUE-001",
            "title": "قرارداد دارای یک پیگیری تمدید فعال",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations?company_id={company}"

        first = client.post(url, json={
            "title": "پیگیری تمدید اول",
            "obligation_type": "renewal",
            "due_date": due_date,
        })
        assert first.status_code == 201, first.text

        duplicate = client.post(url, json={
            "title": "پیگیری تمدید تکراری",
            "obligation_type": "renewal",
            "due_date": due_date,
        })
        assert duplicate.status_code == 409
        assert "پیگیری تمدید فعال" in duplicate.json()["detail"]

        # Other obligation types remain independent of the renewal singleton.
        payment = client.post(url, json={
            "title": "پرداخت مرحله‌ای",
            "obligation_type": "payment",
            "due_date": due_date,
        })
        assert payment.status_code == 201, payment.text
        convertible = client.post(url, json={
            "title": "گزارش قابل تبدیل به پیگیری تمدید",
            "obligation_type": "report",
            "due_date": due_date,
        })
        assert convertible.status_code == 201, convertible.text

        blocked_conversion = client.patch(
            f"/api/contracts/{contract_id}/obligations/{convertible.json()['id']}?company_id={company}",
            json={"obligation_type": "renewal"},
        )
        assert blocked_conversion.status_code == 409

        resolved = client.post(
            f"/api/contracts/{contract_id}/obligations/{first.json()['id']}/transition"
            f"?company_id={company}&target=completed",
            json={"resolution_note": "مذاکره تمدید انجام و نتیجه ثبت شد"},
        )
        assert resolved.status_code == 200, resolved.text

        converted = client.patch(
            f"/api/contracts/{contract_id}/obligations/{convertible.json()['id']}?company_id={company}",
            json={"obligation_type": "renewal"},
        )
        assert converted.status_code == 200, converted.text
        assert converted.json()["obligation_type"] == "renewal"

        active_renewals = client.get(
            f"/api/contracts/{contract_id}/obligations?company_id={company}&status=open"
        )
        assert active_renewals.status_code == 200
        assert sum(row["obligation_type"] == "renewal" for row in active_renewals.json()) == 1

        with connect() as db:
            total_created = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events "
                "WHERE company_id=? AND action='contract_obligation.created'",
                (company,),
            ).fetchone()["total"]
        # One renewal, one payment and one report; the rejected duplicate
        # creation/conversion create no extra row or audit event.
        assert total_created == 3



def test_contract_obligation_creation_idempotency_replays_and_conflicts(monkeypatch):
    with TestClient(app) as client:
        company = "company-obligation-create-idempotency"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-IDEM-001",
            "title": "قرارداد آزمون ثبت تعهد تکرارناپذیر",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations?company_id={company}"
        payload = {
            "title": "تحویل مستندات مرحله اول",
            "obligation_type": "delivery",
            "responsible_person": "واحد اجرا",
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
            "reminder_date": (date.today() + timedelta(days=7)).isoformat(),
        }
        headers = {"Idempotency-Key": "contract-obligation-create-2026"}

        first = client.post(url, headers=headers, json=payload)
        assert first.status_code == 201, first.text
        replay = client.post(url, headers=headers, json=payload)
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.post(
            url, headers=headers, json={**payload, "title": "عنوان متفاوت"}
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            total = db.execute(
                "SELECT COUNT(*) AS total FROM contract_obligations WHERE company_id=? AND contract_id=?",
                (company, contract_id),
            ).fetchone()["total"]
            audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND action='contract_obligation.created'",
                (company,),
            ).fetchone()["total"]
            idem = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.obligation.create'",
                (company,),
            ).fetchone()["total"]
        assert total == 1
        assert audits == 1
        assert idem == 1


def test_contract_obligation_creation_idempotency_serializes_concurrent_sqlite_requests():
    with TestClient(app) as client:
        company = "company-obligation-create-race"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-RACE-001",
            "title": "قرارداد آزمون هم‌زمانی ثبت تعهد",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations?company_id={company}"
        headers = {"Idempotency-Key": "contract-obligation-race-2026"}
        payload = {
            "title": "پرداخت مرحله دوم",
            "obligation_type": "payment",
            "due_date": (date.today() + timedelta(days=21)).isoformat(),
        }
        barrier = Barrier(2)

        def create_same_obligation():
            barrier.wait(timeout=10)
            return client.post(url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(create_same_obligation),
                executor.submit(create_same_obligation),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with connect() as db:
            total = db.execute(
                "SELECT COUNT(*) AS total FROM contract_obligations WHERE company_id=? AND contract_id=?",
                (company, contract_id),
            ).fetchone()["total"]
        assert total == 1


def test_contract_obligation_transition_idempotency_replays_after_lifecycle_changes():
    with TestClient(app) as client:
        company = "company-obligation-transition-idempotency"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-TRANS-IDEM-001",
            "title": "قرارداد آزمون تغییر وضعیت تعهد",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "ارسال گزارش ماهانه",
                "obligation_type": "report",
                "due_date": (date.today() + timedelta(days=10)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]
        url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=in_progress"
        )
        key_headers = {"Idempotency-Key": "contract-obligation-transition-2026"}
        first = client.post(url, headers=key_headers, json={})
        assert first.status_code == 200, first.text
        assert first.json()["status"] == "in_progress"

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=completed",
            json={"resolution_note": "گزارش دریافت و بررسی شد"},
        )
        assert completed.status_code == 200, completed.text
        assert completed.json()["status"] == "completed"

        replay = client.post(url, headers=key_headers, json={})
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.post(
            url, headers=key_headers, json={"resolution_note": "داده متفاوت"}
        )
        assert mismatch.status_code == 409, mismatch.text

        with connect() as db:
            audits = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND action='contract_obligation.status_changed' "
                "AND entity_id=?",
                (company, str(obligation_id)),
            ).fetchone()["total"]
        assert audits == 2



def test_contract_obligation_transition_idempotency_serializes_concurrent_sqlite_requests():
    with TestClient(app) as client:
        company = "company-obligation-transition-race"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-TRANS-RACE-001",
            "title": "قرارداد آزمون رقابت تغییر وضعیت",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "بازبینی صورت‌وضعیت",
                "obligation_type": "report",
                "due_date": (date.today() + timedelta(days=9)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]
        url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=in_progress"
        )
        headers = {"Idempotency-Key": "contract-obligation-transition-race-2026"}
        barrier = Barrier(2)

        def start_same_obligation():
            barrier.wait(timeout=10)
            return client.post(url, headers=headers, json={})

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(start_same_obligation),
                executor.submit(start_same_obligation),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert responses[0].json()["status"] == "in_progress"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND entity_id=? "
                "AND action='contract_obligation.status_changed'",
                (company, str(obligation_id)),
            ).fetchone()["total"]
        assert audit_count == 1


def test_contract_obligation_update_idempotency_replays_after_close_and_persists_noop():
    with TestClient(app) as client:
        company = "company-obligation-update-idempotency"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-UPDATE-IDEM-001",
            "title": "قرارداد آزمون ویرایش تعهد",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "تحویل گزارش نهایی",
                "obligation_type": "report",
                "due_date": (date.today() + timedelta(days=14)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}"
        payload = {"responsible_person": "واحد حقوقی"}
        headers = {"Idempotency-Key": "contract-obligation-update-2026"}

        first = client.patch(url, headers=headers, json=payload)
        assert first.status_code == 200, first.text
        assert first.json()["responsible_person"] == "واحد حقوقی"
        replay = client.patch(url, headers=headers, json=payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        mismatch = client.patch(
            url, headers=headers, json={"responsible_person": "واحد مالی"}
        )
        assert mismatch.status_code == 409, mismatch.text

        # A no-op PATCH must still save a final response for a safe retry,
        # without producing a second audit entry.
        noop_headers = {"Idempotency-Key": "contract-obligation-noop-2026"}
        noop = client.patch(url, headers=noop_headers, json=payload)
        assert noop.status_code == 200, noop.text
        noop_replay = client.patch(url, headers=noop_headers, json=payload)
        assert noop_replay.status_code == 200, noop_replay.text
        assert noop_replay.headers.get("idempotency-replayed") == "true"
        assert noop_replay.json() == noop.json()

        completed = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=completed",
            json={"resolution_note": "گزارش دریافت و تأیید شد"},
        )
        assert completed.status_code == 200, completed.text
        assert completed.json()["status"] == "completed"

        # A late retry is answered from the stored PATCH response, even though
        # the obligation is now closed and no longer editable.
        after_close = client.patch(url, headers=headers, json=payload)
        assert after_close.status_code == 200, after_close.text
        assert after_close.headers.get("idempotency-replayed") == "true"
        assert after_close.json() == first.json()
        assert after_close.json()["status"] == "open"

        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND entity_id=? "
                "AND action='contract_obligation.updated'",
                (company, str(obligation_id)),
            ).fetchone()["total"]
            idem_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.obligation.update'",
                (company,),
            ).fetchone()["total"]
            current_status = db.execute(
                "SELECT status FROM contract_obligations WHERE id=? AND company_id=?",
                (obligation_id, company),
            ).fetchone()["status"]
        assert audit_count == 1
        assert idem_count == 2
        assert current_status == "completed"


def test_contract_obligation_update_idempotency_serializes_concurrent_sqlite_requests():
    with TestClient(app) as client:
        company = "company-obligation-update-race"
        contract = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "OBL-UPDATE-RACE-001",
            "title": "قرارداد آزمون هم‌زمانی ویرایش تعهد",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            json={
                "title": "بررسی صورت‌وضعیت",
                "obligation_type": "report",
                "due_date": (date.today() + timedelta(days=11)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]
        url = f"/api/contracts/{contract_id}/obligations/{obligation_id}?company_id={company}"
        headers = {"Idempotency-Key": "contract-obligation-update-race-2026"}
        payload = {"description": "شرح بازبینی‌شده توسط واحد قراردادها"}
        barrier = Barrier(2)

        def update_same_obligation():
            barrier.wait(timeout=10)
            return client.patch(url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(update_same_obligation),
                executor.submit(update_same_obligation),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        with connect() as db:
            audit_count = db.execute(
                "SELECT COUNT(*) AS total FROM audit_events WHERE company_id=? "
                "AND entity_type='contract_obligation' AND entity_id=? "
                "AND action='contract_obligation.updated'",
                (company, str(obligation_id)),
            ).fetchone()["total"]
            idem_count = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.obligation.update'",
                (company,),
            ).fetchone()["total"]
        assert audit_count == 1
        assert idem_count == 1

def test_contract_metadata_update_creates_immutable_new_draft_version_and_replays():
    company = "company-metadata-version"
    with TestClient(app) as client:
        created = client.post("/api/contracts", json={
            "company_id": company,
            "contract_number": "META-001",
            "title": "عنوان اولیه",
            "contract_type": "service",
            "counterparty_name": "طرف اولیه",
            "amount_minor": 1000,
            "currency": "IRR",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        second_version = client.post(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            json={
                "title": "عنوان نسخه دوم",
                "body": "متن کامل نسخه دوم که باید حفظ شود",
                "created_by": "dashboard",
            },
        )
        assert second_version.status_code == 201, second_version.text
        assert second_version.json()["version_number"] == 2

        payload = {
            "company_id": company,
            "expected_current_version": 2,
            "contract_number": "META-001-REV",
            "title": "عنوان اصلاح‌شده",
            "contract_type": "goods_purchase",
            "counterparty_name": "طرف اصلاح‌شده",
            "counterparty_registration_no": "REG-2026-77",
            "responsible_person": "واحد بازرگانی",
            "amount_minor": 250000,
            "currency": "IRR",
            "start_date": "2026-12-22",
            "end_date": "2027-12-22",
            "notes": "فراداده اصلاح‌شده در وضعیت پیش‌نویس",
        }
        headers = {"Idempotency-Key": "contract-metadata-test-0001"}
        url = f"/api/contracts/{contract_id}/metadata"

        updated = client.patch(url, headers=headers, json=payload)
        assert updated.status_code == 200, updated.text
        assert updated.json()["contract_number"] == "META-001-REV"
        assert updated.json()["title"] == "عنوان اصلاح‌شده"
        assert updated.json()["contract_type"] == "goods_purchase"
        assert updated.json()["current_version"] == 3
        assert updated.json()["status"] == "draft"
        assert updated.json()["approved_version"] is None

        replay = client.patch(url, headers=headers, json=payload)
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == updated.json()

        stale = client.patch(
            url,
            headers={"Idempotency-Key": "contract-metadata-stale-0001"},
            json={**payload, "title": "اصلاح با نسخه قدیمی"},
        )
        assert stale.status_code == 409

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}"
        )
        assert versions.status_code == 200, versions.text
        by_number = {item["version_number"]: item for item in versions.json()}
        assert set(by_number) == {1, 2, 3}
        assert by_number[2]["title_snapshot"] == "عنوان نسخه دوم"
        assert by_number[2]["body_snapshot"] == "متن کامل نسخه دوم که باید حفظ شود"
        assert by_number[3]["title_snapshot"] == "عنوان اصلاح‌شده"
        assert by_number[3]["body_snapshot"] == "متن کامل نسخه دوم که باید حفظ شود"

        audit = client.get(f"/api/audit?company_id={company}&limit=100")
        assert audit.status_code == 200, audit.text
        metadata_events = [
            event for event in audit.json()
            if event["action"] == "contract.metadata_updated"
            and event["entity_id"] == str(contract_id)
        ]
        assert len(metadata_events) == 1
        assert metadata_events[0]["version_number"] == 3

        with connect() as db:
            idempotency_rows = db.execute(
                """SELECT COUNT(*) AS total FROM api_idempotency_records
                   WHERE company_id=? AND operation=? AND idempotency_key=?""",
                (company, f"contracts.metadata.update:{contract_id}", headers["Idempotency-Key"]),
            ).fetchone()["total"]
        assert idempotency_rows == 1


def test_contract_metadata_update_rejects_non_draft_stale_and_duplicate_number():
    company = "company-metadata-guard"
    with TestClient(app) as client:
        first = client.post("/api/contracts", json={
            "company_id": company, "contract_number": "META-GUARD-1", "title": "پیش‌نویس اول"
        })
        second = client.post("/api/contracts", json={
            "company_id": company, "contract_number": "META-GUARD-2", "title": "پیش‌نویس دوم"
        })
        assert first.status_code == second.status_code == 201
        first_id = first.json()["id"]
        second_id = second.json()["id"]

        base_payload = {
            "company_id": company,
            "expected_current_version": 1,
            "contract_number": "META-GUARD-2",
            "title": "شماره تکراری",
        }
        duplicate = client.patch(
            f"/api/contracts/{first_id}/metadata",
            headers={"Idempotency-Key": "contract-metadata-duplicate-1"},
            json=base_payload,
        )
        assert duplicate.status_code == 409
        unchanged = client.get(f"/api/contracts?company_id={company}")
        first_row = next(item for item in unchanged.json() if item["id"] == first_id)
        assert first_row["current_version"] == 1
        assert first_row["contract_number"] == "META-GUARD-1"

        submitted = client.post(
            f"/api/contracts/{second_id}/submit?company_id={company}"
        )
        assert submitted.status_code == 200, submitted.text
        under_review = client.patch(
            f"/api/contracts/{second_id}/metadata",
            headers={"Idempotency-Key": "contract-metadata-review-0001"},
            json={
                **base_payload,
                "contract_number": "META-GUARD-2-EDIT",
                "title": "نباید در بررسی تغییر کند",
            },
        )
        assert under_review.status_code == 409


def test_contract_metadata_update_requires_specialist_role_and_company_scope(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-metadata-rbac"
    other_company = "company-metadata-other"
    manager_email = "metadata-manager@example.com"
    user_email = "metadata-user@example.com"
    other_email = "metadata-other@example.com"
    password = "Metadata-Update-Password-2026!"

    with TestClient(app) as client:
        # The application lifespan creates auth tables before memberships are provisioned.
        create_user_membership(manager_email, "Metadata Manager", password, company, "manager")
        create_user_membership(user_email, "Metadata User", password, company, "user")
        create_user_membership(other_email, "Other Company Manager", password, other_company, "manager")

        def login(email):
            response = client.post("/api/auth/login", json={"email": email, "password": password})
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        manager_headers = login(manager_email)
        user_headers = login(user_email)
        other_headers = login(other_email)

        created = client.post(
            "/api/contracts",
            headers=manager_headers,
            json={
                "company_id": company,
                "contract_number": "META-RBAC-001",
                "title": "قرارداد کنترل دسترسی",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]
        payload = {
            "company_id": company,
            "expected_current_version": 1,
            "contract_number": "META-RBAC-002",
            "title": "عنوان جدید مجاز",
        }
        url = f"/api/contracts/{contract_id}/metadata"

        denied_role = client.patch(
            url,
            headers={**user_headers, "Idempotency-Key": "contract-metadata-user-0001"},
            json=payload,
        )
        assert denied_role.status_code == 403

        denied_company = client.patch(
            url,
            headers={**other_headers, "Idempotency-Key": "contract-metadata-other-0001"},
            json=payload,
        )
        assert denied_company.status_code == 403

        allowed = client.patch(
            url,
            headers={**manager_headers, "Idempotency-Key": "contract-metadata-manager-0001"},
            json=payload,
        )
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["current_version"] == 2

def test_direct_contract_creation_idempotency_replays_conflicts_and_audits_once():
    company = "company-direct-contract-create-idempotency"
    payload = {
        "company_id": company,
        "contract_number": "DIRECT-IDEM-001",
        "title": "قرارداد ثبت مستقیم با کلید بازیابی",
        "contract_type": "service",
        "counterparty_name": "طرف آزمون",
    }
    headers = {"Idempotency-Key": "contract-create-direct-2026"}
    with TestClient(app) as client:
        created = client.post("/api/contracts", headers=headers, json=payload)
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]
        assert created.json()["current_version"] == 1

        replay = client.post("/api/contracts", headers=headers, json=payload)
        assert replay.status_code == 201, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == created.json()

        changed_payload = client.post(
            "/api/contracts",
            headers=headers,
            json={**payload, "title": "محتوای متفاوت با همان کلید"},
        )
        assert changed_payload.status_code == 409

        duplicate_number = client.post(
            "/api/contracts",
            headers={"Idempotency-Key": "contract-create-duplicate-2026"},
            json=payload,
        )
        assert duplicate_number.status_code == 409

        listed = client.get(f"/api/contracts?company_id={company}")
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()] == [contract_id]

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}"
        )
        assert versions.status_code == 200, versions.text
        assert [item["version_number"] for item in versions.json()] == [1]

        audit = client.get(f"/api/audit?company_id={company}&limit=100")
        assert audit.status_code == 200, audit.text
        creation_events = [
            item for item in audit.json()
            if item["action"] == "contract.created"
            and item["entity_id"] == str(contract_id)
        ]
        assert len(creation_events) == 1
        assert creation_events[0]["version_number"] == 1

        with connect() as db:
            idempotency_rows = db.execute(
                """SELECT COUNT(*) AS total FROM api_idempotency_records
                   WHERE company_id=? AND actor_id=0
                     AND operation='contracts.create' AND idempotency_key=?""",
                (company, headers["Idempotency-Key"]),
            ).fetchone()["total"]
        assert idempotency_rows == 1


def test_direct_contract_creation_idempotency_serializes_concurrent_sqlite_requests():
    company = "company-direct-contract-create-race"
    payload = {
        "company_id": company,
        "contract_number": "DIRECT-RACE-001",
        "title": "قرارداد ثبت هم‌زمان",
    }
    headers = {"Idempotency-Key": "contract-create-race-2026"}
    with TestClient(app) as client:
        barrier = Barrier(2)

        def create_same_contract():
            barrier.wait(timeout=10)
            return client.post("/api/contracts", headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(create_same_contract),
                executor.submit(create_same_contract),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [item.status_code for item in responses] == [201, 201], [
            item.text for item in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            item.headers.get("idempotency-replayed") == "true"
            for item in responses
        ) == 1

        rows = client.get(f"/api/contracts?company_id={company}")
        assert rows.status_code == 200, rows.text
        assert len(rows.json()) == 1
        with connect() as db:
            versions = db.execute(
                "SELECT COUNT(*) AS total FROM contract_versions WHERE contract_id=?",
                (responses[0].json()["id"],),
            ).fetchone()["total"]
            events = db.execute(
                """SELECT COUNT(*) AS total FROM audit_events
                   WHERE company_id=? AND entity_type='contract' AND entity_id=?
                     AND action='contract.created'""",
                (company, str(responses[0].json()["id"])),
            ).fetchone()["total"]
        assert versions == 1
        assert events == 1


def test_direct_contract_creation_idempotency_preserves_company_and_role_authorization(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    company = "company-direct-contract-create-rbac"
    other_company = "company-direct-contract-create-other"
    password = "Direct-Contract-Create-Password-2026!"
    with TestClient(app) as client:
        create_user_membership(
            "direct-create-manager@example.com", "Direct Create Manager",
            password, company, "manager",
        )
        create_user_membership(
            "direct-create-user@example.com", "Direct Create User",
            password, company, "user",
        )
        create_user_membership(
            "direct-create-other@example.com", "Other Company Manager",
            password, other_company, "manager",
        )

        def login(email):
            response = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        manager_headers = login("direct-create-manager@example.com")
        user_headers = login("direct-create-user@example.com")
        other_headers = login("direct-create-other@example.com")
        payload = {
            "company_id": company,
            "contract_number": "DIRECT-RBAC-001",
            "title": "قرارداد دسترسی کنترل‌شده",
        }
        denied_role = client.post(
            "/api/contracts",
            headers={**user_headers, "Idempotency-Key": "direct-create-user-2026"},
            json=payload,
        )
        assert denied_role.status_code == 403

        denied_company = client.post(
            "/api/contracts",
            headers={**other_headers, "Idempotency-Key": "direct-create-other-2026"},
            json=payload,
        )
        assert denied_company.status_code == 403

        allowed = client.post(
            "/api/contracts",
            headers={**manager_headers, "Idempotency-Key": "direct-create-manager-2026"},
            json=payload,
        )
        assert allowed.status_code == 201, allowed.text
        assert allowed.json()["company_id"] == company


def test_contract_obligation_waiver_is_manager_only_and_idempotent():
    company = "company-obligation-waiver"
    password = "Obligation-Waiver-2026!"
    specialist_email = "obligation.waiver.specialist@example.com"
    manager_email = "obligation.waiver.manager@example.com"

    with TestClient(app) as client:
        create_user_membership(
            specialist_email, "کارشناس تعهدات", password, company, "specialist"
        )
        create_user_membership(
            manager_email, "مدیر تعهدات", password, company, "manager"
        )

        def login(email):
            response = client.post(
                "/api/auth/login", json={"email": email, "password": password}
            )
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        specialist_headers = login(specialist_email)
        manager_headers = login(manager_email)

        contract = client.post(
            "/api/contracts",
            headers=manager_headers,
            json={
                "company_id": company,
                "contract_number": "OBL-WAIVER-001",
                "title": "قرارداد دارای تعهد قابل تعیین‌تکلیف",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]

        created = client.post(
            f"/api/contracts/{contract_id}/obligations?company_id={company}",
            headers=manager_headers,
            json={
                "title": "ارائه گزارش نهایی",
                "obligation_type": "report",
                "responsible_person": "واحد پیگیری",
                "due_date": date.today().isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        obligation_id = created.json()["id"]

        transition_url = (
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=waived"
        )
        reason = "به استناد تصمیم ثبت‌شده مالک فرایند، تعهد از دامنه اجرا خارج شد."

        # A specialist cannot waive, even when a reason is supplied.
        forbidden = client.post(
            transition_url,
            headers=specialist_headers,
            json={"resolution_note": reason},
        )
        assert forbidden.status_code == 403, forbidden.text

        # A manager must provide a non-empty reason before closing the obligation.
        missing_reason = client.post(
            transition_url,
            headers=manager_headers,
            json={"resolution_note": "   "},
        )
        assert missing_reason.status_code == 422, missing_reason.text

        key = "contract-obligation-waiver-idem-2026"
        first = client.post(
            transition_url,
            headers={**manager_headers, "Idempotency-Key": key},
            json={"resolution_note": reason},
        )
        assert first.status_code == 200, first.text
        assert first.json()["status"] == "waived"
        assert first.json()["due_state"] == "resolved"
        assert first.json()["action_required"] is False
        assert first.json()["resolution_note"] == reason
        assert first.json()["resolved_at"]

        replay = client.post(
            transition_url,
            headers={**manager_headers, "Idempotency-Key": key},
            json={"resolution_note": reason},
        )
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("idempotency-replayed") == "true"
        assert replay.json() == first.json()

        # A changed reason cannot reuse the already-committed operation key.
        mismatch = client.post(
            transition_url,
            headers={**manager_headers, "Idempotency-Key": key},
            json={"resolution_note": "دلیل متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        terminal_reopen = client.post(
            f"/api/contracts/{contract_id}/obligations/{obligation_id}/transition"
            f"?company_id={company}&target=in_progress",
            headers=manager_headers,
            json={},
        )
        assert terminal_reopen.status_code == 409, terminal_reopen.text

        register = client.get(
            f"/api/contract-obligations?company_id={company}&status=waived",
            headers=manager_headers,
        )
        assert register.status_code == 200, register.text
        assert [row["id"] for row in register.json()] == [obligation_id]

        with connect() as db:
            events = db.execute(
                "SELECT action,details_json FROM audit_events "
                "WHERE company_id=? AND entity_type='contract_obligation' "
                "AND entity_id=? ORDER BY id",
                (company, str(obligation_id)),
            ).fetchall()
            idempotency_rows = db.execute(
                "SELECT COUNT(*) AS total FROM api_idempotency_records "
                "WHERE company_id=? AND operation='contracts.obligation.transition'",
                (company,),
            ).fetchone()["total"]

        assert [row["action"] for row in events] == [
            "contract_obligation.created",
            "contract_obligation.status_changed",
        ]
        assert json.loads(events[-1]["details_json"])["new_status"] == "waived"
        assert json.loads(events[-1]["details_json"])["resolution_note"] == reason
        assert idempotency_rows == 1
