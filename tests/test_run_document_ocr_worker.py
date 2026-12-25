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


@pytest.mark.parametrize("status", ["completed", "idle", "stale"])
def test_one_shot_worker_returns_success_for_completed_or_empty_queue(monkeypatch, status):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda **_kwargs: {"status": status},
    )

    assert runner.main() == 0


@pytest.mark.parametrize("status", ["failed", "stale"])
def test_polling_worker_backs_off_after_failed_or_stale_job(monkeypatch, status):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(
        sys, "argv", ["holding-smart-document-ocr-worker", "--poll-seconds", "7"]
    )
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job",
        lambda status=status, **_kwargs: {"status": status, "error_code": "ENGINE_UNAVAILABLE"},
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
