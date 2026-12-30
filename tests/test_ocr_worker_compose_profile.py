from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from scripts.validate_ocr_worker_runtime import validate_runtime

ROOT = Path(__file__).resolve().parents[1]


def _runtime_fixture(tmp_path: Path, *, overrides: dict[str, str] | None = None):
    proc_root = tmp_path / "proc"
    sys_root = tmp_path / "sys"
    tmp_path_effective = tmp_path / "effective-tmp"
    (proc_root / "self").mkdir(parents=True)
    (sys_root / "fs" / "cgroup").mkdir(parents=True)
    tmp_path_effective.mkdir()
    tmp_path_effective.chmod(0o1777)

    status = (
        "Name:\tpython\n"
        "Uid:\t10001\t10001\t10001\t10001\n"
        "NoNewPrivs:\t1\n"
        "CapEff:\t0000000000000000\n"
    )
    mountinfo = (
        "100 1 0:50 / / ro,relatime - overlay overlay rw,lowerdir=/lower\n"
        f"101 100 0:51 / {tmp_path_effective} rw,noexec,nosuid - tmpfs tmpfs rw,size=262144k,mode=1777\n"
    )
    cgroup = "0::/\n"
    settings = {
        "status": status,
        "mountinfo": mountinfo,
        "cgroup": cgroup,
        "pids.max": "64\n",
        "memory.max": str(1024 * 1024 * 1024) + "\n",
        "cpu.max": "100000 100000\n",
    }
    settings.update(overrides or {})
    (proc_root / "self" / "status").write_text(settings["status"], encoding="ascii")
    (proc_root / "self" / "mountinfo").write_text(settings["mountinfo"], encoding="utf-8")
    (proc_root / "self" / "cgroup").write_text(settings["cgroup"], encoding="ascii")
    for key in ("pids.max", "memory.max", "cpu.max"):
        (sys_root / "fs" / "cgroup" / key).write_text(settings[key], encoding="ascii")
    return proc_root, sys_root, tmp_path_effective


def test_ocr_worker_compose_profile_is_isolated_and_hardened():
    base = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    profile = yaml.safe_load((ROOT / "compose.ocr-worker.yaml").read_text(encoding="utf-8"))
    service = profile["services"]["document-ocr-worker"]

    assert "document-ocr" in service["profiles"]
    assert service["read_only"] is True
    assert "ALL" in service["cap_drop"]
    assert "no-new-privileges:true" in service["security_opt"]
    assert service["pids_limit"] == 64
    assert service["mem_limit"] == "${HOLDING_SMART_OCR_MEMORY_LIMIT:-1g}"
    assert service["cpus"] == "${HOLDING_SMART_OCR_CPU_LIMIT:-1.0}"
    assert service["init"] is True
    assert service["stop_grace_period"] == "30s"
    assert any(value.startswith("/tmp:rw,noexec,nosuid,size=256m,mode=1777") for value in service["tmpfs"])
    assert any(value.endswith(":ro") for value in service["volumes"])
    assert service["environment"]["HOLDING_SMART_DOCUMENT_WORKER_SESSION_TOKEN_FILE"] == "/run/secrets/ocr_worker_session_token"
    secret_mount = next(item for item in service["secrets"] if item["source"] == "ocr_worker_session_token")
    assert secret_mount["target"] == "ocr_worker_session_token"
    # File-backed Compose secrets are bind mounts; uid/gid/mode are ignored.
    assert not {"uid", "gid", "mode"}.intersection(secret_mount)
    assert service["environment"]["HOLDING_RLS_SECRET"] == "${HOLDING_RLS_SECRET:?Set a random HOLDING_RLS_SECRET}"
    assert service["environment"]["HOLDING_SMART_DOCUMENT_KEY"].startswith("${HOLDING_SMART_DOCUMENT_KEY:")
    assert "ports" not in service
    assert "holding_smart_documents" in base["volumes"]
    dockerfile = (ROOT / "Dockerfile.ocr-worker").read_text(encoding="utf-8")
    assert "tesseract-ocr-fas" in dockerfile
    assert "poppler-utils" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "PIP_NO_CACHE_DIR=1" in dockerfile
    assert "pip cache purge" not in dockerfile


@pytest.mark.skipif(os.name != "posix", reason="POSIX sticky-bit semantics are not available on Windows hosts")
def test_runtime_validator_accepts_effective_hardened_settings(tmp_path):
    proc_root, sys_root, effective_tmp = _runtime_fixture(tmp_path)
    report = validate_runtime(proc_root=proc_root, sys_root=sys_root, tmp_path=effective_tmp)
    assert report["passed"] is True, report
    assert report["effective_uid"] == 10001
    assert report["tmp_size_bytes"] == 256 * 1024 * 1024
    assert report["pids_limit"] == 64
    assert report["memory_limit_bytes"] == 1024 * 1024 * 1024
    assert report["cpu_limit"] == pytest.approx(1.0)


@pytest.mark.skipif(os.name != "posix", reason="POSIX sticky-bit semantics are not available on Windows hosts")
def test_runtime_validator_accepts_mountinfo_without_reported_tmpfs_mode_option(tmp_path):
    proc_root, sys_root, effective_tmp = _runtime_fixture(tmp_path)
    mountinfo_path = proc_root / "self" / "mountinfo"
    mountinfo = mountinfo_path.read_text(encoding="utf-8")
    assert ",mode=1777" in mountinfo
    mountinfo_path.write_text(mountinfo.replace(",mode=1777", ""), encoding="utf-8")

    report = validate_runtime(proc_root=proc_root, sys_root=sys_root, tmp_path=effective_tmp)

    assert report["passed"] is True, report
    assert report["tmp_mode_option"] is None
    assert report["tmp_directory_mode"] == "0o1777"
    assert report["tmp_mount_hardened"] is True

@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({"mountinfo": "100 1 0:50 / / ro,relatime - overlay overlay rw\n101 100 0:51 / / rw,noexec,nosuid - overlay overlay rw,size=256m,mode=1777\n"}, "tmp_mount_not_hardened_tmpfs"),
        ({"mountinfo": "100 1 0:50 / / ro,relatime - overlay overlay rw\n101 100 0:51 / / rw,noexec,nosuid - tmpfs tmpfs rw,size=512m,mode=1777\n"}, "tmp_mount_not_hardened_tmpfs"),
        ({"mountinfo": "100 1 0:50 / / ro,relatime - overlay overlay rw\n101 100 0:51 / / rw,noexec,nosuid - tmpfs tmpfs rw,size=256m,mode=1775\n"}, "tmp_mount_not_hardened_tmpfs"),
        ({"mountinfo": "100 1 0:50 / / ro,relatime - overlay overlay rw\n101 100 0:51 / / rw,nosuid - tmpfs tmpfs rw,size=256m,mode=1777\n"}, "tmp_mount_not_hardened_tmpfs"),
        ({"mountinfo": "100 1 0:50 / / rw,relatime - overlay overlay rw\n101 100 0:51 / / rw,noexec,nosuid - tmpfs tmpfs rw,size=256m,mode=1777\n"}, "root_filesystem_not_read_only"),
        ({"status": "Uid:\t10001 10002 10001 10001\nNoNewPrivs:\t1\nCapEff:\t0000000000000000\n"}, "effective_uid_mismatch"),
        ({"status": "Uid:\t10001 10001 10001 10001\nNoNewPrivs:\t0\nCapEff:\t0000000000000000\n"}, "no_new_privileges_not_enabled"),
        ({"status": "Uid:\t10001 10001 10001 10001\nNoNewPrivs:\t1\nCapEff:\t0000000000000001\n"}, "effective_capabilities_not_dropped"),
        ({"pids.max": "65\n"}, "pids_limit_missing_or_too_high"),
        ({"memory.max": str(2 * 1024 * 1024 * 1024) + "\n"}, "memory_limit_missing_or_too_high"),
        ({"cpu.max": "200000 100000\n"}, "cpu_limit_missing_or_too_high"),
    ],
)
def test_runtime_validator_rejects_weakened_effective_settings(tmp_path, override, error):
    proc_root, sys_root, effective_tmp = _runtime_fixture(tmp_path, overrides=override)
    report = validate_runtime(proc_root=proc_root, sys_root=sys_root, tmp_path=effective_tmp)
    assert report["passed"] is False
    assert error in report["errors"]


def test_runtime_validator_rejects_tmp_directory_without_sticky_world_writable_mode(tmp_path):
    proc_root, sys_root, effective_tmp = _runtime_fixture(tmp_path)
    effective_tmp.chmod(0o1775)
    report = validate_runtime(proc_root=proc_root, sys_root=sys_root, tmp_path=effective_tmp)
    assert report["passed"] is False
    assert "tmp_directory_mode_not_1777" in report["errors"]


def test_runtime_validator_rejects_tmp_directory_that_cannot_create_scratch_files(
    tmp_path, monkeypatch
):
    import scripts.validate_ocr_worker_runtime as runtime_validator

    proc_root, sys_root, effective_tmp = _runtime_fixture(tmp_path)

    def deny_tmp_file(*_args, **_kwargs):
        raise PermissionError("simulated read-only tmpfs")

    monkeypatch.setattr(runtime_validator.tempfile, "mkstemp", deny_tmp_file)
    report = validate_runtime(
        proc_root=proc_root, sys_root=sys_root, tmp_path=effective_tmp
    )
    assert report["passed"] is False
    assert report["tmp_writable"] is False
    assert "tmp_directory_not_writable" in report["errors"]
