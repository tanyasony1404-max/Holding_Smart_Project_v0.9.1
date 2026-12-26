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


def test_worker_context_does_not_accept_environment_email_for_audit_identity(monkeypatch):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "false")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_USER_ID", "42")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_EMAIL", "attacker@untrusted.invalid")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_ID", "ocr-worker-unit-test")

    company_id, worker_id, actor = runner._worker_context()
    assert company_id == "company-ocr-service"
    assert worker_id == "ocr-worker-unit-test"
    assert actor == {"user_id": 42}
