"""Encrypted PostgreSQL backup and guarded restore utilities.

Backups use AES-256-GCM. Restore validates the archive and creates an encrypted
pre-restore backup of the target database before applying any destructive change.
The database connection URL and encryption key are read from the environment,
never command-line arguments.
"""
from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"HOLDING_PG_BACKUP_V1\n"
NONCE_BYTES = 12
TAG_BYTES = 16
CHUNK_BYTES = 1024 * 1024


def _set_private_permissions(path: Path) -> None:
    # POSIX mode bits are enforced by chmod. Windows uses inherited NTFS ACLs;
    # os.chmod cannot express a private owner-only ACL there.
    if os.name != "nt":
        os.chmod(path, 0o600)


def _encryption_key(value: str | None = None) -> bytes:
    value = value if value is not None else os.getenv("HOLDING_BACKUP_ENCRYPTION_KEY", "")
    value = value.strip()
    if not value:
        raise RuntimeError("HOLDING_BACKUP_ENCRYPTION_KEY is required.")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * ((4 - len(value) % 4) % 4))
    except Exception as exc:
        raise ValueError("Backup encryption key must be URL-safe base64.") from exc
    if len(raw) != 32:
        raise ValueError("Backup encryption key must decode to exactly 32 bytes.")
    return raw


def _connection_options(database_url: str) -> tuple[list[str], dict[str, str]]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise ValueError("A valid PostgreSQL connection URL is required.")
    database = unquote(parsed.path.lstrip("/"))
    if not database:
        raise ValueError("The PostgreSQL URL must include a database name.")

    arguments = [
        "--host", parsed.hostname,
        "--port", str(parsed.port or 5432),
        "--username", unquote(parsed.username or "postgres"),
        "--dbname", database,
        "--no-password",
    ]
    environment = os.environ.copy()
    if parsed.password is not None:
        environment["PGPASSWORD"] = unquote(parsed.password)

    query = parse_qs(parsed.query)
    libpq_environment = {
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
        "connect_timeout": "PGCONNECT_TIMEOUT",
        "application_name": "PGAPPNAME",
    }
    for parameter, variable in libpq_environment.items():
        values = query.get(parameter)
        if values:
            environment[variable] = values[-1]
    return arguments, environment


def _run(arguments: list[str], environment: dict[str, str], tool: str) -> None:
    try:
        result = subprocess.run(
            arguments,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"{tool} is not installed. Use the PostgreSQL 16 maintenance container."
        ) from exc
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace")[-4000:].strip()
        raise RuntimeError(f"{tool} failed with exit code {result.returncode}: {message}")

def _pg_tool(name: str) -> str:
    environment_name = f"HOLDING_{name.upper()}_BIN"
    configured = os.getenv(environment_name, "").strip()
    if configured:
        path = Path(configured)
        if not path.is_file() or not os.access(path, os.X_OK):
            raise RuntimeError(f"{environment_name} does not point to an executable file: {path}")
        return str(path)
    executable = shutil.which(name)
    if not executable:
        raise RuntimeError(f"{name} is not installed. Use the PostgreSQL 16 maintenance container.")
    return executable


def _verify_archive(path: Path) -> None:
    executable = _pg_tool("pg_restore")
    _run([executable, "--list", str(path)], os.environ.copy(), "pg_restore --list")


def _encrypt_file(source: Path, destination: Path, key: bytes) -> None:
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite backup: {destination}")

    nonce = os.urandom(NONCE_BYTES)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(MAGIC)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    temporary = Path(temporary_name)
    _set_private_permissions(temporary)
    try:
        with os.fdopen(fd, "wb") as target, source.open("rb") as original:
            target.write(MAGIC)
            target.write(nonce)
            while chunk := original.read(CHUNK_BYTES):
                target.write(encryptor.update(chunk))
            target.write(encryptor.finalize())
            target.write(encryptor.tag)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, destination)
        _set_private_permissions(destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def _decrypt_file(source: Path, destination: Path, key: bytes) -> None:
    source = source.resolve()
    destination = destination.resolve()
    size = source.stat().st_size
    minimum = len(MAGIC) + NONCE_BYTES + TAG_BYTES
    if size < minimum:
        raise ValueError("Encrypted backup is incomplete.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    fd: int | None = None
    try:
        with source.open("rb") as encrypted:
            if encrypted.read(len(MAGIC)) != MAGIC:
                raise ValueError("Unsupported backup format.")
            nonce = encrypted.read(NONCE_BYTES)
            encrypted.seek(-TAG_BYTES, os.SEEK_END)
            ciphertext_end = encrypted.tell()
            tag = encrypted.read(TAG_BYTES)
            encrypted.seek(len(MAGIC) + NONCE_BYTES)

            fd, temporary_name = tempfile.mkstemp(
                prefix=f".{destination.name}.", suffix=".decrypt", dir=destination.parent
            )
            temporary = Path(temporary_name)
            _set_private_permissions(temporary)
            decryptor = Cipher(
                algorithms.AES(key), modes.GCM(nonce, tag)
            ).decryptor()
            decryptor.authenticate_additional_data(MAGIC)
            with os.fdopen(fd, "wb") as plain:
                fd = None
                remaining = ciphertext_end - encrypted.tell()
                while remaining:
                    chunk = encrypted.read(min(CHUNK_BYTES, remaining))
                    if not chunk:
                        raise ValueError("Encrypted backup ended unexpectedly.")
                    remaining -= len(chunk)
                    plain.write(decryptor.update(chunk))
                plain.write(decryptor.finalize())
                plain.flush()
                os.fsync(plain.fileno())

        os.replace(temporary, destination)
        _set_private_permissions(destination)
    except Exception:
        if fd is not None:
            os.close(fd)
        if temporary is not None and temporary.exists():
            temporary.unlink()
        raise

def create_encrypted_backup(
    database_url: str,
    destination: Path,
    key: bytes | None = None,
) -> Path:
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite backup: {destination}")
    if not database_url:
        raise RuntimeError("A PostgreSQL backup database URL is required.")
    secret = _encryption_key() if key is None else key
    if len(secret) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte encryption key.")

    pg_dump = _pg_tool("pg_dump")
    connection_args, environment = _connection_options(database_url)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="holding-pg-backup-") as directory:
        raw_dump = Path(directory) / "database.pgdump"
        with raw_dump.open("wb") as output:
            result = subprocess.run(
                [
                    pg_dump,
                    "--format=custom",
                    *connection_args,
                ],
                env=environment,
                stdout=output,
                stderr=subprocess.PIPE,
                check=False,
            )
        if result.returncode:
            message = result.stderr.decode("utf-8", errors="replace")[-4000:].strip()
            raise RuntimeError(f"pg_dump failed with exit code {result.returncode}: {message}")
        if not raw_dump.is_file() or raw_dump.stat().st_size == 0:
            raise RuntimeError("pg_dump returned an empty archive.")
        _verify_archive(raw_dump)
        _encrypt_file(raw_dump, destination, secret)
    return destination


def restore_encrypted_backup(
    source: Path,
    target_database_url: str,
    safety_backup: Path,
    *,
    confirm_overwrite: bool = False,
    key: bytes | None = None,
) -> tuple[Path, Path]:
    if not confirm_overwrite:
        raise ValueError("Restore requires explicit --confirm-overwrite.")
    if not target_database_url:
        raise RuntimeError("A target PostgreSQL database URL is required.")
    source = Path(source).resolve()
    safety_backup = Path(safety_backup).resolve()
    if source == safety_backup:
        raise ValueError("The source and pre-restore safety backup must differ.")
    if safety_backup.exists():
        raise FileExistsError(f"Refusing to overwrite safety backup: {safety_backup}")
    secret = _encryption_key() if key is None else key
    if len(secret) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte encryption key.")

    pg_restore = _pg_tool("pg_restore")
    connection_args, environment = _connection_options(target_database_url)

    with tempfile.TemporaryDirectory(prefix="holding-pg-restore-") as directory:
        plain_dump = Path(directory) / "database.pgdump"
        _decrypt_file(source, plain_dump, secret)
        _verify_archive(plain_dump)

        # A fresh encrypted copy of the destination is mandatory before overwrite.
        create_encrypted_backup(target_database_url, safety_backup, secret)

        _run(
            [
                pg_restore,
                "--clean",
                "--if-exists",
                "--exit-on-error",
                "--single-transaction",
                *connection_args,
                str(plain_dump),
            ],
            environment,
            "pg_restore",
        )
    return source, safety_backup


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    backup_parser = subparsers.add_parser("backup", help="Create an encrypted, verified PostgreSQL backup.")
    backup_parser.add_argument("--output", default=None)

    restore_parser = subparsers.add_parser("restore", help="Restore an encrypted backup after a safety backup.")
    restore_parser.add_argument("--source", required=True)
    restore_parser.add_argument("--safety-backup", required=True)
    restore_parser.add_argument("--confirm-overwrite", action="store_true")

    args = parser.parse_args()
    database_url = os.getenv("HOLDING_BACKUP_DATABASE_URL", "").strip()
    if not database_url:
        print("ERROR: HOLDING_BACKUP_DATABASE_URL is required.", file=sys.stderr)
        return 2

    try:
        if args.command == "backup":
            destination = Path(args.output) if args.output else Path("backups") / (
                "holding_smart_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".pgdump.enc"
            )
            result = create_encrypted_backup(database_url, destination)
            print(f"Encrypted PostgreSQL backup created and verified: {result}")
        else:
            _, safety = restore_encrypted_backup(
                Path(args.source),
                database_url,
                Path(args.safety_backup),
                confirm_overwrite=args.confirm_overwrite,
            )
            print(f"Restore completed. Pre-restore safety backup: {safety}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
