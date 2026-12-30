"""PostgreSQL concurrency coverage for contract-version idempotency."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid

import pytest
psycopg = pytest.importorskip("psycopg", reason="PostgreSQL integration tests require psycopg.")
from psycopg.rows import dict_row
from fastapi.testclient import TestClient

from app.auth import create_user_membership
from app.database import is_postgres
from app.main import app


pytestmark = pytest.mark.skipif(
    not is_postgres(), reason="PostgreSQL integration tests require DATABASE_URL."
)


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_postgres_contract_version_creation_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-contract-version-idem-" + suffix
    email = "contract-version-idem-" + suffix + "@example.com"
    password = "Contract-Version-Idempotency-2026!"
    create_user_membership(email, "Contract Version Manager", password, company, "manager")

    with TestClient(app) as client:
        headers = _login(client, email, password)
        contract = client.post("/api/contracts", headers=headers, json={
            "company_id": company,
            "contract_number": "VERSION-IDEM-" + suffix,
            "title": "قرارداد پایه آزمون PostgreSQL",
        })
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        url = f"/api/contracts/{contract_id}/versions?company_id={company}"
        payload = {
            "title": "نسخه دوم آزمون هم‌زمانی",
            "body": "متن کامل نسخه دوم برای آزمون هم‌زمانی",
            "created_by": "untrusted-dashboard-value",
        }
        request_headers = {**headers, "Idempotency-Key": "pg-contract-version-" + uuid.uuid4().hex}
        barrier = Barrier(2)

        def add_version():
            barrier.wait(timeout=10)
            return client.post(url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(add_version) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert responses[0].json()["version_number"] == 2
        assert sum(response.headers.get("idempotency-replayed") == "true" for response in responses) == 1

        mismatch = client.post(url, headers=request_headers, json={**payload, "body": "متن متفاوت"})
        assert mismatch.status_code == 409, mismatch.text

        newer = client.post(
            url, headers={**headers, "Idempotency-Key": "pg-contract-version-new-" + uuid.uuid4().hex},
            json={"title": "نسخه سوم", "body": "نسخه سوم", "created_by": "dashboard"},
        )
        assert newer.status_code == 201, newer.text
        assert newer.json()["version_number"] == 3

        replay_after_newer = client.post(url, headers=request_headers, json=payload)
        assert replay_after_newer.status_code == 201, replay_after_newer.text
        assert replay_after_newer.headers.get("idempotency-replayed") == "true"
        assert replay_after_newer.json() == responses[0].json()

        versions = client.get(f"/api/contracts/{contract_id}/versions?company_id={company}", headers=headers)
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [3, 2, 1]

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "contract.version_created"
            and event["entity_id"] == str(contract_id)
        ]
        assert len(creation_events) == 2


def test_postgres_template_contract_creation_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-contract-idem-" + suffix
    password = "Template-Contract-Idempotency-2026!"
    creator_email = "template-creator-" + suffix + "@example.com"
    approver_email = "template-approver-" + suffix + "@example.com"
    publisher_email = "template-publisher-" + suffix + "@example.com"

    create_user_membership(creator_email, "Template Creator", password, company, "manager")
    create_user_membership(approver_email, "Template Approver", password, company, "manager")
    create_user_membership(publisher_email, "Template Publisher", password, company, "senior_manager")

    with TestClient(app) as client:
        creator_headers = _login(client, creator_email, password)
        approver_headers = _login(client, approver_email, password)
        publisher_headers = _login(client, publisher_email, password)

        template = client.post(
            "/api/templates",
            headers=creator_headers,
            json={
                "company_id": company,
                "code": "PG-TEMPLATE-IDEM",
                "name": "الگوی آزمون هم‌زمانی PostgreSQL",
                "body": "متن نسخه منتشرشده",
                "category": "خدمات",
                "scope": "company",
            },
        )
        assert template.status_code == 201, template.text
        template_id = template.json()["id"]

        submitted = client.post(
            f"/api/templates/{template_id}/submit?company_id={company}",
            headers=creator_headers,
        )
        assert submitted.status_code == 200, submitted.text

        approved = client.post(
            f"/api/templates/{template_id}/approve?company_id={company}",
            headers=approver_headers,
        )
        assert approved.status_code == 200, approved.text

        published = client.post(
            f"/api/templates/{template_id}/publish?company_id={company}",
            headers=publisher_headers,
        )
        assert published.status_code == 200, published.text

        payload = {
            "company_id": company,
            "contract_number": "PG-TEMPLATE-IDEM-" + suffix,
            "title": "قرارداد ایجادشده از الگو",
            "created_by": "untrusted-dashboard-value",
            "contract_type": "service",
            "counterparty_name": "شرکت آزمون",
            "amount_minor": 50000,
            "currency": "IRR",
        }
        idempotency_key = "pg-template-contract-" + uuid.uuid4().hex
        request_headers = {**creator_headers, "Idempotency-Key": idempotency_key}
        url = f"/api/templates/{template_id}/contracts"
        barrier = Barrier(2)

        def create_from_published_template():
            barrier.wait(timeout=10)
            return client.post(url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_from_published_template) for _ in range(2)]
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
            url,
            headers=request_headers,
            json={**payload, "title": "عنوان متفاوت"},
        )
        assert mismatch.status_code == 409, mismatch.text

        contract_id = responses[0].json()["id"]
        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=creator_headers,
        )
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [1]

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=creator_headers,
        )
        assert audit.status_code == 200, audit.text
        creation_events = [
            event for event in audit.json()
            if event["action"] == "contract.created_from_template"
            and event["entity_id"] == str(contract_id)
        ]
        assert len(creation_events) == 1


def test_postgres_template_revision_replay_is_serialized(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-rev-" + suffix
    password = "TmpPass-" + suffix + "-Aa!"
    author_email = "author-" + suffix + "@example.com"
    approver_email = "approver-" + suffix + "@example.com"
    publisher_email = "publisher-" + suffix + "@example.com"
    create_user_membership(author_email, "Author", password, company, "manager")
    create_user_membership(approver_email, "Approver", password, company, "manager")
    create_user_membership(publisher_email, "Publisher", password, company, "senior_manager")

    with TestClient(app) as client:
        author = _login(client, author_email, password)
        approver = _login(client, approver_email, password)
        publisher = _login(client, publisher_email, password)
        created = client.post("/api/templates", headers=author, json={
            "company_id": company, "code": "PG-REV-" + suffix,
            "name": "الگوی پایه", "body": "متن نسخه منتشرشده",
            "category": "خدمات", "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]
        for action, headers in (
            ("submit", author), ("approve", approver), ("publish", publisher)
        ):
            response = client.post(
                f"/api/templates/{template_id}/{action}?company_id={company}",
                headers=headers,
            )
            assert response.status_code == 200, response.text

        url = f"/api/templates/{template_id}/revisions?company_id={company}"
        key = "pg-template-revision-" + uuid.uuid4().hex
        headers = {**author, "Idempotency-Key": key}
        payload = {
            "name": "نسخه دوم", "body": "متن نسخه دوم", "category": "خدمات",
        }
        barrier = Barrier(2)

        def create_revision():
            barrier.wait(timeout=10)
            return client.post(url, headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_revision) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1
        mismatch = client.post(
            url, headers=headers, json={**payload, "body": "متن دیگر"},
        )
        assert mismatch.status_code == 409, mismatch.text

        versions = client.get(
            f"/api/templates/{template_id}/versions?company_id={company}",
            headers=author,
        )
        assert versions.status_code == 200, versions.text
        assert [(row["version_number"], row["status"]) for row in versions.json()] == [
            (2, "DRAFT"), (1, "PUBLISHED")
        ]


def test_postgres_template_creation_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-create-idem-" + suffix
    password = "Template-Create-" + suffix + "-Aa!"
    author_email = "template-create-" + suffix + "@example.com"
    other_email = "template-create-other-" + suffix + "@example.com"
    create_user_membership(author_email, "Template Creator", password, company, "manager")
    create_user_membership(other_email, "Other Template Creator", password, company, "manager")

    with TestClient(app) as client:
        author = _login(client, author_email, password)
        other_author = _login(client, other_email, password)
        payload = {
            "company_id": company,
            "code": "PG-TEMPLATE-CREATE-" + suffix,
            "name": "الگوی آزمون ایجاد تکرارناپذیر PostgreSQL",
            "body": "متن الگوی اولیه برای آزمون هم‌زمانی",
            "category": "خدمات",
            "scope": "company",
        }
        key = "pg-template-create-" + uuid.uuid4().hex
        headers = {**author, "Idempotency-Key": key}
        barrier = Barrier(2)

        def create_template_request():
            barrier.wait(timeout=10)
            return client.post("/api/templates", headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_template_request) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        mismatch = client.post(
            "/api/templates",
            headers=headers,
            json={**payload, "body": "متن متفاوت برای همان کلید"},
        )
        assert mismatch.status_code == 409, mismatch.text

        # The same tenant key is scoped to the authenticated actor; another
        # manager does not receive the first user's stored response.
        cross_actor = client.post(
            "/api/templates",
            headers={**other_author, "Idempotency-Key": key},
            json={**payload, "code": "PG-TEMPLATE-CREATE-OTHER-" + suffix},
        )
        assert cross_actor.status_code == 201, cross_actor.text
        assert cross_actor.json()["id"] != responses[0].json()["id"]

        template_id = responses[0].json()["id"]
        versions = client.get(
            f"/api/templates/{template_id}/versions?company_id={company}",
            headers=author,
        )
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [1]

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=author,
        )
        assert audit.status_code == 200, audit.text
        created_events = [
            event for event in audit.json()
            if event["action"] == "template.created"
            and event["entity_id"] == str(template_id)
        ]
        assert len(created_events) == 1


def test_postgres_template_transitions_replay_after_state_changes_and_retirement(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-transition-" + suffix
    password = "Template-Transition-" + suffix + "-Aa!"
    author_email = "template-author-" + suffix + "@example.com"
    approver_email = "template-approver-" + suffix + "@example.com"
    publisher_email = "template-publisher-" + suffix + "@example.com"
    create_user_membership(author_email, "Template Author", password, company, "manager")
    create_user_membership(approver_email, "Template Approver", password, company, "manager")
    create_user_membership(publisher_email, "Template Publisher", password, company, "senior_manager")

    with TestClient(app) as client:
        author = _login(client, author_email, password)
        approver = _login(client, approver_email, password)
        publisher = _login(client, publisher_email, password)
        created = client.post("/api/templates", headers=author, json={
            "company_id": company,
            "code": "PG-TEMPLATE-TRANSITION-" + suffix,
            "name": "الگوی آزمون انتقال امن",
            "body": "متن نسخه اول",
            "category": "خدمات",
            "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]

        def transition(action: str, headers: dict[str, str], key: str, version: int = 1):
            return client.post(
                f"/api/templates/{template_id}/{action}"
                f"?company_id={company}&version_number={version}",
                headers={**headers, "Idempotency-Key": key},
            )

        submit_key = "pg-template-transition-submit-" + uuid.uuid4().hex
        submitted = transition("submit", author, submit_key)
        assert submitted.status_code == 200, submitted.text
        submit_replay = transition("submit", author, submit_key)
        assert submit_replay.status_code == 200, submit_replay.text
        assert submit_replay.headers.get("idempotency-replayed") == "true"
        assert submit_replay.json() == submitted.json()

        approve_key = "pg-template-transition-approve-" + uuid.uuid4().hex
        approved = transition("approve", approver, approve_key)
        assert approved.status_code == 200, approved.text

        publish_key = "pg-template-transition-publish-" + uuid.uuid4().hex
        published = transition("publish", publisher, publish_key)
        assert published.status_code == 200, published.text
        assert published.json()["published_version"] == 1

        # Exact results remain recoverable after later successful lifecycle actions.
        assert transition("submit", author, submit_key).json() == submitted.json()
        approved_replay = transition("approve", approver, approve_key)
        assert approved_replay.status_code == 200, approved_replay.text
        assert approved_replay.headers.get("idempotency-replayed") == "true"
        assert approved_replay.json() == approved.json()

        revision = client.post(
            f"/api/templates/{template_id}/revisions?company_id={company}",
            headers=author,
            json={
                "name": "الگوی نسخه دوم",
                "body": "متن نسخه دوم",
                "category": "خدمات",
            },
        )
        assert revision.status_code == 201, revision.text
        assert revision.json()["version_number"] == 2

        changed_version = transition("submit", author, submit_key, version=2)
        assert changed_version.status_code == 409, changed_version.text

        retire_key = "pg-template-transition-retire-" + uuid.uuid4().hex
        retired = transition("retire", publisher, retire_key, version=2)
        assert retired.status_code == 200, retired.text
        retire_replay = transition("retire", publisher, retire_key, version=2)
        assert retire_replay.status_code == 200, retire_replay.text
        assert retire_replay.headers.get("idempotency-replayed") == "true"
        assert retire_replay.json() == retired.json()

        publish_replay = transition("publish", publisher, publish_key, version=1)
        assert publish_replay.status_code == 200, publish_replay.text
        assert publish_replay.headers.get("idempotency-replayed") == "true"
        assert publish_replay.json() == published.json()

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=author,
        )
        assert audit.status_code == 200, audit.text
        events = [
            event for event in audit.json()
            if event["entity_type"] == "contract_template"
            and event["entity_id"] == str(template_id)
        ]
        for action in (
            "template.submitted",
            "template.approved",
            "template.published",
            "template.retired",
        ):
            assert sum(event["action"] == action for event in events) == 1


def test_postgres_template_submit_transition_same_key_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-template-transition-race-" + suffix
    password = "Template-Race-" + suffix + "-Aa!"
    email = "template-race-" + suffix + "@example.com"
    create_user_membership(email, "Template Race Manager", password, company, "manager")

    with TestClient(app) as client:
        headers = _login(client, email, password)
        created = client.post("/api/templates", headers=headers, json={
            "company_id": company,
            "code": "PG-TEMPLATE-RACE-" + suffix,
            "name": "الگوی آزمون هم‌زمانی PostgreSQL",
            "body": "متن پیش‌نویس",
            "category": "خدمات",
            "scope": "company",
        })
        assert created.status_code == 201, created.text
        template_id = created.json()["id"]
        key = "pg-template-transition-race-" + uuid.uuid4().hex
        url = f"/api/templates/{template_id}/submit?company_id={company}&version_number=1"
        request_headers = {**headers, "Idempotency-Key": key}
        barrier = Barrier(2)

        def submit():
            barrier.wait(timeout=10)
            return client.post(url, headers=request_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            response.text for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=headers,
        )
        assert audit.status_code == 200, audit.text
        submit_events = [
            event for event in audit.json()
            if event["action"] == "template.submitted"
            and event["entity_id"] == str(template_id)
        ]
        assert len(submit_events) == 1


def test_postgres_contract_submission_and_approval_replay_after_newer_version(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-contract-version-pinned-" + suffix
    password = "Contract-Version-Pinned-" + suffix + "-Aa!"
    author_email = "contract-author-" + suffix + "@example.com"
    reviewer_email = "contract-reviewer-" + suffix + "@example.com"
    create_user_membership(author_email, "Contract Author", password, company, "manager")
    create_user_membership(reviewer_email, "Legal Reviewer", password, company, "manager")

    with TestClient(app) as client:
        author = _login(client, author_email, password)
        reviewer = _login(client, reviewer_email, password)
        created = client.post("/api/contracts", headers=author, json={
            "company_id": company,
            "contract_number": "PG-VERSION-PINNED-" + suffix,
            "title": "قرارداد آزمون نسخه‌محور PostgreSQL",
        })
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]

        submit_key = "pg-contract-submit-v1-" + uuid.uuid4().hex
        submit_v1_url = (
            f"/api/contracts/{contract_id}/submit"
            f"?company_id={company}&version_number=1"
        )
        submitted = client.post(
            submit_v1_url,
            headers={**author, "Idempotency-Key": submit_key},
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["version"] == 1

        approval_key = "pg-contract-reject-v1-" + uuid.uuid4().hex
        approval_v1_url = (
            f"/api/contracts/{contract_id}/approvals"
            f"?company_id={company}&version_number=1"
        )
        rejected_payload = {
            "stage": "legal",
            "approver_id": "untrusted-reviewer-label",
            "decision": "rejected",
            "comment": "رد نسخه اول در بازبینی حقوقی",
        }
        rejected = client.post(
            approval_v1_url,
            headers={**reviewer, "Idempotency-Key": approval_key},
            json=rejected_payload,
        )
        assert rejected.status_code == 200, rejected.text
        assert rejected.json()["decision"] == "rejected"

        version_url = f"/api/contracts/{contract_id}/versions?company_id={company}"
        version2 = client.post(
            version_url,
            headers={**author, "Idempotency-Key": "pg-contract-version-create-" + uuid.uuid4().hex},
            json={
                "title": "نسخه دوم پس از اصلاح",
                "body": "متن اصلاح‌شده قرارداد",
                "created_by": "untrusted-author-label",
            },
        )
        assert version2.status_code == 201, version2.text
        assert version2.json()["version_number"] == 2

        submit_replay = client.post(
            submit_v1_url,
            headers={**author, "Idempotency-Key": submit_key},
        )
        assert submit_replay.status_code == 200, submit_replay.text
        assert submit_replay.headers.get("idempotency-replayed") == "true"
        assert submit_replay.json() == submitted.json()

        rejection_replay = client.post(
            approval_v1_url,
            headers={**reviewer, "Idempotency-Key": approval_key},
            json=rejected_payload,
        )
        assert rejection_replay.status_code == 200, rejection_replay.text
        assert rejection_replay.headers.get("idempotency-replayed") == "true"
        assert rejection_replay.json() == rejected.json()

        # The old idempotency keys are version-scoped and cannot be reused
        # for the new version, even though the actor and action are unchanged.
        submit_v2_with_old_key = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=2",
            headers={**author, "Idempotency-Key": submit_key},
        )
        assert submit_v2_with_old_key.status_code == 409, submit_v2_with_old_key.text

        approval_v2_with_old_key = client.post(
            f"/api/contracts/{contract_id}/approvals?company_id={company}&version_number=2",
            headers={**reviewer, "Idempotency-Key": approval_key},
            json=rejected_payload,
        )
        assert approval_v2_with_old_key.status_code == 409, approval_v2_with_old_key.text

        submit_v2 = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=2",
            headers={**author, "Idempotency-Key": "pg-contract-submit-v2-" + uuid.uuid4().hex},
        )
        assert submit_v2.status_code == 200, submit_v2.text
        assert submit_v2.json()["version"] == 2

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=author,
        )
        assert audit.status_code == 200, audit.text
        events = [
            event for event in audit.json()
            if event["entity_type"] == "contract"
            and event["entity_id"] == str(contract_id)
        ]
        submitted_events = [
            event for event in events if event["action"] == "contract.submitted"
        ]
        approval_events = [
            event for event in events if event["action"] == "contract.approval_recorded"
        ]
        assert sorted(event["version_number"] for event in submitted_events) == [1, 2]
        assert len(approval_events) == 1
        assert approval_events[0]["version_number"] == 1



def test_postgres_contract_amendment_creation_is_idempotent_under_concurrency(monkeypatch):
    """Two concurrent retries must commit one child, one audit event and one replay."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-amendment-idem-" + suffix
    password = "Amendment-Idempotency-" + suffix + "-Aa!"
    author_email = "amendment-author-" + suffix + "@example.com"
    approver_email = "amendment-approver-" + suffix + "@example.com"
    publisher_email = "amendment-publisher-" + suffix + "@example.com"

    create_user_membership(author_email, "Amendment Author", password, company, "manager")
    create_user_membership(approver_email, "Amendment Approver", password, company, "manager")
    create_user_membership(publisher_email, "Amendment Publisher", password, company, "senior_manager")

    with TestClient(app) as client:
        author = _login(client, author_email, password)
        approver = _login(client, approver_email, password)
        publisher = _login(client, publisher_email, password)

        template = client.post("/api/templates", headers=author, json={
            "company_id": company,
            "code": "PG-AMD-IDEM-" + suffix,
            "name": "الگوی آزمون الحاقیه",
            "body": "متن منتشرشده الگوی الحاقیه",
            "category": "الحاقیه",
            "scope": "company",
        })
        assert template.status_code == 201, template.text
        template_id = template.json()["id"]
        for action, actor_headers in (
            ("submit", author), ("approve", approver), ("publish", publisher)
        ):
            response = client.post(
                f"/api/templates/{template_id}/{action}?company_id={company}",
                headers=actor_headers,
            )
            assert response.status_code == 200, response.text

        parent = client.post("/api/contracts", headers=author, json={
            "company_id": company,
            "contract_number": "PG-AMD-PARENT-" + suffix,
            "title": "قرارداد مادر آزمون الحاقیه",
            "contract_type": "service",
            "counterparty_name": "طرف قرارداد آزمون",
            "amount_minor": 1250000,
            "currency": "IRR",
        })
        assert parent.status_code == 201, parent.text
        parent_id = parent.json()["id"]
        base_text = "متن دقیق نسخه مبنای تأییدشده برای آزمون هم‌زمانی"
        version = client.post(
            f"/api/contracts/{parent_id}/versions?company_id={company}",
            headers=author,
            json={
                "title": "نسخه مبنای قرارداد مادر",
                "body": base_text,
                "created_by": "untrusted-test-value",
            },
        )
        assert version.status_code == 201, version.text

        # Use the isolated CI superuser only to seed the already-approved
        # baseline. All amendment requests under test use the restricted app role.
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
            admin.execute(
                "UPDATE public.contracts SET status='approved',approved_version=current_version "
                "WHERE id=%s AND company_id=%s",
                (parent_id, company),
            )

        url = f"/api/contracts/{parent_id}/amendments?company_id={company}"
        payload = {
            "template_id": template_id,
            "contract_number": "PG-AMD-CHILD-" + suffix,
            "title": "الحاقیه آزمون هم‌زمانی",
            "amendment_type": "modifying",
            "reason": "اصلاح توافق‌شده دامنه خدمات",
            "change_summary": "ثبت فقط یک الحاقیه در برابر دو درخواست هم‌زمان",
            "before_text": base_text,
            "after_text": "متن اصلاح‌شده الحاقیه برای آزمون هم‌زمانی",
        }
        key = "pg-amendment-idempotency-" + suffix
        request_headers = {**author, "Idempotency-Key": key}
        barrier = Barrier(2)

        def create_amendment():
            barrier.wait(timeout=10)
            return client.post(url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(create_amendment) for _ in range(2)]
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
            headers=request_headers,
            json={**payload, "after_text": "متن متفاوت برای همان کلید"},
        )
        assert mismatch.status_code == 409, mismatch.text

        child_id = responses[0].json()["amendment_contract_id"]
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"], row_factory=dict_row) as admin:
            actor_id = admin.execute(
                "SELECT id FROM public.auth_users WHERE email=%s",
                (author_email,),
            ).fetchone()["id"]
            counts = admin.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM public.contract_amendments
                     WHERE company_id=%s AND parent_contract_id=%s) AS amendments,
                    (SELECT COUNT(*) FROM public.audit_events
                     WHERE company_id=%s AND entity_type='contract_amendment'
                       AND entity_id=%s AND action='contract.amendment_created') AS audits,
                    (SELECT COUNT(*) FROM public.api_idempotency_records
                     WHERE company_id=%s AND actor_id=%s
                       AND operation='contracts.amendment.create'
                       AND idempotency_key=%s) AS idempotency_rows
                """,
                (company, parent_id, company, str(child_id), company, int(actor_id), key),
            ).fetchone()
        assert counts["amendments"] == 1
        assert counts["audits"] == 1
        assert counts["idempotency_rows"] == 1


def test_postgres_contract_submission_and_stage_approvals_are_ordered_and_idempotent(
    monkeypatch,
):
    """Contract submission and all approval stages must replay atomically in PostgreSQL."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:10]
    company = "pg-contract-approval-" + suffix
    password = "Contract-Approval-" + suffix + "-Aa!"
    accounts = {
        "author": (f"approval-author-{suffix}@example.com", "manager"),
        "submitter": (f"approval-submitter-{suffix}@example.com", "specialist"),
        "legal": (f"approval-legal-{suffix}@example.com", "manager"),
        "finance": (f"approval-finance-{suffix}@example.com", "manager"),
        "executive": (f"approval-executive-{suffix}@example.com", "senior_manager"),
    }

    with TestClient(app) as client:
        headers = {}
        for role, (email, membership_role) in accounts.items():
            create_user_membership(
                email, f"Approval {role.title()}", password, company, membership_role
            )
            headers[role] = _login(client, email, password)

        created = client.post(
            "/api/contracts",
            headers=headers["author"],
            json={
                "company_id": company,
                "contract_number": "PG-APPROVAL-" + suffix,
                "title": "قرارداد آزمون گردش تأیید PostgreSQL",
            },
        )
        assert created.status_code == 201, created.text
        contract_id = created.json()["id"]
        version_number = created.json()["current_version"]

        submit_url = f"/api/contracts/{contract_id}/submit?company_id={company}"
        submit_headers = {
            **headers["submitter"],
            "Idempotency-Key": "pg-contract-submit-" + uuid.uuid4().hex,
        }
        submit_barrier = Barrier(2)

        def submit_contract():
            submit_barrier.wait(timeout=10)
            return client.post(submit_url, headers=submit_headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(submit_contract) for _ in range(2)]
            submissions = [future.result(timeout=45) for future in futures]

        assert [response.status_code for response in submissions] == [200, 200], [
            (response.status_code, response.text) for response in submissions
        ]
        assert submissions[0].json() == submissions[1].json()
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in submissions
        ) == 1
        assert submissions[0].json()["required_stages"] == ["legal", "finance", "executive"]

        approval_url = f"/api/contracts/{contract_id}/approvals?company_id={company}"
        base_payload = {
            "approver_id": "untrusted-client-approver",
            "decision": "approved",
        }

        # A version author cannot approve their own version, even with the manager role.
        author_self_approval = client.post(
            approval_url,
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-approval-author-self-" + suffix,
            },
            json={**base_payload, "stage": "legal", "comment": "self approval attempt"},
        )
        assert author_self_approval.status_code == 403, author_self_approval.text

        # The next stage is enforced: finance cannot bypass legal.
        out_of_order = client.post(
            approval_url,
            headers=headers["finance"],
            json={**base_payload, "stage": "finance", "comment": "out of order"},
        )
        assert out_of_order.status_code == 409, out_of_order.text

        legal_key = "pg-contract-approval-legal-" + suffix
        legal_headers = {**headers["legal"], "Idempotency-Key": legal_key}
        legal_payload = {
            **base_payload,
            "stage": "legal",
            "comment": "بررسی حقوقی انجام شد",
        }
        legal_barrier = Barrier(2)

        def approve_legal():
            legal_barrier.wait(timeout=10)
            return client.post(approval_url, headers=legal_headers, json=legal_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(approve_legal) for _ in range(2)]
            legal_responses = [future.result(timeout=45) for future in futures]

        assert [response.status_code for response in legal_responses] == [200, 200], [
            (response.status_code, response.text) for response in legal_responses
        ]
        assert legal_responses[0].json() == legal_responses[1].json()
        assert legal_responses[0].json()["next_stage"] == "finance"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in legal_responses
        ) == 1

        legal_key_mismatch = client.post(
            approval_url,
            headers=legal_headers,
            json={**legal_payload, "comment": "متن تغییر یافته"},
        )
        assert legal_key_mismatch.status_code == 409, legal_key_mismatch.text

        # An approver cannot approve a later stage for the same contract version.
        legal_reuse = client.post(
            approval_url,
            headers={
                **headers["legal"],
                "Idempotency-Key": "pg-contract-approval-legal-reuse-" + suffix,
            },
            json={**base_payload, "stage": "finance", "comment": "same person"},
        )
        assert legal_reuse.status_code == 409, legal_reuse.text

        # The version author is also barred from later approval stages.
        author_finance = client.post(
            approval_url,
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-contract-approval-author-finance-" + suffix,
            },
            json={**base_payload, "stage": "finance", "comment": "author attempt"},
        )
        assert author_finance.status_code == 403, author_finance.text

        finance_key = "pg-contract-approval-finance-" + suffix
        finance_headers = {**headers["finance"], "Idempotency-Key": finance_key}
        finance_payload = {
            **base_payload,
            "stage": "finance",
            "comment": "بررسی مالی انجام شد",
        }
        finance_barrier = Barrier(2)

        def approve_finance():
            finance_barrier.wait(timeout=10)
            return client.post(approval_url, headers=finance_headers, json=finance_payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(approve_finance) for _ in range(2)]
            finance_responses = [future.result(timeout=45) for future in futures]

        assert [response.status_code for response in finance_responses] == [200, 200], [
            (response.status_code, response.text) for response in finance_responses
        ]
        assert finance_responses[0].json() == finance_responses[1].json()
        assert finance_responses[0].json()["next_stage"] == "executive"
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in finance_responses
        ) == 1

        # Executive approval is restricted to senior_manager membership.
        insufficient_role = client.post(
            approval_url,
            headers={
                **headers["finance"],
                "Idempotency-Key": "pg-contract-approval-finance-exec-" + suffix,
            },
            json={**base_payload, "stage": "executive", "comment": "wrong role"},
        )
        assert insufficient_role.status_code == 403, insufficient_role.text

        executive_key = "pg-contract-approval-executive-" + suffix
        executive_headers = {**headers["executive"], "Idempotency-Key": executive_key}
        executive_payload = {
            **base_payload,
            "stage": "executive",
            "comment": "تأیید نهایی مدیر ارشد",
        }
        executive = client.post(
            approval_url, headers=executive_headers, json=executive_payload
        )
        assert executive.status_code == 200, executive.text
        assert executive.json() == {
            "status": "approved",
            "approved_version": version_number,
        }

        # Replaying the final decision remains safe after the contract is approved.
        executive_replay = client.post(
            approval_url, headers=executive_headers, json=executive_payload
        )
        assert executive_replay.status_code == 200, executive_replay.text
        assert executive_replay.headers.get("idempotency-replayed") == "true"
        assert executive_replay.json() == executive.json()

        contract_state = client.get(
            f"/api/contracts?company_id={company}", headers=headers["author"]
        )
        assert contract_state.status_code == 200, contract_state.text
        approved = next(row for row in contract_state.json() if row["id"] == contract_id)
        assert approved["status"] == "approved"
        assert approved["approved_version"] == version_number

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100", headers=headers["author"]
        )
        assert audit.status_code == 200, audit.text
        events = [
            row for row in audit.json()
            if row["entity_type"] == "contract" and row["entity_id"] == str(contract_id)
        ]
        assert sum(row["action"] == "contract.submitted" for row in events) == 1
        assert sum(row["action"] == "contract.approval_recorded" for row in events) == 3

        # Verify the audit/approval write count and actor identities with an admin
        # connection, which bypasses tenant RLS but still executes immutability triggers.
        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"], row_factory=dict_row) as admin:
            approval_rows = admin.execute(
                """SELECT stage,decision,approver_id
                   FROM public.contract_approvals
                   WHERE contract_id=%s AND version_number=%s
                   ORDER BY id""",
                (contract_id, version_number),
            ).fetchall()
        assert [row["stage"] for row in approval_rows] == ["legal", "finance", "executive"]
        assert [row["decision"] for row in approval_rows] == ["approved"] * 3
        assert [row["approver_id"] for row in approval_rows] == [
            accounts["legal"][0], accounts["finance"][0], accounts["executive"][0]
        ]

        with psycopg.connect(os.environ["DATABASE_ADMIN_URL"], autocommit=True) as admin:
            with pytest.raises(psycopg.Error, match="contract approval history is immutable"):
                admin.execute(
                    """UPDATE public.contract_approvals SET comment='tampered'
                       WHERE contract_id=%s AND version_number=%s AND stage='legal'""",
                    (contract_id, version_number),
                )
            with pytest.raises(psycopg.Error, match="contract approval history is immutable"):
                admin.execute(
                    """DELETE FROM public.contract_approvals
                       WHERE contract_id=%s AND version_number=%s AND stage='legal'""",
                    (contract_id, version_number),
                )


def test_postgres_new_version_invalidates_prior_signature_review_and_archive_gate(monkeypatch):
    """A prior approved/signature version cannot satisfy the PostgreSQL archive gate."""
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-signature-version-pin-" + suffix
    password = "Signature-Version-Pinning-" + suffix + "-Aa!"
    accounts = {
        "author": (f"version-author-{suffix}@example.com", "manager"),
        "legal": (f"version-legal-{suffix}@example.com", "manager"),
        "finance": (f"version-finance-{suffix}@example.com", "manager"),
        "executive": (f"version-executive-{suffix}@example.com", "senior_manager"),
        "reviewer": (f"version-reviewer-{suffix}@example.com", "manager"),
    }
    for role, (email, membership_role) in accounts.items():
        create_user_membership(
            email, f"Version Pinning {role.title()}", password, company, membership_role
        )

    with TestClient(app) as client:
        headers = {
            role: _login(client, email, password)
            for role, (email, _membership_role) in accounts.items()
        }
        contract = client.post(
            "/api/contracts",
            headers=headers["author"],
            json={
                "company_id": company,
                "contract_number": "PG-SIG-VERSION-" + suffix,
                "title": "قرارداد آزمون پین نسخه شواهد امضا",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        readiness_url = (
            f"/api/contracts/{contract_id}/archive-readiness?company_id={company}"
        )

        submitted = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=1",
            headers=headers["author"],
        )
        assert submitted.status_code == 200, submitted.text
        for stage in ("legal", "finance", "executive"):
            approval = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id={company}&version_number=1",
                headers=headers[stage],
                json={
                    "stage": stage,
                    "approver_id": "untrusted-client-value",
                    "decision": "approved",
                    "comment": "بررسی نسخه اول",
                },
            )
            assert approval.status_code == 200, approval.text

        v1_document = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers["author"],
            files={
                "file": (
                    "signed-v1.pdf",
                    b"%PDF-1.7\nPostgreSQL signature evidence v1\n",
                    "application/pdf",
                )
            },
        )
        assert v1_document.status_code == 201, v1_document.text
        v1_signature = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=1",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-signature-v1-record-" + suffix,
            },
            json={
                "signer_name": "نماینده نسخه اول",
                "signer_capacity": "نماینده مجاز",
                "authority_reference": "مصوبه نسخه اول",
                "signing_method": "manual",
                "signed_at": "2026-12-17T12:00:00+03:30",
                "evidence_document_id": v1_document.json()["id"],
            },
        )
        assert v1_signature.status_code == 201, v1_signature.text
        v1_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v1_signature.json()['id']}"
            f"/review?company_id={company}",
            headers={
                **headers["reviewer"],
                "Idempotency-Key": "pg-signature-v1-review-" + suffix,
            },
            json={
                "decision": "accepted",
                "review_note": "مدرک نسخه اول مستقل بررسی شد",
            },
        )
        assert v1_review.status_code == 200, v1_review.text
        assert v1_review.json()["review_status"] == "accepted"
        ready_v1 = client.get(readiness_url, headers=headers["author"])
        assert ready_v1.status_code == 200, ready_v1.text
        assert ready_v1.json()["ready"] is True
        assert ready_v1.json()["accepted_count"] == 1

        # Create a new immutable version; prior approval/signature records remain
        # history only and must not satisfy the current-version archive gate.
        v2 = client.post(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-contract-v2-create-" + suffix,
            },
            json={
                "title": "نسخه دوم قرارداد",
                "body": "متن نسخه دوم قرارداد با اصلاح شرایط",
                "created_by": "untrusted-client-value",
            },
        )
        assert v2.status_code == 201, v2.text
        assert v2.json()["version_number"] == 2

        readiness_v2_draft = client.get(readiness_url, headers=headers["author"])
        assert readiness_v2_draft.status_code == 200, readiness_v2_draft.text
        blockers = {item["code"] for item in readiness_v2_draft.json()["blockers"]}
        assert readiness_v2_draft.json()["ready"] is False
        assert readiness_v2_draft.json()["current_version"] == 2
        assert readiness_v2_draft.json()["approved_version"] is None
        assert readiness_v2_draft.json()["signature_count"] == 0
        assert {
            "contract_not_approved",
            "approved_version_not_current",
            "signature_evidence_missing",
        } <= blockers

        signature_history = client.get(
            f"/api/contracts/{contract_id}/signatures?company_id={company}",
            headers=headers["author"],
        )
        assert signature_history.status_code == 200, signature_history.text
        historical = next(
            row for row in signature_history.json()
            if row["id"] == v1_signature.json()["id"]
        )
        assert historical["version_number"] == 1
        assert historical["current_version_number"] == 2
        assert historical["review_status"] == "accepted"

        with pytest.raises(
            psycopg.errors.CheckViolation,
            match="contract archive requires the currently approved contract version",
        ):
            with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as admin:
                admin.execute(
                    "UPDATE public.contracts SET archive_status='archived' "
                    "WHERE company_id=%s AND id=%s",
                    (company, contract_id),
                )

        early_archive = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived"
            f"&company_id={company}&expected_current_version=2",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-contract-v2-early-archive-" + suffix,
            },
        )
        assert early_archive.status_code == 409, early_archive.text

        submitted_v2 = client.post(
            f"/api/contracts/{contract_id}/submit?company_id={company}&version_number=2",
            headers=headers["author"],
        )
        assert submitted_v2.status_code == 200, submitted_v2.text
        for stage in ("legal", "finance", "executive"):
            approval = client.post(
                f"/api/contracts/{contract_id}/approvals?company_id={company}&version_number=2",
                headers=headers[stage],
                json={
                    "stage": stage,
                    "approver_id": "untrusted-client-value",
                    "decision": "approved",
                    "comment": "بررسی نسخه دوم",
                },
            )
            assert approval.status_code == 200, approval.text

        stale_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v1_signature.json()['id']}"
            f"/review?company_id={company}",
            headers={
                **headers["reviewer"],
                "Idempotency-Key": "pg-signature-v1-stale-review-" + suffix,
            },
            json={
                "decision": "accepted",
                "review_note": "تلاش برای استفاده مجدد از مدرک نسخه اول",
            },
        )
        assert stale_review.status_code == 409, stale_review.text

        stale_document = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=2",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-signature-v2-stale-doc-" + suffix,
            },
            json={
                "signer_name": "نماینده نسخه دوم",
                "signer_capacity": "نماینده مجاز",
                "authority_reference": "مصوبه نسخه دوم",
                "signing_method": "manual",
                "signed_at": "2026-12-17T12:30:00+03:30",
                "evidence_document_id": v1_document.json()["id"],
            },
        )
        assert stale_document.status_code == 404, stale_document.text

        v2_document = client.post(
            f"/api/contracts/{contract_id}/documents?company_id={company}",
            headers=headers["author"],
            files={
                "file": (
                    "signed-v2.pdf",
                    b"%PDF-1.7\nPostgreSQL signature evidence v2\n",
                    "application/pdf",
                )
            },
        )
        assert v2_document.status_code == 201, v2_document.text
        v2_signature = client.post(
            f"/api/contracts/{contract_id}/signatures?company_id={company}"
            "&expected_current_version=2",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-signature-v2-record-" + suffix,
            },
            json={
                "signer_name": "نماینده نسخه دوم",
                "signer_capacity": "نماینده مجاز",
                "authority_reference": "مصوبه نسخه دوم",
                "signing_method": "manual",
                "signed_at": "2026-12-17T12:30:00+03:30",
                "evidence_document_id": v2_document.json()["id"],
            },
        )
        assert v2_signature.status_code == 201, v2_signature.text
        v2_review = client.post(
            f"/api/contracts/{contract_id}/signatures/{v2_signature.json()['id']}"
            f"/review?company_id={company}",
            headers={
                **headers["reviewer"],
                "Idempotency-Key": "pg-signature-v2-review-" + suffix,
            },
            json={
                "decision": "accepted",
                "review_note": "مدرک نسخه دوم مستقل بررسی شد",
            },
        )
        assert v2_review.status_code == 200, v2_review.text

        readiness_final = client.get(readiness_url, headers=headers["author"])
        assert readiness_final.status_code == 200, readiness_final.text
        assert readiness_final.json()["ready"] is True
        assert readiness_final.json()["current_version"] == 2
        assert readiness_final.json()["approved_version"] == 2
        assert readiness_final.json()["signature_count"] == 1
        assert readiness_final.json()["accepted_count"] == 1
        assert readiness_final.json()["blockers"] == []

        archived = client.post(
            f"/api/contracts/{contract_id}/transition?target=archived"
            f"&company_id={company}&expected_current_version=2",
            headers={
                **headers["author"],
                "Idempotency-Key": "pg-contract-v2-archive-" + suffix,
            },
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["archive_status"] == "archived"
        assert archived.json()["current_version"] == 2
        assert archived.json()["approved_version"] == 2

        with psycopg.connect(
            os.environ["DATABASE_ADMIN_URL"], row_factory=dict_row
        ) as admin:
            historical_rows = admin.execute(
                """SELECT s.version_number,r.decision
                   FROM public.contract_signatures s
                   JOIN public.contract_signature_reviews r ON r.signature_id=s.id
                   WHERE s.company_id=%s AND s.contract_id=%s
                   ORDER BY s.version_number""",
                (company, contract_id),
            ).fetchall()
        assert [row["version_number"] for row in historical_rows] == [1, 2]
        assert [row["decision"] for row in historical_rows] == ["accepted", "accepted"]

def test_postgres_contract_metadata_update_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-contract-metadata-" + suffix
    email = "contract-metadata-" + suffix + "@example.com"
    password = "Contract-Metadata-Password-2026!"
    create_user_membership(email, "Contract Metadata Manager", password, company, "manager")

    with TestClient(app) as client:
        headers = _login(client, email, password)
        contract = client.post(
            "/api/contracts",
            headers=headers,
            json={
                "company_id": company,
                "contract_number": "META-" + suffix,
                "title": "عنوان اولیه",
                "contract_type": "service",
            },
        )
        assert contract.status_code == 201, contract.text
        contract_id = contract.json()["id"]
        payload = {
            "company_id": company,
            "expected_current_version": 1,
            "contract_number": "META-REV-" + suffix,
            "title": "عنوان نسخه جدید",
            "contract_type": "goods_purchase",
            "counterparty_name": "طرف آزمون",
            "counterparty_registration_no": "REG-" + suffix,
            "responsible_person": "واحد آزمون",
            "amount_minor": 70000,
            "currency": "IRR",
            "start_date": "2026-12-22",
            "end_date": "2027-12-22",
            "notes": "آزمون هم‌زمانی PostgreSQL",
        }
        url = f"/api/contracts/{contract_id}/metadata"
        request_headers = {
            **headers,
            "Idempotency-Key": "pg-contract-metadata-" + uuid.uuid4().hex,
        }
        barrier = Barrier(2)

        def update_metadata():
            barrier.wait(timeout=10)
            return client.patch(url, headers=request_headers, json=payload)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(update_metadata),
                executor.submit(update_metadata),
            ]
            responses = [future.result(timeout=30) for future in futures]

        assert [response.status_code for response in responses] == [200, 200], [
            (response.status_code, response.text) for response in responses
        ]
        assert responses[0].json() == responses[1].json()
        assert responses[0].json()["current_version"] == 2
        assert sum(
            response.headers.get("idempotency-replayed") == "true"
            for response in responses
        ) == 1

        stale = client.patch(
            url,
            headers={**headers, "Idempotency-Key": "pg-contract-metadata-stale-" + suffix},
            json={**payload, "title": "stale metadata"},
        )
        assert stale.status_code == 409, stale.text

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=headers,
        )
        assert versions.status_code == 200, versions.text
        assert [item["version_number"] for item in versions.json()] == [2, 1]
        assert versions.json()[0]["title_snapshot"] == "عنوان نسخه جدید"

        audit = client.get(f"/api/audit?company_id={company}&limit=100", headers=headers)
        assert audit.status_code == 200, audit.text
        metadata_events = [
            event for event in audit.json()
            if event["action"] == "contract.metadata_updated"
            and event["entity_id"] == str(contract_id)
        ]
        assert len(metadata_events) == 1

def test_postgres_direct_contract_creation_is_idempotent_under_concurrency(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    suffix = uuid.uuid4().hex[:12]
    company = "pg-contract-create-" + suffix
    email = "contract-create-" + suffix + "@example.com"
    password = "Contract-Create-Idempotency-2026!"
    create_user_membership(email, "Contract Create Manager", password, company, "manager")

    with TestClient(app) as client:
        headers = _login(client, email, password)
        payload = {
            "company_id": company,
            "contract_number": "CREATE-" + suffix,
            "title": "قرارداد ایجاد هم‌زمان PostgreSQL",
            "contract_type": "service",
            "counterparty_name": "طرف آزمون",
        }
        request_headers = {
            **headers,
            "Idempotency-Key": "pg-contract-create-" + uuid.uuid4().hex,
        }
        barrier = Barrier(2)

        def create_contract():
            barrier.wait(timeout=10)
            return client.post(
                "/api/contracts",
                headers=request_headers,
                json=payload,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(create_contract),
                executor.submit(create_contract),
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
        contract_id = responses[0].json()["id"]
        contracts = client.get(
            f"/api/contracts?company_id={company}",
            headers=headers,
        )
        assert contracts.status_code == 200, contracts.text
        assert [row["id"] for row in contracts.json()] == [contract_id]

        versions = client.get(
            f"/api/contracts/{contract_id}/versions?company_id={company}",
            headers=headers,
        )
        assert versions.status_code == 200, versions.text
        assert [row["version_number"] for row in versions.json()] == [1]

        audit = client.get(
            f"/api/audit?company_id={company}&limit=100",
            headers=headers,
        )
        assert audit.status_code == 200, audit.text
        events = [
            row for row in audit.json()
            if row["action"] == "contract.created"
            and row["entity_id"] == str(contract_id)
        ]
        assert len(events) == 1

        changed_payload = client.post(
            "/api/contracts",
            headers=request_headers,
            json={**payload, "title": "محتوای متفاوت با همان کلید"},
        )
        assert changed_payload.status_code == 409, changed_payload.text
