from pathlib import Path

import pytest

from migrations.runner import validate_migration_catalog


def migration_paths(tmp_path: Path, *names: str) -> list[Path]:
    result = []
    for name in names:
        path = tmp_path / name
        path.write_text("-- test migration\\n", encoding="utf-8")
        result.append(path)
    return result


def test_catalog_orders_migrations_and_accepts_applied_files(tmp_path):
    paths = migration_paths(tmp_path, "045_document_extraction_ledger.sql", "043_contract_document_hash_lookup.sql", "044_controlled_supplier_csv_import.sql")
    result = validate_migration_catalog(paths, {"043_contract_document_hash_lookup.sql", "044_controlled_supplier_csv_import.sql"})
    assert [path.name for path in result] == ["043_contract_document_hash_lookup.sql", "044_controlled_supplier_csv_import.sql", "045_document_extraction_ledger.sql"]


def test_catalog_rejects_an_applied_migration_that_was_renamed_or_deleted(tmp_path):
    paths = migration_paths(tmp_path, "043_contract_document_hash_lookup.sql", "045_document_extraction_ledger.sql")
    with pytest.raises(RuntimeError, match=r"Applied migration file\(s\) are missing") as error:
        validate_migration_catalog(paths, {"043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql"})
    assert "restore the exact historical files" in str(error.value).lower()


def test_catalog_rejects_two_migrations_with_the_same_sequence(tmp_path):
    paths = migration_paths(tmp_path, "045_document_extraction_provenance_queue.sql", "045_document_extraction_ledger.sql")
    with pytest.raises(RuntimeError, match="Duplicate migration sequence 045"):
        validate_migration_catalog(paths, set())


def test_catalog_rejects_malformed_migration_filename(tmp_path):
    paths = migration_paths(tmp_path, "45_missing_leading_zero.sql")
    with pytest.raises(RuntimeError, match="Invalid migration filename"):
        validate_migration_catalog(paths, set())


def test_catalog_rejects_late_lower_sequence_migration_after_higher_one_is_applied(tmp_path):
    paths = migration_paths(tmp_path, "043_contract_document_hash_lookup.sql", "044_controlled_supplier_csv_import.sql", "045_document_extraction_provenance_queue.sql", "046_future_feature.sql")
    with pytest.raises(RuntimeError, match="would run behind already-applied sequence 045"):
        validate_migration_catalog(paths, {"043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql"})


def test_catalog_allows_new_migration_after_highest_applied_sequence(tmp_path):
    paths = migration_paths(tmp_path, "043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql", "046_future_feature.sql")
    result = validate_migration_catalog(paths, {"043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql"})
    assert [path.name for path in result] == ["043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql", "046_future_feature.sql"]


def test_catalog_detects_late_migration_when_applied_versions_are_a_generator(tmp_path):
    paths = migration_paths(tmp_path, "043_contract_document_hash_lookup.sql", "044_controlled_supplier_csv_import.sql", "045_document_extraction_provenance_queue.sql")
    applied = (name for name in ("043_contract_document_hash_lookup.sql", "045_document_extraction_provenance_queue.sql"))
    with pytest.raises(RuntimeError, match="would run behind already-applied sequence 045"):
        validate_migration_catalog(paths, applied)


def test_checked_in_catalog_has_a_single_forward_only_046_048_tail():
    from migrations.runner import MIGRATIONS_DIR

    result = validate_migration_catalog(
        MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"), applied_versions=()
    )
    names = [path.name for path in result]
    assert len(names) == 48
    assert names[-6:] == [
        "043_contract_document_hash_lookup.sql",
        "044_controlled_supplier_csv_import.sql",
        "045_document_extraction_provenance_queue.sql",
        "046_document_ocr_worker_service_identity.sql",
        "047_ocr_worker_identity_resolution.sql",
        "048_contract_signature_review_identity_guard.sql",
    ]


def test_signature_review_identity_migration_is_forward_only_and_uses_signed_context():
    from migrations.runner import MIGRATIONS_DIR

    migration = MIGRATIONS_DIR / "048_contract_signature_review_identity_guard.sql"
    sql = migration.read_text(encoding="utf-8")
    assert "SECURITY INVOKER" in sql
    assert "holding_private.current_authenticated_user_id()" in sql
    assert "holding_private.current_company_id()" in sql
    assert "holding_private.current_authenticated_user_email()" in sql
    assert "m.role IN ('manager', 'senior_manager')" in sql
    assert "NEW.reviewed_by := v_actor_email" in sql
    assert "REVOKE ALL ON FUNCTION public.guard_contract_signature_review_insert() FROM PUBLIC" in sql
    assert "GRANT EXECUTE ON FUNCTION public.guard_contract_signature_review_insert() TO holding_app" in sql
    assert "trg_contract_signature_reviews_insert_guard" in sql
