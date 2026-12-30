"""Fail-closed host preflight for a file-backed Docker Compose OCR secret.

Docker Compose bind-mounts file-backed secrets. Validate the host file before
starting Compose so UID/GID/mode mistakes fail with a precise diagnostic.
The secret value is never printed or included in the JSON report.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

MAX_SECRET_BYTES = 4096
EXPECTED_UID = 10001
EXPECTED_GID = 10001


class SecretValidationError(ValueError):
    """A stable, non-secret-bearing validation failure."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _check_path_components(path: Path) -> None:
    if not path.is_absolute():
        raise SecretValidationError("path_not_absolute")
    if ".." in path.parts:
        raise SecretValidationError("path_parent_traversal")

    current = Path(path.anchor)
    for component in path.parts[1:]:
        current = current / component
        try:
            info = os.lstat(current)
        except OSError as exc:
            raise SecretValidationError("path_component_unavailable") from exc
        if stat.S_ISLNK(info.st_mode):
            raise SecretValidationError("path_contains_symlink")
        if current != path and not stat.S_ISDIR(info.st_mode):
            raise SecretValidationError("path_parent_not_directory")

    try:
        parent_info = os.lstat(path.parent)
    except OSError as exc:
        raise SecretValidationError("parent_directory_unavailable") from exc
    if not stat.S_ISDIR(parent_info.st_mode):
        raise SecretValidationError("parent_not_directory")
    if stat.S_IMODE(parent_info.st_mode) & 0o022:
        raise SecretValidationError("parent_directory_group_or_world_writable")


def validate_secret_file(
    path: Path,
    *,
    expected_uid: int = EXPECTED_UID,
    expected_gid: int = EXPECTED_GID,
    max_bytes: int = MAX_SECRET_BYTES,
) -> dict[str, Any]:
    """Validate file identity, permissions and contents without disclosing it."""
    if os.name != "posix":
        raise SecretValidationError("posix_host_required")
    _check_path_components(path)

    # Inspect before opening so a mode-0000 file is reported as an unsafe
    # mode even when the current user cannot open it.
    try:
        path_info = os.lstat(path)
    except OSError as exc:
        raise SecretValidationError("secret_open_failed") from exc
    if not stat.S_ISREG(path_info.st_mode):
        raise SecretValidationError("secret_not_regular_file")
    if path_info.st_uid != expected_uid:
        raise SecretValidationError("secret_uid_mismatch")
    if path_info.st_gid != expected_gid:
        raise SecretValidationError("secret_gid_mismatch")
    if stat.S_IMODE(path_info.st_mode) != 0o400:
        raise SecretValidationError("secret_mode_not_0400")
    if path_info.st_size < 1 or path_info.st_size > max_bytes:
        raise SecretValidationError("secret_size_out_of_range")

    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(str(path), flags)
    except OSError as exc:
        raise SecretValidationError("secret_open_failed") from exc

    try:
        before = os.fstat(descriptor)
        if (before.st_dev, before.st_ino) != (path_info.st_dev, path_info.st_ino):
            raise SecretValidationError("secret_changed_during_open")
        if not stat.S_ISREG(before.st_mode):
            raise SecretValidationError("secret_not_regular_file")
        if before.st_uid != expected_uid:
            raise SecretValidationError("secret_uid_mismatch")
        if before.st_gid != expected_gid:
            raise SecretValidationError("secret_gid_mismatch")
        if stat.S_IMODE(before.st_mode) != 0o400:
            raise SecretValidationError("secret_mode_not_0400")
        if before.st_size < 1 or before.st_size > max_bytes:
            raise SecretValidationError("secret_size_out_of_range")

        chunks = bytearray()
        while len(chunks) <= max_bytes:
            block = os.read(descriptor, min(1024, max_bytes + 1 - len(chunks)))
            if not block:
                break
            chunks.extend(block)
        if len(chunks) > max_bytes:
            raise SecretValidationError("secret_size_out_of_range")
        if len(chunks) != before.st_size:
            raise SecretValidationError("secret_changed_during_read")

        after = os.fstat(descriptor)
        stable_before = (
            before.st_dev, before.st_ino, before.st_size, before.st_uid,
            before.st_gid, stat.S_IMODE(before.st_mode), before.st_mtime_ns,
            before.st_ctime_ns,
        )
        stable_after = (
            after.st_dev, after.st_ino, after.st_size, after.st_uid,
            after.st_gid, stat.S_IMODE(after.st_mode), after.st_mtime_ns,
            after.st_ctime_ns,
        )
        if stable_before != stable_after:
            raise SecretValidationError("secret_changed_during_read")

        try:
            token = bytes(chunks).decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise SecretValidationError("secret_not_utf8") from exc
        if not token or any(character.isspace() for character in token):
            raise SecretValidationError("secret_empty_or_contains_whitespace")
        if re.search(r"[\x00-\x1f\x7f]", token):
            raise SecretValidationError("secret_contains_control_character")

        return {
            "passed": True,
            "path": str(path),
            "uid": after.st_uid,
            "gid": after.st_gid,
            "mode": format(stat.S_IMODE(after.st_mode), "04o"),
            "size_bytes": len(chunks),
        }
    finally:
        os.close(descriptor)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="Absolute host path to the secret file")
    parser.add_argument("--expected-uid", type=int, default=EXPECTED_UID)
    parser.add_argument("--expected-gid", type=int, default=EXPECTED_GID)
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    args = parser.parse_args(argv)

    try:
        report = validate_secret_file(
            Path(args.path), expected_uid=args.expected_uid, expected_gid=args.expected_gid
        )
    except SecretValidationError as exc:
        report = {"passed": False, "error": exc.code, "path": args.path}
        if args.json:
            print(json.dumps(report, sort_keys=True))
        else:
            print(f"OCR worker secret preflight failed: {exc.code}", file=sys.stderr)
        return 1
    except OSError as exc:
        report = {"passed": False, "error": "secret_io_error", "path": args.path}
        if args.json:
            print(json.dumps(report, sort_keys=True))
        else:
            print("OCR worker secret preflight failed: secret_io_error", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(
            "OCR worker secret preflight passed: "
            f"uid={report['uid']} gid={report['gid']} mode={report['mode']} "
            f"size={report['size_bytes']} bytes"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
