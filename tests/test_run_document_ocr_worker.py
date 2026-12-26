from __future__ import annotations

import sys

import pytest

from scripts import run_document_ocr_worker as runner


def _configure_worker_context(monkeypatch):
    monkeypatch.setattr(
        runner, "_worker_context", lambda: ("company-test", "worker-test", None)
    )


def test_one_shot_worker_returns_failure_exit_code_for_failed_job(monkeypatch):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda **_kwargs: {"status": "failed", "error_code": "ENGINE_UNAVAILABLE"},
    )

    assert runner.main() == 1


@pytest.mark.parametrize("status", ["completed", "idle"])
def test_one_shot_worker_returns_success_for_completed_or_empty_queue(monkeypatch, status):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda **_kwargs: {"status": status},
    )

    assert runner.main() == 0


def test_polling_worker_backs_off_after_failed_job(monkeypatch):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(
        sys, "argv", ["holding-smart-document-ocr-worker", "--poll-seconds", "7"]
    )
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda **_kwargs: {"status": "failed", "error_code": "ENGINE_UNAVAILABLE"},
    )

    class StopPolling(Exception):
        pass

    def stop_after_backoff(seconds):
        assert seconds == 7
        raise StopPolling

    monkeypatch.setattr(runner.time, "sleep", stop_after_backoff)
    with pytest.raises(StopPolling):
        runner.main()


def test_worker_rejects_unexpected_result_status(monkeypatch):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda **_kwargs: {"status": "unknown"},
    )

    assert runner.main() == 2


def test_worker_context_authenticates_revocable_session_and_ignores_environment_email(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", "opaque-worker-session-token")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_USER_ID", "999999")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_EMAIL", "attacker@untrusted.invalid")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_ID", "ocr-worker-unit-test")
    authenticated = {
        "user_id": 42,
        "email": "ocr-worker@database.invalid",
        "token_hash": "a" * 64,
    }
    calls = []

    def authenticate(token):
        calls.append(token)
        return dict(authenticated)

    monkeypatch.setattr(runner, "authenticate_token", authenticate)
    company_id, worker_id, actor = runner._worker_context()

    assert company_id == "company-ocr-service"
    assert worker_id == "ocr-worker-unit-test"
    assert calls == ["opaque-worker-session-token"]
    assert actor == authenticated
    assert actor["user_id"] != 999999
    assert actor["email"] == "ocr-worker@database.invalid"


def test_worker_context_rejects_user_id_without_a_session_when_auth_is_required(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_USER_ID", "42")
    monkeypatch.delenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", raising=False)

    with pytest.raises(SystemExit, match="SESSION_TOKEN is required"):
        runner._worker_context()


def test_worker_context_rejects_invalid_or_revoked_session_token(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", "revoked-token")
    monkeypatch.setattr(runner, "authenticate_token", lambda _token: None)

    with pytest.raises(SystemExit, match="invalid, expired or revoked"):
        runner._worker_context()
