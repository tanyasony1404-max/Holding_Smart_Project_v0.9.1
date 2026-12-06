from fastapi.testclient import TestClient
from app.main import app
from app.database import DB_PATH


def setup_function():
    if DB_PATH.exists():
        DB_PATH.unlink()


def test_template_to_contract_and_sequential_approval():
    with TestClient(app) as client:
        template = client.post("/api/templates", json={
            "company_id": "co-1", "code": "NDA", "name": "محرمانگی",
            "body": "متن پایه محرمانگی", "is_official": True
        })
        assert template.status_code == 201
        contract = client.post(f"/api/templates/{template.json()['id']}/contracts", json={
            "company_id": "co-1", "contract_number": "NDA-001",
            "title": "توافق محرمانگی", "created_by": "dev-user"
        })
        assert contract.status_code == 201
        cid = contract.json()["id"]
        assert len(client.get(f"/api/contracts/{cid}/versions?company_id=co-1").json()) == 1
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-1").status_code == 200

        for stage in ("legal", "finance", "executive"):
            result = client.post(f"/api/contracts/{cid}/approvals?company_id=co-1", json={
                "stage": stage, "approver_id": f"{stage}-user",
                "decision": "approved", "comment": "بررسی شد"
            })
            assert result.status_code == 200
        assert result.json()["status"] == "approved"
        archived = client.post(f"/api/contracts/{cid}/transition?target=archived&company_id=co-1")
        assert archived.status_code == 200
        assert client.post(f"/api/contracts/{cid}/versions?company_id=co-1", json={
            "title": "نسخه بعدی", "body": "تغییر", "created_by": "dev-user"
        }).status_code == 409


def test_approval_order_is_enforced():
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "co-2", "contract_number": "C-1", "title": "قرارداد"
        }).json()
        assert client.post(f"/api/contracts/{item['id']}/submit?company_id=co-2").status_code == 200
        response = client.post(f"/api/contracts/{item['id']}/approvals?company_id=co-2", json={
            "stage": "finance", "approver_id": "f1", "decision": "approved"
        })
        assert response.status_code == 409


def test_rejection_requires_new_version_before_resubmission():
    with TestClient(app) as client:
        item = client.post("/api/contracts", json={
            "company_id": "co-3", "contract_number": "C-REJ", "title": "قرارداد قابل اصلاح"
        }).json()
        cid = item["id"]
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 200
        rejected = client.post(f"/api/contracts/{cid}/approvals?company_id=co-3", json={
            "stage": "legal", "approver_id": "legal-reviewer", "decision": "rejected",
            "comment": "نیازمند اصلاح"
        })
        assert rejected.status_code == 200
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 409
        version = client.post(f"/api/contracts/{cid}/versions?company_id=co-3", json={
            "title": "نسخه اصلاح‌شده", "body": "متن اصلاح‌شده", "created_by": "author"
        })
        assert version.status_code == 201
        assert client.post(f"/api/contracts/{cid}/submit?company_id=co-3").status_code == 200
