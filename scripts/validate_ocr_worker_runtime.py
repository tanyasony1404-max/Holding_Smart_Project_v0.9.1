"""Fail-closed validation of the effective hardened OCR container runtime.

This script is intended to execute *inside* the OCR worker container. It checks
kernel/runtime state rather than merely trusting the Compose YAML declaration.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Any

EXPECTED_UID = 10001
MAX_TMP_BYTES = 256 * 1024 * 1024
MAX_PIDS = 64
MAX_MEMORY_BYTES = 1024 * 1024 * 1024
MAX_CPU_COUNT = 1.0

_SIZE_RE = re.compile(r"^(\d+)([kmgt]?i?b?)?$", re.IGNORECASE)


def _unescape_mount_path(value: str) -> str:
    return (value.replace(r"\040", " ")
                 .replace(r"\011", "\t")
                 .replace(r"\012", "\n")
                 .replace(r"\134", "\\"))


def _parse_size(value: str) -> int | None:
    match = _SIZE_RE.fullmatch(value.strip())
    if not match:
        return None
    amount = int(match.group(1))
    unit = (match.group(2) or "").lower()
    factors = {
        "": 1, "b": 1, "k": 1024, "kb": 1024, "ki": 1024, "kib": 1024,
        "m": 1024**2, "mb": 1024**2, "mi": 1024**2, "mib": 1024**2,
        "g": 1024**3, "gb": 1024**3, "gi": 1024**3, "gib": 1024**3,
        "t": 1024**4, "tb": 1024**4, "ti": 1024**4, "tib": 1024**4,
    }
    factor = factors.get(unit)
    return amount * factor if factor else None


def _parse_mountinfo(text: str) -> list[dict[str, Any]]:
    mounts: list[dict[str, Any]] = []
    for raw_line in text.splitlines():
        if " - " not in raw_line:
            continue
        left, right = raw_line.split(" - ", 1)
        before = left.split()
        after = right.split()
        if len(before) < 6 or len(after) < 3:
            continue
        mounts.append({
            "mount_point": _unescape_mount_path(before[4]),
            "mount_options": set(before[5].split(",")),
            "filesystem": after[0],
            "super_options": set(after[2].split(",")),
        })
    return mounts


def _read_cgroup_file(cgroup_root: Path, relative_path: str, proc_root: Path) -> str | None:
    candidates = [cgroup_root / relative_path]
    try:
        cgroup_text = (proc_root / "self" / "cgroup").read_text(encoding="utf-8")
    except OSError:
        cgroup_text = ""
    for line in cgroup_text.splitlines():
        if line.startswith("0::"):
            group = line[3:].lstrip("/")
            if group:
                candidates.insert(0, cgroup_root / group / relative_path)
            break
    for path in candidates:
        try:
            return path.read_text(encoding="ascii").strip()
        except OSError:
            continue
    return None


def validate_runtime(
    *,
    proc_root: Path = Path("/proc"),
    sys_root: Path = Path("/sys"),
    tmp_path: Path = Path("/tmp"),
    expected_uid: int = EXPECTED_UID,
    max_tmp_bytes: int = MAX_TMP_BYTES,
    max_pids: int = MAX_PIDS,
    max_memory_bytes: int = MAX_MEMORY_BYTES,
    max_cpu_count: float = MAX_CPU_COUNT,
) -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    try:
        status = (proc_root / "self" / "status").read_text(encoding="ascii")
    except OSError as exc:
        status = ""
        errors.append(f"cannot_read_proc_status:{type(exc).__name__}")
    status_values: dict[str, str] = {}
    for line in status.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            status_values[key.strip()] = value.strip()

    try:
        uid_values = [int(value) for value in status_values.get("Uid", "").split()]
    except ValueError:
        uid_values = []
    effective_uid = uid_values[1] if len(uid_values) >= 2 else None
    checks["effective_uid"] = effective_uid
    if effective_uid != expected_uid:
        errors.append("effective_uid_mismatch")

    no_new_privs = status_values.get("NoNewPrivs")
    checks["no_new_privs"] = no_new_privs
    if no_new_privs != "1":
        errors.append("no_new_privileges_not_enabled")

    cap_eff = status_values.get("CapEff", "").lower()
    checks["cap_eff"] = cap_eff
    if not cap_eff or not re.fullmatch(r"0+", cap_eff):
        errors.append("effective_capabilities_not_dropped")

    try:
        mountinfo = (proc_root / "self" / "mountinfo").read_text(encoding="utf-8")
    except OSError as exc:
        mountinfo = ""
        errors.append(f"cannot_read_mountinfo:{type(exc).__name__}")
    mounts = _parse_mountinfo(mountinfo)
    root_mounts = [item for item in mounts if item["mount_point"] == "/"]
    tmp_mounts = [item for item in mounts if item["mount_point"] == str(tmp_path)]
    if len(root_mounts) != 1 or "ro" not in root_mounts[0]["mount_options"]:
        errors.append("root_filesystem_not_read_only")
    checks["root_read_only"] = len(root_mounts) == 1 and "ro" in root_mounts[0]["mount_options"]

    tmp_size: int | None = None
    tmp_mode_option: str | None = None
    tmp_ok = len(tmp_mounts) == 1 and tmp_mounts[0]["filesystem"] == "tmpfs"
    if tmp_ok:
        tmp_options = tmp_mounts[0]["mount_options"] | tmp_mounts[0]["super_options"]
        tmp_ok = {"rw", "noexec", "nosuid"}.issubset(tmp_options)
        size_options = [option.split("=", 1)[1] for option in tmp_options
                        if option.startswith("size=") and "=" in option]
        if len(size_options) != 1:
            tmp_ok = False
        else:
            tmp_size = _parse_size(size_options[0])
            if tmp_size is None or tmp_size > max_tmp_bytes:
                tmp_ok = False
        # Linux does not consistently expose tmpfs "mode=" in mountinfo.
        # When present, validate it; stat() below remains the mandatory
        # authoritative check of the effective directory mode.
        mode_options = [option.split("=", 1)[1] for option in tmp_options
                        if option.startswith("mode=") and "=" in option]
        if len(mode_options) > 1:
            tmp_ok = False
        elif mode_options:
            tmp_mode_option = mode_options[0]
            try:
                if int(tmp_mode_option, 8) != 0o1777:
                    tmp_ok = False
            except ValueError:
                tmp_ok = False
    try:
        actual_mode = stat.S_IMODE(tmp_path.stat().st_mode)
    except OSError:
        actual_mode = None
    checks["tmp_filesystem"] = tmp_mounts[0]["filesystem"] if len(tmp_mounts) == 1 else None
    checks["tmp_size_bytes"] = tmp_size
    checks["tmp_mode_option"] = tmp_mode_option
    checks["tmp_directory_mode"] = oct(actual_mode) if actual_mode is not None else None
    checks["tmp_mount_hardened"] = tmp_ok and actual_mode == 0o1777
    if not tmp_ok:
        errors.append("tmp_mount_not_hardened_tmpfs")
    if actual_mode != 0o1777:
        errors.append("tmp_directory_mode_not_1777")

    # Mount flags alone do not prove that the effective container user can
    # create scratch files. Probe the actual path and always remove the probe.
    probe_fd: int | None = None
    probe_name: str | None = None
    tmp_writable = False
    try:
        probe_fd, probe_name = tempfile.mkstemp(
            prefix=".holding-smart-ocr-runtime-", dir=str(tmp_path)
        )
        probe = b"runtime-probe"
        tmp_writable = os.write(probe_fd, probe) == len(probe)
    except OSError:
        tmp_writable = False
    finally:
        if probe_fd is not None:
            try:
                os.close(probe_fd)
            except OSError:
                pass
        if probe_name is not None:
            try:
                os.unlink(probe_name)
            except OSError:
                tmp_writable = False
    checks["tmp_writable"] = tmp_writable
    if not tmp_writable:
        errors.append("tmp_directory_not_writable")

    cgroup_root = sys_root / "fs" / "cgroup"
    pids_text = _read_cgroup_file(cgroup_root, "pids.max", proc_root)
    memory_text = _read_cgroup_file(cgroup_root, "memory.max", proc_root)
    cpu_text = _read_cgroup_file(cgroup_root, "cpu.max", proc_root)

    try:
        pids_limit = int(pids_text) if pids_text not in (None, "max") else None
    except ValueError:
        pids_limit = None
    checks["pids_limit"] = pids_limit
    if pids_limit is None or pids_limit > max_pids:
        errors.append("pids_limit_missing_or_too_high")

    try:
        memory_limit = int(memory_text) if memory_text not in (None, "max") else None
    except ValueError:
        memory_limit = None
    checks["memory_limit_bytes"] = memory_limit
    if memory_limit is None or memory_limit > max_memory_bytes:
        errors.append("memory_limit_missing_or_too_high")

    cpu_count: float | None = None
    if cpu_text:
        parts = cpu_text.split()
        if len(parts) == 2:
            try:
                quota = int(parts[0])
                period = int(parts[1])
                if quota > 0 and period > 0:
                    cpu_count = quota / period
            except ValueError:
                pass
    checks["cpu_limit"] = cpu_count
    if cpu_count is None or cpu_count > max_cpu_count:
        errors.append("cpu_limit_missing_or_too_high")

    checks["passed"] = not errors
    checks["errors"] = errors
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the runtime report as JSON")
    args = parser.parse_args()
    report = validate_runtime()
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for key in ("effective_uid", "no_new_privs", "cap_eff", "root_read_only",
                    "tmp_filesystem", "tmp_size_bytes", "tmp_directory_mode", "tmp_writable",
                    "pids_limit", "memory_limit_bytes", "cpu_limit"):
            print(f"{key}: {report.get(key)}")
        print("runtime security validation:", "PASS" if report["passed"] else "FAIL")
        for error in report["errors"]:
            print(" -", error)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
