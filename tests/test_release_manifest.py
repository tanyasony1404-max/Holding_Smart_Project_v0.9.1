from pathlib import Path

from scripts.release_manifest import create_manifest, verify_manifest


def test_manifest_create_and_verify_tracks_source_files(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("print('safe')\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Release\n", encoding="utf-8")
    (tmp_path / ".env").write_text("password=do-not-hash\n", encoding="utf-8")
    (tmp_path / ".env.production").write_text("secret=do-not-hash\n", encoding="utf-8")
    (tmp_path / "service.key").write_text("private-key-material\n", encoding="utf-8")
    package_metadata = tmp_path / "holding_smart_project.egg-info"
    package_metadata.mkdir()
    (package_metadata / "PKG-INFO").write_text("generated build metadata\n", encoding="utf-8")

    manifest = create_manifest(tmp_path)
    assert manifest.name == "MANIFEST.sha256"
    count, errors = verify_manifest(tmp_path)
    assert count == 2
    assert errors == []
    manifest_text = manifest.read_text(encoding="utf-8")
    assert ".env" not in manifest_text
    assert ".env.production" not in manifest_text
    assert "service.key" not in manifest_text
    assert "holding_smart_project.egg-info" not in manifest_text


def test_manifest_detects_tampering_and_unlisted_files(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("original\n", encoding="utf-8")
    create_manifest(tmp_path)

    source.write_text("altered\n", encoding="utf-8")
    count, errors = verify_manifest(tmp_path)
    assert count == 1
    assert any("SHA-256 mismatch source.txt" in item for item in errors)

    (tmp_path / "unlisted.txt").write_text("extra\n", encoding="utf-8")
    _, errors = verify_manifest(tmp_path)
    assert any("manifest missing file: unlisted.txt" in item for item in errors)


def test_manifest_rejects_unsafe_paths(tmp_path):
    manifest = tmp_path / "MANIFEST.sha256"
    manifest.write_text("0" * 64 + "  ../outside.txt\n", encoding="utf-8")
    count, errors = verify_manifest(tmp_path)
    assert count == 0
    assert any("unsafe path" in item for item in errors)


def test_manifest_output_path_cannot_escape_release_root(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="inside the release root"):
        create_manifest(tmp_path, "../MANIFEST.sha256")

    with pytest.raises(ValueError, match="inside the release root"):
        verify_manifest(tmp_path, "../MANIFEST.sha256")


def test_manifest_excludes_sqlite_databases_and_journal_wal_shm_sidecars(tmp_path):
    (tmp_path / "README.md").write_text("safe source\\n", encoding="utf-8")
    for name in (
        "holding.sqlite", "holding.sqlite3", "holding.db",
        "holding.sqlite3-journal", "holding.sqlite3-wal", "holding.sqlite3-shm",
        "cache.db-journal", "cache.db-wal", "cache.db-shm",
    ):
        (tmp_path / name).write_bytes(b"database sidecar data must not enter a source archive")
    create_manifest(tmp_path)
    count, errors = verify_manifest(tmp_path)
    assert count == 1
    assert errors == []
    manifest_text = (tmp_path / "MANIFEST.sha256").read_text(encoding="utf-8")
    assert "README.md" in manifest_text
    assert "sqlite" not in manifest_text.lower()
    assert "-journal" not in manifest_text.lower()
    assert "-wal" not in manifest_text.lower()
    assert "-shm" not in manifest_text.lower()


def test_windows_portable_guide_uses_run_metadata_not_stale_build_ids():
    guide = Path("docs/README_WINDOWS_PORTABLE.md").read_text(encoding="utf-8")
    assert "a9420496e70f7b6d47c3622cef45ea53e47430d7" not in guide
    assert "52943976042" not in guide
    assert "exact GitHub Actions run" in guide
    assert "never mix artifacts from different runs or commits" in guide
    assert "SHA256SUMS.txt" in guide
