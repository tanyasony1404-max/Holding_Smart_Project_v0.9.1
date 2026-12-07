import os
import sys

import pytest
from cryptography.exceptions import InvalidTag

from scripts.pg_maintenance import (
    MAGIC,
    _decrypt_file,
    _encrypt_file,
    _encryption_key,
    _pg_tool,
    restore_encrypted_backup,
)


def test_aes_gcm_backup_encryption_round_trips_and_hides_plaintext(tmp_path):
    key = os.urandom(32)
    original = tmp_path / "source.dump"
    encrypted = tmp_path / "backup.pgdump.enc"
    restored = tmp_path / "restored.dump"
    payload = (b"holding-smart-sensitive-database-backup-" * 50000)
    original.write_bytes(payload)

    _encrypt_file(original, encrypted, key)

    encrypted_bytes = encrypted.read_bytes()
    assert encrypted_bytes.startswith(MAGIC)
    assert payload not in encrypted_bytes
    if os.name != "nt":
        assert encrypted.stat().st_mode & 0o777 == 0o600

    _decrypt_file(encrypted, restored, key)
    assert restored.read_bytes() == payload


def test_aes_gcm_rejects_modified_backup_and_does_not_leave_plaintext(tmp_path):
    key = os.urandom(32)
    original = tmp_path / "source.dump"
    encrypted = tmp_path / "backup.pgdump.enc"
    restored = tmp_path / "restored.dump"
    original.write_bytes(b"integrity-protected-payload")
    _encrypt_file(original, encrypted, key)

    damaged = bytearray(encrypted.read_bytes())
    damaged[len(MAGIC) + 12 + 3] ^= 0x40
    encrypted.write_bytes(damaged)

    with pytest.raises(InvalidTag):
        _decrypt_file(encrypted, restored, key)
    assert not restored.exists()


def test_backup_key_must_be_a_32_byte_urlsafe_base64_value(monkeypatch):
    monkeypatch.setenv("HOLDING_BACKUP_ENCRYPTION_KEY", "not-a-valid-32-byte-key")
    with pytest.raises(ValueError):
        _encryption_key()


def test_restore_requires_explicit_overwrite_confirmation(tmp_path):
    with pytest.raises(ValueError, match="confirm-overwrite"):
        restore_encrypted_backup(
            tmp_path / "missing.pgdump.enc",
            "postgresql://postgres:secret@localhost:5432/holding_smart",
            tmp_path / "safety.pgdump.enc",
            confirm_overwrite=False,
        )


def test_pg_tool_uses_configured_binary(monkeypatch):
    monkeypatch.setenv("HOLDING_PG_RESTORE_BIN", sys.executable)
    assert _pg_tool("pg_restore") == sys.executable
