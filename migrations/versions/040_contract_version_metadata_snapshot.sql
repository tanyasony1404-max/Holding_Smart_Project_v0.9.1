-- Capture business metadata in every new immutable contract version snapshot.
-- Do not backfill existing rows here: contract_versions and contracts enforce
-- FORCE ROW LEVEL SECURITY. Historical/current legacy values are not rewritten
-- by a schema migration without an authenticated tenant context. The first new
-- version created after this migration captures the authoritative current metadata.
ALTER TABLE public.contract_versions
    ADD COLUMN metadata_snapshot_json TEXT NOT NULL DEFAULT '{}';
