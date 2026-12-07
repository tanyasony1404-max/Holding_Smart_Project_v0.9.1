"""SQLite backup, restore and integrity-check helpers for the development database.

These utilities are not a substitute for production-grade PostgreSQL backup,
retention, encryption, off-site replication or disaster-recovery testing.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
from contextlib import closing
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def database_path() -> Path:
    return Path(os.getenv("HOLDING_SMART_DB", "holding_smart_dev.sqlite3")).resolve()


def integrity_check(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {path}")
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        result = db.execute("PRAGMA integrity_check").fetchone()
    if not result or result[0] != "ok":
        raise RuntimeError(f"SQLite integrity check failed for {path}: {result}")


def backup(source: Path, destination: Path) -> Path:
    source = source.resolve()
    destination = destination.resolve()
    if source == destination:
        raise ValueError("Backup destination must differ from the source database.")
    integrity_check(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing backup: {destination}")
    with closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            dst.commit()
    integrity_check(destination)
    return destination


def restore(source: Path, destination: Path) -> Path:
    source = source.resolve()
    destination = destination.resolve()
    if source == destination:
        raise ValueError("Restore source and destination must differ.")
    integrity_check(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".restore", dir=destination.parent
    )
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        with closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(temp_path)) as dst:
                src.backup(dst)
                dst.commit()
        integrity_check(temp_path)
        if destination.exists():
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            safety_copy = destination.with_name(
                f"{destination.name}.pre-restore-{timestamp}.bak"
            )
            with closing(sqlite3.connect(f"file:{destination}?mode=ro", uri=True)) as current:
                with closing(sqlite3.connect(safety_copy)) as snapshot:
                    current.backup(snapshot)
                    snapshot.commit()
            integrity_check(safety_copy)
        if destination.exists():
            # Replacing an open SQLite file with os.replace is not reliable on
            # Windows. SQLite's backup API updates the existing database through
            # its own transaction and commits the restored image atomically.
            with closing(sqlite3.connect(f"file:{temp_path}?mode=ro", uri=True)) as restored:
                with closing(sqlite3.connect(destination)) as current:
                    restored.backup(current)
                    current.commit()
            temp_path.unlink()
        else:
            os.replace(temp_path, destination)
        integrity_check(destination)
        return destination
    finally:
        if temp_path.exists():
            temp_path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Check integrity of the configured database.")
    backup_parser = sub.add_parser("backup", help="Create a verified SQLite backup.")
    backup_parser.add_argument("destination", nargs="?")
    restore_parser = sub.add_parser("restore", help="Restore from a verified backup.")
    restore_parser.add_argument("source")
    restore_parser.add_argument("--destination", default=str(database_path()))
    args = parser.parse_args()
    try:
        current = database_path()
        if args.command == "check":
            integrity_check(current)
            print(f"Integrity check OK: {current}")
        elif args.command == "backup":
            destination = Path(args.destination) if args.destination else Path("backups") / (
                "holding_smart_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".sqlite3"
            )
            result = backup(current, destination)
            print(f"Verified backup created: {result}")
        elif args.command == "restore":
            result = restore(Path(args.source), Path(args.destination))
            print(f"Verified restore completed: {result}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
