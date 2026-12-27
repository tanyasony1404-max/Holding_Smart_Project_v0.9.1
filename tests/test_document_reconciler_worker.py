from __future__ import annotations

import json
from urllib.error import HTTPError

import pytest

from scripts import document_reconciler as worker


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self):
        return self.payload


def test_worker_logs_in_and_calls_only_company_reconciliation(monkeypatch):
    requests = []
    responses = iter([
        {"access_token": "opaque-session-token", "token_type": "bearer"},
        {"company_id": "tenant-a", "checked": 1, "counts": {"committed": 1},
         "automatic_deletion": False},
    ])
    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse(next(responses))
    monkeypatch.setattr(worker, "urlopen", fake_urlopen)
    client = worker.DocumentReconcilerClient(
        api_url="http://holding-smart:8000",
        email="reconciler@example.com",
        password="not-logged",
        company_id="tenant-a",
        limit=12,
    )
    result = client.reconcile_once()
    assert result["counts"]["committed"] == 1
    assert len(requests) == 2
    assert requests[0][0].full_url.endswith("/api/auth/login")
    assert requests[1][0].full_url.endswith(
        "/api/companies/tenant-a/document-write-intents/reconcile?limit=12"
    )
    assert requests[1][0].get_header("Authorization") == "Bearer opaque-session-token"
    assert b"not-logged" not in requests[1][0].data


def test_worker_refreshes_expired_session_once(monkeypatch):
    requests = []
    responses = iter([
        {"access_token": "expired-token"},
        HTTPError("https://holding-smart/api/companies/x/document-write-intents/reconcile",
                  401, "expired", {}, None),
        {"access_token": "fresh-token"},
        {"checked": 0, "counts": {}, "automatic_deletion": False},
    ])
    def fake_urlopen(request, timeout):
        requests.append(request)
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        return FakeResponse(value)
    monkeypatch.setattr(worker, "urlopen", fake_urlopen)
    client = worker.DocumentReconcilerClient(
        api_url="https://holding.example.com", email="reconciler@example.com",
        password="secret", company_id="tenant-a",
    )
    result = client.reconcile_once()
    assert result["checked"] == 0
    assert len(requests) == 4
    assert requests[1].get_header("Authorization") == "Bearer expired-token"
    assert requests[3].get_header("Authorization") == "Bearer fresh-token"


@pytest.mark.parametrize("url", [
    "ftp://holding-smart:8000",
    "http://api.example.com",
    "https://user:password@holding.example.com",
])
def test_worker_rejects_unsafe_api_url(url):
    with pytest.raises(ValueError):
        worker._validate_api_url(url)


def test_worker_validates_batch_and_timeout_bounds():
    with pytest.raises(ValueError):
        worker.DocumentReconcilerClient(
            api_url="http://holding-smart:8000", email="worker@example.com",
            password="secret", company_id="tenant-a", limit=101,
        )
