from __future__ import annotations

import os
import sys
from pathlib import Path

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


def test_worker_context_reads_session_token_from_absolute_regular_secret_file(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.delenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", raising=False)
    secret = tmp_path / "ocr-token"
    secret.write_text("opaque-file-session-token", encoding="utf-8")
    secret.chmod(0o400)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE", str(secret))
    calls = []
    actor = {"user_id": 42, "email": "ocr-worker@example.invalid", "token_hash": "a" * 64}
    monkeypatch.setattr(runner, "authenticate_token", lambda token: calls.append(token) or actor)

    company, worker_id, resolved = runner._worker_context()
    assert company == "company-ocr-service"
    assert resolved == actor
    assert calls == ["opaque-file-session-token"]


@pytest.mark.parametrize("case", ["relative", "oversized", "whitespace", "symlink", "not_regular", "permissive_mode", "fifo"])
def test_worker_context_rejects_unsafe_session_token_files(monkeypatch, tmp_path, case):
    if os.name == "nt" and case == "permissive_mode":
        pytest.skip("POSIX permission bits are not meaningful on Windows hosts")
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.delenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", raising=False)
    secret = tmp_path / "token"
    if case == "relative":
        configured = "relative-token-file"
    elif case == "oversized":
        secret.write_text("x" * 4097, encoding="utf-8")
        configured = str(secret)
    elif case == "whitespace":
        secret.write_text("token with whitespace", encoding="utf-8")
        configured = str(secret)
    elif case == "symlink":
        target = tmp_path / "target"
        target.write_text("opaque-token", encoding="utf-8")
        target.chmod(0o400)
        secret.symlink_to(target)
        configured = str(secret)
    elif case == "permissive_mode":
        secret.write_text("opaque-token", encoding="utf-8")
        secret.chmod(0o440)
        configured = str(secret)
    elif case == "fifo":
        if not hasattr(os, "mkfifo") or os.name == "nt":
            pytest.skip("FIFO special files are not supported on this platform")
        os.mkfifo(secret)
        configured = str(secret)
    else:
        secret.mkdir()
        configured = str(secret)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE", configured)
    with pytest.raises(SystemExit):
        runner._worker_context()


def test_worker_context_rejects_session_file_not_owned_by_worker_user(monkeypatch, tmp_path):
    if os.name == "nt" or not hasattr(os, "geteuid"):
        pytest.skip("POSIX effective-UID ownership check")
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    monkeypatch.delenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", raising=False)
    secret = tmp_path / "token-owner-mismatch"
    secret.write_text("opaque-token", encoding="utf-8")
    secret.chmod(0o400)
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE", str(secret))
    actual_owner = secret.stat().st_uid
    monkeypatch.setattr(runner.os, "geteuid", lambda: actual_owner + 1)
    with pytest.raises(SystemExit, match="owned by the worker user"):
        runner._worker_context()


def test_worker_context_rejects_both_direct_and_file_session_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv("HOLDING_SMART_ENV", "development")
    monkeypatch.setenv("HOLDING_SMART_AUTH_REQUIRED", "true")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_COMPANY_ID", "company-ocr-service")
    secret = tmp_path / "token"
    secret.write_text("opaque-file-token", encoding="utf-8")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN", "opaque-direct-token")
    monkeypatch.setenv("HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE", str(secret))
    with pytest.raises(SystemExit, match="not both"):
        runner._worker_context()


@pytest.mark.parametrize(("status", "expected"), [("auth_lost", 3), ("stale", 4), ("access_denied", 5)])
def test_worker_terminal_security_statuses_return_distinct_exit_codes(monkeypatch, status, expected):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(runner, "run_one_document_extraction_job", lambda **_kwargs: {"status": status})
    assert runner.main() == expected


def test_main_maps_invalid_startup_session_to_auth_lost_exit_code(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "_worker_context",
        lambda: (_ for _ in ()).throw(SystemExit("SESSION_TOKEN is invalid, expired or revoked.")),
    )
    assert runner.main() == 3


def test_stale_lease_returns_distinct_code_in_one_shot_mode(monkeypatch):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["holding-smart-document-ocr-worker", "--once"])
    monkeypatch.setattr(
        runner, "run_one_document_extraction_job", lambda **_kwargs: {"status": "stale"}
    )
    assert runner.main() == 4


def test_polling_worker_backs_off_and_retries_after_stale_lease(monkeypatch):
    _configure_worker_context(monkeypatch)
    monkeypatch.setattr(
        sys, "argv", ["holding-smart-document-ocr-worker", "--poll-seconds", "9"]
    )
    calls = []

    class StopAfterRetry(Exception):
        pass

    def run_job(**_kwargs):
        calls.append("run")
        if len(calls) == 1:
            return {"status": "stale"}
        if len(calls) == 2:
            return {"status": "completed"}
        raise StopAfterRetry

    monkeypatch.setattr(runner, "run_one_document_extraction_job", run_job)
    pauses = []
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: pauses.append(seconds))
    with pytest.raises(StopAfterRetry):
        runner.main()
    assert calls == ["run", "run", "run"]
    assert pauses == [9]
