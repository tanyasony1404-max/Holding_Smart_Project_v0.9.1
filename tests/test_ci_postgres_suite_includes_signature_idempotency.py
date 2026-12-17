from pathlib import Path


def test_signature_evidence_postgres_idempotency_is_selected_by_ci():
    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "ci.yml"
    ).read_text(encoding="utf-8")

    command = next(
        (
            line
            for line in workflow.splitlines()
            if "env -u MIGRATIONS_DATABASE_URL pytest -q" in line
        ),
        "",
    )
    assert command, "PostgreSQL integration pytest command was not found"
    assert (
        "tests/test_postgres_signature_review_idempotency.py" in command
    ), "Signature evidence PostgreSQL coverage is not selected by CI"



def test_document_reconciliation_postgres_recovery_coverage_is_selected_by_ci():
    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "ci.yml"
    ).read_text(encoding="utf-8")
    command = next(
        (
            line
            for line in workflow.splitlines()
            if "env -u MIGRATIONS_DATABASE_URL pytest -q" in line
        ),
        "",
    )
    assert command, "PostgreSQL integration pytest command was not found"
    assert "tests/test_postgres_document_retention_idempotency.py" in command
    assert "tests/test_postgres_document_reconciliation.py" in command


def test_contract_submission_and_approval_postgres_concurrency_is_selected_by_ci():
    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "ci.yml"
    ).read_text(encoding="utf-8")
    command = next(
        (
            line
            for line in workflow.splitlines()
            if "env -u MIGRATIONS_DATABASE_URL pytest -q" in line
        ),
        "",
    )
    assert command, "PostgreSQL integration pytest command was not found"
    assert (
        "tests/test_postgres_contract_version_idempotency.py" in command
    ), "Contract version and approval PostgreSQL concurrency coverage is not selected by CI"


def test_postgres_contract_coverage_file_has_unique_test_names():
    import re

    source = (
        Path(__file__).resolve().parents[1]
        / "tests"
        / "test_postgres_contract_version_idempotency.py"
    ).read_text(encoding="utf-8")
    names = re.findall(r"^def (test_[A-Za-z0-9_]+)\\(", source, re.MULTILINE)
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, f"Duplicate PostgreSQL test names shadow coverage: {duplicates}"
