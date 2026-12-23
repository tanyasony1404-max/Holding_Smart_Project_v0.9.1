-- Store the business metadata effective for each immutable contract version.
-- Do not backfill tenant data here: contract_versions and contracts use FORCE RLS.
-- Older PostgreSQL snapshots remain '{}' until they are superseded by a new version;
-- current master metadata is captured when the next version is created.
ALTER TABLE public.contract_versions
    ADD COLUMN metadata_snapshot_json TEXT NOT NULL DEFAULT '{}';
