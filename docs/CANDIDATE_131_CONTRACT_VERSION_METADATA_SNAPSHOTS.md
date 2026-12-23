# Candidate131 — Contract Version Metadata Snapshot Consistency

## Finding

The active stacked chain uses `PATCH /api/contracts/{contract_id}/metadata`, while a sibling draft Candidate117 branch introduced a different `/draft-metadata` endpoint and `metadata_snapshot_json` column. The active runtime had immutable version body/title snapshots but did not pin the business metadata for each version.

This candidate does not merge the sibling PR. It reconciles the shared invariant into the existing active endpoint and existing version-creation workflows.

## Change

- Add one canonical serializer for validated `ContractMetadata`; it emits deterministic UTF-8 JSON with stable key ordering and excludes company IDs, contract number and other non-metadata fields.
- Persist a metadata snapshot on all version-creating paths: direct registration, published-template contract creation, ordinary version revision, draft metadata update, approved contract-request conversion, and amendment-child creation.
- SQLite startup migration adds the column to existing databases without modifying the append-only version ledger. Existing versions remain explicitly unknown (`{}`); only versions created after this upgrade receive a complete metadata snapshot. PostgreSQL migration 040 follows the same no-backfill rule.
- PostgreSQL migration 040 adds the column with a safe default and performs no tenant-less backfill because the contract tables enforce FORCE ROW LEVEL SECURITY.
- Every new version captures the metadata available to that workflow; the previous body/title snapshots and append-only approval/audit records remain unchanged.
- The active `/metadata` API contract and its idempotency/version-lock behavior remain in place. The sibling `/draft-metadata` endpoint is not copied.

## Verification

New SQLite tests verify direct create, ordinary version creation, metadata edits, template contract creation, request conversion, amendment child metadata, and the SQLite legacy upgrade boundary. A PostgreSQL integration test verifies version snapshots on registration, version revision and draft metadata edit after migration 040.

Acceptance requires exact-head Linux/SQLite, PostgreSQL 16, Chromium E2E and Windows smoke. This report does not claim legal approval of contract-number mutability, complete historical reconstruction, certification or Go-Live.

## Owner decision retained

Candidate117 and Candidate118 implementations differ on contract-number editability. Candidate131 preserves the currently active `/metadata` behavior and does not infer a new legal/business rule. The owner must approve whether contract numbers are immutable after initial registration; until decided, do not add a separate edit route or merge the sibling implementation.
