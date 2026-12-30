from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from scripts.validate_ocr_worker_secret import (
    SecretValidationError,
    validate_secret_file,
)

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX file ownership and mode checks")


def _make_secret(path: Path, content: bytes = b"opaque-session-token") -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(0o400)
    info = path.stat()
    return info.st_uid, info.st_gid


def test_host_secret_preflight_accepts_expected_owner_group_mode_and_token(tmp_path):
    secret = tmp_path / "secrets" / "ocr-token"
    uid, gid = _make_secret(secret)
    report = validate_secret_file(secret, expected_uid=uid, expected_gid=gid)
    assert report == {
        "passed": True,
        "path": str(secret),
        "uid": uid,
        "gid": gid,
        "mode": "0400",
        "size_bytes": len(b"opaque-session-token"),
    }


@pytest.mark.parametrize(
    ("content", "mode", "code"),
    [
        (b"", 0o400, "secret_size_out_of_range"),
        (b"x" * 4097, 0o400, "secret_size_out_of_range"),
        (b"token with whitespace", 0o400, "secret_empty_or_contains_whitespace"),
        (b"token\xff", 0o400, "secret_not_utf8"),
        (b"token\x00", 0o400, "secret_contains_control_character"),
        (b"opaque-token", 0o440, "secret_mode_not_0400"),
        (b"opaque-token", 0o000, "secret_mode_not_0400"),
    ],
)
def test_host_secret_preflight_rejects_unsafe_content_or_mode(tmp_path, content, mode, code):
    secret = tmp_path / "ocr-token"
    uid, gid = _make_secret(secret, content)
    secret.chmod(mode)
    with pytest.raises(SecretValidationError) as error:
        validate_secret_file(secret, expected_uid=uid, expected_gid=gid)
    assert error.value.code == code


def test_host_secret_preflight_rejects_wrong_uid_and_gid(tmp_path):
    secret = tmp_path / "ocr-token"
    uid, gid = _make_secret(secret)
    with pytest.raises(SecretValidationError, match="secret_uid_mismatch"):
        validate_secret_file(secret, expected_uid=uid + 1, expected_gid=gid)
    with pytest.raises(SecretValidationError, match="secret_gid_mismatch"):
        validate_secret_file(secret, expected_uid=uid, expected_gid=gid + 1)


def test_host_secret_preflight_rejects_final_symlink(tmp_path):
    target = tmp_path / "target"
    uid, gid = _make_secret(target)
    secret = tmp_path / "ocr-token"
    secret.symlink_to(target)
    with pytest.raises(SecretValidationError):
        validate_secret_file(secret, expected_uid=uid, expected_gid=gid)


def test_host_secret_preflight_rejects_symlink_parent(tmp_path):
    real_dir = tmp_path / "real-secrets"
    real_dir.mkdir()
    real_dir.chmod(0o700)
    secret = real_dir / "ocr-token"
    uid, gid = _make_secret(secret)
    alias = tmp_path / "alias"
    alias.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(SecretValidationError, match="path_contains_symlink"):
        validate_secret_file(alias / "ocr-token", expected_uid=uid, expected_gid=gid)


def test_host_secret_preflight_rejects_group_or_world_writable_parent(tmp_path):
    parent = tmp_path / "shared"
    parent.mkdir()
    parent.chmod(0o777)
    secret = parent / "ocr-token"
    uid, gid = _make_secret(secret)
    with pytest.raises(SecretValidationError, match="parent_directory_group_or_world_writable"):
        validate_secret_file(secret, expected_uid=uid, expected_gid=gid)


def test_host_secret_preflight_rejects_fifo_without_blocking(tmp_path):
    secret = tmp_path / "ocr-token-fifo"
    os.mkfifo(secret, 0o600)
    with pytest.raises(SecretValidationError):
        validate_secret_file(secret, expected_uid=os.geteuid(), expected_gid=os.getegid())


def test_host_secret_preflight_rejects_relative_path(tmp_path):
    with pytest.raises(SecretValidationError, match="path_not_absolute"):
        validate_secret_file(Path("relative-token"), expected_uid=os.geteuid(), expected_gid=os.getegid())
