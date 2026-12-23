"""Validate the version-pinned standards/control register without external dependencies."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTER = ROOT / "standards" / "standards_control_register.json"
EVIDENCE_STATUSES = {
    "DESIGN_PRESENT", "PARTIAL_DESIGN", "IMPLEMENTED",
    "CI_VERIFIED_LIMITED", "OWNER_DECISION_REQUIRED",
    "NOT_IMPLEMENTED", "NOT_ASSESSED",
}
CATALOGUE_STATUSES = {
    "PUBLISHED_VERIFIED", "PUBLISHED_BASELINE_REFRESH_REQUIRED",
    "DRAFT_WATCH", "W3C_RECOMMENDATION", "OWASP_STABLE",
    "NIST_FINAL",
}
PRIORITIES = {"P0", "P1", "P2"}
EVIDENCE_KINDS = {"CODE", "TEST", "DOCUMENT", "CI", "MIGRATION", "MANUAL_UAT"}
FORBIDDEN_CLAIMS = {"CERTIFIED", "INDEPENDENTLY_VERIFIED", "FULLY_COMPLIANT"}


def validate_register(data: dict[str, Any], root: Path = ROOT, check_paths: bool = True) -> list[str]:
    errors: list[str] = []
    required = {"schema_version", "registry_id", "project", "as_of", "policy",
                "source_documents", "standards", "controls", "decisions", "release_gates"}
    missing = sorted(required - set(data))
    if missing:
        return [f"missing top-level keys: {', '.join(missing)}"]

    if data["schema_version"] != "1.0":
        errors.append("schema_version must be 1.0")
    try:
        date.fromisoformat(data["as_of"])
    except (TypeError, ValueError):
        errors.append("as_of must be an ISO-8601 calendar date")

    standards = data.get("standards")
    controls = data.get("controls")
    if not isinstance(standards, list) or not standards:
        return errors + ["standards must be a non-empty list"]
    if not isinstance(controls, list) or not controls:
        return errors + ["controls must be a non-empty list"]

    standard_ids: set[str] = set()
    for item in standards:
        if not isinstance(item, dict):
            errors.append("each standard must be an object")
            continue
        sid = item.get("id")
        if not isinstance(sid, str) or not sid.strip():
            errors.append("standard id must be a non-empty string")
            continue
        if sid in standard_ids:
            errors.append(f"duplicate standard id: {sid}")
        standard_ids.add(sid)
        for key in ("title", "edition", "applicability", "catalogue_status", "project_use"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                errors.append(f"{sid}: missing or empty {key}")
        status = item.get("catalogue_status")
        if status not in CATALOGUE_STATUSES:
            errors.append(f"{sid}: invalid catalogue_status {status!r}")
        url = item.get("official_source_url")
        if status in {"PUBLISHED_VERIFIED", "OWASP_STABLE", "W3C_RECOMMENDATION"}:
            if not isinstance(url, str) or not url.startswith("https://"):
                errors.append(f"{sid}: verified publication must have an HTTPS official source")
        checked = item.get("source_checked_on")
        try:
            date.fromisoformat(checked)
        except (TypeError, ValueError):
            errors.append(f"{sid}: source_checked_on must be an ISO date")

    control_ids: set[str] = set()
    for item in controls:
        if not isinstance(item, dict):
            errors.append("each control must be an object")
            continue
        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            errors.append("control id must be a non-empty string")
            continue
        if cid in control_ids:
            errors.append(f"duplicate control id: {cid}")
        control_ids.add(cid)
        if item.get("priority") not in PRIORITIES:
            errors.append(f"{cid}: invalid priority")
        if item.get("status") not in EVIDENCE_STATUSES:
            errors.append(f"{cid}: invalid evidence status {item.get('status')!r}")
        if not isinstance(item.get("owner_decision_required"), bool):
            errors.append(f"{cid}: owner_decision_required must be boolean")
        related = item.get("standards")
        if not isinstance(related, list) or not related:
            errors.append(f"{cid}: standards must be a non-empty list")
        else:
            for sid in related:
                if sid not in standard_ids:
                    errors.append(f"{cid}: unknown standard id {sid!r}")
        evidence = item.get("evidence")
        if not isinstance(evidence, list):
            errors.append(f"{cid}: evidence must be a list")
            continue
        for record in evidence:
            if not isinstance(record, dict):
                errors.append(f"{cid}: evidence entries must be objects")
                continue
            path_value = record.get("path")
            if not isinstance(path_value, str) or not path_value.strip():
                errors.append(f"{cid}: evidence path must be a non-empty string")
                continue
            path = Path(path_value)
            if path.is_absolute() or ".." in path.parts or "\\" in path_value:
                errors.append(f"{cid}: unsafe evidence path {path_value!r}")
            elif check_paths and not (root / path).is_file():
                errors.append(f"{cid}: evidence file does not exist: {path_value}")
            if record.get("kind") not in EVIDENCE_KINDS:
                errors.append(f"{cid}: invalid evidence kind for {path_value!r}")

    for collection_name in ("decisions", "release_gates"):
        collection = data.get(collection_name)
        if not isinstance(collection, list):
            errors.append(f"{collection_name} must be a list")
            continue
        seen: set[str] = set()
        for item in collection:
            item_id = item.get("id") if isinstance(item, dict) else None
            if not isinstance(item_id, str) or not item_id.strip():
                errors.append(f"{collection_name}: each entry needs a non-empty id")
                continue
            if item_id in seen:
                errors.append(f"{collection_name}: duplicate id {item_id}")
            seen.add(item_id)
            if collection_name == "decisions" and item.get("status") not in {"OPEN", "RESOLVED"}:
                errors.append(f"{item_id}: invalid decision status")
            if collection_name == "release_gates":
                if item.get("priority") not in PRIORITIES:
                    errors.append(f"{item_id}: invalid gate priority")
                if item.get("status") not in {"OPEN", "PARTIAL", "PASSED", "NOT_ASSESSED"}:
                    errors.append(f"{item_id}: invalid release gate status")

    serialized = json.dumps(data, ensure_ascii=False).upper()
    for claim in FORBIDDEN_CLAIMS:
        if claim in serialized:
            errors.append(f"register must not assert unsupported conformity claim: {claim}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the standards/control register.")
    parser.add_argument("--register", type=Path, default=DEFAULT_REGISTER)
    parser.add_argument("--no-check-paths", action="store_true",
                        help="Validate evidence path syntax without checking repository files.")
    args = parser.parse_args()
    try:
        data = json.loads(args.register.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read standards register: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("FAIL: standards register root must be a JSON object", file=sys.stderr)
        return 2
    errors = validate_register(data, root=ROOT, check_paths=not args.no_check_paths)
    if errors:
        print("FAIL: standards register validation")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        f"PASS: {len(data['standards'])} standards, {len(data['controls'])} controls, "
        f"{len(data['decisions'])} open-decision records, "
        f"{len(data['release_gates'])} release gates"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
