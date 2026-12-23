from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from scripts.validate_requirement_traceability import validate_registry

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs" / "requirement_prompt_traceability.json"


def load_registry():
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def test_traceability_registry_validates_and_all_repo_paths_exist():
    assert validate_registry(load_registry(), root=ROOT) == []


def test_duplicate_framework_or_requirement_identifier_is_rejected():
    data = load_registry()
    data["master_requirements"].append(deepcopy(data["master_requirements"][0]))
    assert any("duplicate traceability id" in e for e in validate_registry(data, root=ROOT))


def test_unknown_source_document_reference_is_rejected():
    data = load_registry()
    data["master_requirements"][0]["source_ids"] = ["MISSING-SOURCE"]
    assert any("unknown source document id" in e for e in validate_registry(data, root=ROOT))


def test_unknown_requirement_link_is_rejected():
    data = load_registry()
    data["framework_sections"][0]["linked_requirement_ids"] = ["MR-DOES-NOT-EXIST"]
    assert any("unknown master requirement id" in e for e in validate_registry(data, root=ROOT))


def test_unknown_uat_reference_is_rejected():
    data = load_registry()
    data["framework_sections"][0]["linked_uat_ids"] = ["UAT-NOT-FOUND"]
    assert any("unknown UAT reference id" in e for e in validate_registry(data, root=ROOT))


def test_repository_path_traversal_is_rejected():
    data = load_registry()
    data["framework_sections"][0]["source_paths"] = ["../../outside.py"]
    assert any("unsafe repository path" in e for e in validate_registry(data, root=ROOT))


def test_missing_source_file_is_rejected():
    data = load_registry()
    data["framework_sections"][0]["source_paths"] = ["app/definitely_missing_module.py"]
    assert any("repository file does not exist" in e for e in validate_registry(data, root=ROOT))


def test_ci_verified_limited_requires_test_evidence():
    data = load_registry()
    data["master_requirements"][0]["test_paths"] = []
    assert any("CI_VERIFIED_LIMITED requires test_paths" in e for e in validate_registry(data, root=ROOT))


def test_history_cannot_be_marked_complete_by_default():
    data = load_registry()
    data["governance"]["history_audit_complete"] = True
    assert any("history_audit_complete must remain false" in e for e in validate_registry(data, root=ROOT))


def test_overall_progress_cannot_be_fabricated_without_weighted_wbs():
    data = load_registry()
    data["governance"]["overall_progress_percentage"] = 92
    assert any("overall_progress_percentage must remain null" in e for e in validate_registry(data, root=ROOT))





def test_unknown_open_reference_is_rejected():
    data = load_registry()
    data["framework_sections"][0]["open_reference_ids"] = ["UNRESOLVED-REF-999"]
    assert any("unknown open reference id" in e for e in validate_registry(data, root=ROOT))





def test_all_ten_r220_owner_decisions_are_kept_separate_from_project_decisions():
    data = load_registry()
    assert len(data["r220_decisions"]) == 10
    assert {row["id"] for row in data["r220_decisions"]} == {
        f"R220-DEC-{number:02d}" for number in range(1, 11)
    }
    assert len(data["owner_decisions"]) == 8
    assert all(row["id"].startswith("DEC-PROJ-") for row in data["owner_decisions"])


def test_smart_master_new_requests_are_traced_without_claiming_implementation():
    data = load_registry()
    requirements = {item["id"]: item for item in data["master_requirements"]}
    assert requirements["MR-016"]["status"] == "PARTIAL"
    assert requirements["MR-017"]["status"] == "PARTIAL"
    assert requirements["MR-018"]["status"] == "NOT_IMPLEMENTED"
    uat = {item["id"]: item for item in data["uat_scenarios"]}
    assert uat["UAT-DOC-ARCHIVE-INTELLIGENCE"]["requirements"] == ["MR-016"]
    assert uat["UAT-DATA-IMPORT-RECONCILIATION"]["requirements"] == ["MR-017"]
    assert uat["UAT-INSURANCE-BOUNDED-CONTEXT"]["requirements"] == ["MR-018"]
    assert uat["UAT-BATCH-DOCUMENT-INGESTION"]["requirements"] == ["MR-016"]
    assert uat["UAT-BATCH-DOCUMENT-INGESTION"]["status"] == "PARTIAL"
    assert uat["UAT-ZIP-DOC-IMPORT"]["requirements"] == ["MR-016"]
    assert uat["UAT-ZIP-DOC-IMPORT"]["status"] == "PARTIAL"


def test_ci_evidence_must_be_successful_and_have_github_url():
    data = load_registry()
    data["ci_evidence"][0]["url"] = "https://example.com/fake-ci"
    assert any("invalid CI evidence URL" in e for e in validate_registry(data, root=ROOT))
