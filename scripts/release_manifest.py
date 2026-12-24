"""Create and verify SHA-256 manifests for a source checkout or delivery tree."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path, PurePosixPath

DEFAULT_MANIFEST = "MANIFEST.sha256"
EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "build", "dist", "htmlcov",
}
EXCLUDED_FILES = {
    ".env", DEFAULT_MANIFEST,
}
ALLOWED_ENV_EXAMPLES = {".env.example"}
DATABASE_SUFFIXES = {".sqlite", ".sqlite3", ".db"}
SQLITE_SIDECAR_SUFFIXES = tuple(
    f"{database_suffix}-{sidecar}"
    for database_suffix in DATABASE_SUFFIXES
    for sidecar in ("journal", "wal", "shm")
)


def _eligible(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    if any(
        part in EXCLUDED_DIRS or part.endswith((".egg-info", ".dist-info"))
        for part in relative.parts[:-1]
    ):
        return False
    if path.name in EXCLUDED_FILES or path.is_symlink() or not path.is_file():
        return False
    if path.name.startswith(".env.") and path.name not in ALLOWED_ENV_EXAMPLES:
        return False
    lower_name = path.name.lower()
    if path.suffix.lower() in {".pyc", ".pyo", ".pem", ".key", ".p12", ".pfx", *DATABASE_SUFFIXES}:
        return False
    if lower_name.endswith(SQLITE_SIDECAR_SUFFIXES):
        return False
    return True


def _manifest_target(root: Path, manifest_name: str) -> Path:
    relative = Path(manifest_name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("Manifest path must stay inside the release root.")
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Manifest path must stay inside the release root.") from exc
    return target


def create_manifest(root: Path, manifest_name: str = DEFAULT_MANIFEST) -> Path:
    root = root.resolve()
    target = _manifest_target(root, manifest_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    records: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.resolve() == target or not _eligible(path, root):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        relative = path.relative_to(root).as_posix()
        records.append(f"{digest}  {relative}")
    target.write_text("\n".join(records) + "\n", encoding="utf-8")
    return target


def verify_manifest(root: Path, manifest_name: str = DEFAULT_MANIFEST, strict: bool = True) -> tuple[int, list[str]]:
    root = root.resolve()
    manifest = _manifest_target(root, manifest_name)
    if not manifest.is_file():
        raise FileNotFoundError(f"Manifest does not exist: {manifest_name}")

    problems: list[str] = []
    expected_paths: set[str] = set()
    for line_no, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line:
            continue
        if len(line) < 67 or line[64:66] != "  ":
            problems.append(f"line {line_no}: malformed SHA-256 record")
            continue
        digest, relative_text = line[:64], line[66:]
        relative = PurePosixPath(relative_text)
        if (
            len(digest) != 64
            or any(ch not in "0123456789abcdef" for ch in digest.lower())
            or relative.is_absolute()
            or ".." in relative.parts
            or not relative.parts
        ):
            problems.append(f"line {line_no}: unsafe path or invalid digest")
            continue
        normalized = relative.as_posix()
        if normalized in expected_paths:
            problems.append(f"line {line_no}: duplicate path {normalized}")
            continue
        expected_paths.add(normalized)
        candidate = root / Path(*relative.parts)
        if candidate.is_symlink():
            problems.append(f"line {line_no}: symlink is not allowed: {normalized}")
            continue
        path = candidate.resolve()
        try:
            path.relative_to(root)
        except ValueError:
            problems.append(f"line {line_no}: path escapes the checkout")
            continue
        if not path.is_file():
            problems.append(f"line {line_no}: missing or unsafe file {normalized}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest.lower():
            problems.append(f"line {line_no}: SHA-256 mismatch {normalized}")

    if strict:
        actual_paths = {
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.resolve() != manifest and _eligible(path, root)
        }
        missing = sorted(actual_paths - expected_paths)
        extra = sorted(expected_paths - actual_paths)
        problems.extend(f"manifest missing file: {path}" for path in missing)
        problems.extend(f"manifest contains untracked file: {path}" for path in extra)

    return len(expected_paths), problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "verify"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--allow-extra-files", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)
    try:
        if args.command == "create":
            target = create_manifest(root, args.manifest)
            print(f"SHA-256 manifest created: {target}")
            return 0
        count, problems = verify_manifest(
            root, args.manifest, strict=not args.allow_extra_files
        )
        if problems:
            for problem in problems:
                print(f"ERROR: {problem}", file=sys.stderr)
            return 1
        print(f"SHA-256 manifest verified: {count} files")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
