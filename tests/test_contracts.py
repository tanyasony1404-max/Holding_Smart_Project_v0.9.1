from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH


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


def test_archive_is_blocked_until_current_version_approved():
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
        archived = client.post(f"/api/contracts/{item['id']}/transition?target=archived&company_id=company-a")
        assert archived.status_code == 200
        assert archived.json()["status"] == "archived"


def test_duplicate_contract_number_within_company_is_rejected():
    with TestClient(app) as client:
        payload = {"company_id": "company-a", "contract_number": "C-003", "title": "اول"}
        assert client.post("/api/contracts", json=payload).status_code == 201
        assert client.post("/api/contracts", json={**payload, "title": "دوم"}).status_code == 409
