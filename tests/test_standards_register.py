from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from scripts.validate_standards_register import validate_register

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "standards" / "standards_control_register.json"


def load_register():
    return json.loads(REGISTER.read_text(encoding="utf-8"))


def test_standards_register_and_repository_evidence_paths_are_valid():
    data = load_register()
    assert validate_register(data, root=ROOT, check_paths=True) == []


def test_standard_identifiers_are_unique():
    data = load_register()
    data["standards"].append(deepcopy(data["standards"][0]))
    errors = validate_register(data, root=ROOT)
    assert any("duplicate standard id" in error for error in errors)


def test_control_must_not_reference_unknown_standard():
    data = load_register()
    data["controls"][0]["standards"].append("ISO-NOT-IN-REGISTER")
    errors = validate_register(data, root=ROOT)
    assert any("unknown standard id" in error for error in errors)


def test_evidence_paths_must_not_escape_repository():
    data = load_register()
    data["controls"][0]["evidence"] = [{
        "path": "../outside.txt", "kind": "DOCUMENT", "note": "invalid"
    }]
    errors = validate_register(data, root=ROOT)
    assert any("unsafe evidence path" in error for error in errors)


def test_missing_evidence_file_is_detected():
    data = load_register()
    data["controls"][0]["evidence"] = [{
        "path": "docs/definitely_missing_standards_evidence.md",
        "kind": "DOCUMENT", "note": "invalid"
    }]
    errors = validate_register(data, root=ROOT, check_paths=True)
    assert any("evidence file does not exist" in error for error in errors)


def test_unverified_source_cannot_be_marked_verified_without_official_url():
    data = load_register()
    data["standards"][0]["official_source_url"] = None
    errors = validate_register(data, root=ROOT)
    assert any("verified publication must have an HTTPS official source" in error for error in errors)


def test_register_does_not_claim_certification_or_full_conformity():
    data = load_register()
    data["controls"][0]["status"] = "CERTIFIED"
    errors = validate_register(data, root=ROOT)
    assert any("invalid evidence status" in error for error in errors)
