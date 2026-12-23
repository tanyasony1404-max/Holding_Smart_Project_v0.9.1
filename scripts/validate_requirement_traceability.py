"""Validate requirement-to-source-to-test traceability records."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "docs" / "requirement_prompt_traceability.json"
STATUSES = {
    "CI_VERIFIED_LIMITED", "PARTIAL", "IMPLEMENTED_UNVERIFIED", "DESIGN_PRESENT",
    "GOVERNANCE", "OWNER_DECISION_REQUIRED", "MANUAL_UAT_REQUIRED", "TARGET_ONLY",
    "NOT_IMPLEMENTED", "NOT_ASSESSED", "UNKNOWN_SOURCE_NOT_RETRIEVED", "OUT_OF_SCOPE",
    "OPEN", "RESOLVED",
}
REQUIRED_COLLECTIONS = (
    "source_documents", "framework_sections", "master_requirements",
    "uat_scenarios", "uat_reference_ids", "candidate_history", "ci_evidence",
    "unresolved_history", "owner_decisions", "r220_decisions",
)


def _safe_repo_file(root: Path, value: str, errors: list[str], context: str) -> None:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value:
        errors.append(f"{context}: unsafe repository path {value!r}")
        return
    if not (root / path).is_file():
        errors.append(f"{context}: repository file does not exist: {value}")


def validate_registry(data: dict[str, Any], root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    for key in ("schema_version", "registry_id", "project", "generated_on", "governance"):
        if key not in data:
            errors.append(f"missing top-level field: {key}")
    if errors:
        return errors
    if data["schema_version"] != "1.0":
        errors.append("schema_version must equal 1.0")
    gov = data["governance"]
    if gov.get("history_audit_complete") is not False:
        errors.append("history_audit_complete must remain false until full archive review is evidenced")
    if gov.get("overall_progress_percentage") is not None:
        errors.append("overall_progress_percentage must remain null without approved weighted WBS")
    if gov.get("go_live") != "NO-GO":
        errors.append("go_live must remain NO-GO while release gates are open")

    collections: dict[str, list[Any]] = {}
    for name in REQUIRED_COLLECTIONS:
        value = data.get(name)
        if not isinstance(value, list):
            errors.append(f"{name} must be a list")
            continue
        collections[name] = value

    source_ids: set[str] = set()
    for item in collections.get("source_documents", []):
        sid = item.get("id") if isinstance(item, dict) else None
        if not isinstance(sid, str) or not sid.strip():
            errors.append("source_documents entries require non-empty id")
        elif sid in source_ids:
            errors.append(f"duplicate source document id: {sid}")
        else:
            source_ids.add(sid)
        if isinstance(item, dict) and item.get("review_status") not in {
            "REVIEWED_FULL_TEXT", "REVIEWED_FULL_TEXT_REV23", "REVIEWED_FULL_TEXT_REV8",
            "REVIEWED_FULL_TEXT_REV2", "STORED_CONTENT_NOT_RETRIEVED", "NOT_FOUND_IN_SEARCH",
        }:
            errors.append(f"{sid}: invalid review_status")

    framework_ids = {
        x.get("id") for x in collections.get("framework_sections", [])
        if isinstance(x, dict) and isinstance(x.get("id"), str)
    }
    requirement_ids = {
        x.get("id") for x in collections.get("master_requirements", [])
        if isinstance(x, dict) and isinstance(x.get("id"), str)
    }
    uat_reference_ids = {
        x.get("id") for x in collections.get("uat_reference_ids", [])
        if isinstance(x, dict) and isinstance(x.get("id"), str)
    }

    seen_ids: set[str] = set()
    for collection_name in (
        "framework_sections", "master_requirements", "uat_scenarios",
        "uat_reference_ids", "candidate_history", "ci_evidence",
        "unresolved_history", "owner_decisions", "r220_decisions"
    ):
        for item in collections.get(collection_name, []):
            if not isinstance(item, dict):
                errors.append(f"{collection_name}: entries must be objects")
                continue
            item_id = item.get("id")
            if not isinstance(item_id, str) or not item_id.strip():
                errors.append(f"{collection_name}: entry missing id")
                continue
            if item_id in seen_ids:
                errors.append(f"duplicate traceability id: {item_id}")
            seen_ids.add(item_id)

            status = item.get("status")
            if status is not None and status not in STATUSES and status not in {
                "SIBLING_CONFLICT_NOT_MERGED", "ACTIVE_CHAIN_BASELINE",
                "DRAFT_OPEN_UNMERGED", "SUCCESS",
            }:
                errors.append(f"{item_id}: unknown status {status!r}")

            for source_id in item.get("source_ids", []):
                if source_id not in source_ids:
                    errors.append(f"{item_id}: unknown source document id {source_id!r}")
            for requirement_id in item.get("linked_requirement_ids", item.get("requirements", [])):
                if requirement_id not in requirement_ids:
                    errors.append(f"{item_id}: unknown master requirement id {requirement_id!r}")
            for framework_id in item.get("framework_ids", []):
                if framework_id not in framework_ids:
                    errors.append(f"{item_id}: unknown framework section id {framework_id!r}")
            for uat_id in item.get("linked_uat_ids", []):
                if uat_id not in uat_reference_ids:
                    errors.append(f"{item_id}: unknown UAT reference id {uat_id!r}")
            open_references = item.get("open_reference_ids", [])
            valid_reference_ids = source_ids | requirement_ids | uat_reference_ids | {
                x.get("id") for group in ("owner_decisions", "r220_decisions")
                for x in collections.get(group, [])
                if isinstance(x, dict) and isinstance(x.get("id"), str)
            }
            for reference_id in open_references:
                if reference_id not in valid_reference_ids:
                    errors.append(f"{item_id}: unknown open reference id {reference_id!r}")
            if item.get("source_id") and item["source_id"] not in source_ids:
                errors.append(f"{item_id}: unknown source_id {item['source_id']!r}")

            for source_path in item.get("source_paths", []):
                _safe_repo_file(root, source_path, errors, item_id)
            for test_path in item.get("test_paths", []):
                _safe_repo_file(root, test_path, errors, item_id)

            if status == "CI_VERIFIED_LIMITED":
                if not item.get("test_paths"):
                    errors.append(f"{item_id}: CI_VERIFIED_LIMITED requires test_paths")
                if collection_name == "uat_scenarios" and not item.get("ci_runs"):
                    errors.append(f"{item_id}: CI_VERIFIED_LIMITED UAT scenario requires ci_runs")

    for item in collections.get("ci_evidence", []):
        if not item.get("url", "").startswith("https://github.com/"):
            errors.append(f"{item.get('run')}: invalid CI evidence URL")
        if item.get("result") != "SUCCESS":
            errors.append(f"{item.get('run')}: only successful CI evidence may be recorded here")

    unresolved_sources = {item.get("source_id") for item in collections.get("unresolved_history", [])}
    for required in ("HISTORY-ZIP", "MASTER-PROMPT-2.0", "MASTER-COMMAND"):
        if required not in unresolved_sources:
            errors.append(f"missing explicit unresolved-history record for {required}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate requirement-to-code-to-test traceability.")
    parser.add_argument("--registry", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    try:
        data = json.loads(args.registry.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot load traceability registry: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("FAIL: registry root must be a JSON object", file=sys.stderr)
        return 2
    errors = validate_registry(data, root=ROOT)
    if errors:
        print("FAIL: requirement traceability validation")
        for err in errors:
            print(f"- {err}")
        return 1
    print(
        "PASS: "
        f"{len(data['framework_sections'])} framework sections, "
        f"{len(data['master_requirements'])} master requirements, "
        f"{len(data['uat_scenarios'])} UAT scenarios, "
        f"{len(data['candidate_history'])} candidate/PR records, "
        f"{len(data['ci_evidence'])} exact CI evidences; "
        "source, requirement and UAT identifiers are separately validated"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
