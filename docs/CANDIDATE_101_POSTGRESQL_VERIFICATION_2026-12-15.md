# Candidate 101 — Signature Evidence PostgreSQL CI and Test Hardening

**Date:** 2026-12-15  
**Base commit:** 1964354b0cfbc00c7713db53108f9cef318ed4af (Candidate 099 / CI 1114)  
**Branch:** feat/candidate-101-signature-evidence-postgres-ci-2026-12-15  
**Scope:** Integrate Candidate 100 signature-evidence idempotency, wire its PostgreSQL concurrency test into the PostgreSQL 16 CI job, and add missing transaction/idempotency assertions.

## Implementation included

- Candidate 100: POST /api/contracts/{contract_id}/signatures supports an optional Idempotency-Key; when supplied, expected_current_version is mandatory.
- Fingerprinting includes company, contract, explicit version, signer identity/capacity/authority, signing method, UTC-normalized signing time and evidence document ID.
- The existing idempotency table is reused. A successful evidence row, audit event and serialized HTTP 201 response are completed in one transaction.
- Exact retry returns the original HTTP 201 response with Idempotency-Replayed: true; same-key/different-payload conflict returns HTTP 409. Existing document ownership, encrypted byte/hash verification, independent review and archive gates remain unchanged.
- Candidate 101 adds the PostgreSQL concurrency test module to the explicit PostgreSQL 16 CI pytest command.
- The PostgreSQL integration test now checks missing expected version (422), stale version (409), successful reuse of the same key after rollback, concurrent exact replay, payload mismatch (409), replay after archive (201), rejection of a new write after archive (409), and exact counts for one signature row, one idempotency row and one audit event. It also asserts no idempotency row remains for the rejected post-archive write.
- A CI guard test prevents removal of the PostgreSQL test module from the integration command.

## Files changed

- .github/workflows/ci.yml
- app/contract_signatures.py
- tests/test_contract_signatures.py
- tests/test_postgres_signature_review_idempotency.py
- tests/test_ci_postgres_suite_includes_signature_idempotency.py
- docs/CANDIDATE_100_DELIVERY_REPORT_2026-12-15.md
- docs/SIGNATURE_EVIDENCE_REGISTRATION_IDEMPOTENCY.md
- docs/CANDIDATE_101_POSTGRESQL_VERIFICATION_2026-12-15.md
- docs/PROJECT_CHECKPOINT.md

No database migration is added. The existing transactional idempotency table from migration 033 is reused.

## Verification boundary

The changes are placed on a dedicated branch based on the exact Candidate 099 source commit. CI and PostgreSQL runtime verification are required on the final branch commit. No merge to main, production release, security certification or Go-Live is claimed by this report.

## Remaining gates

- Full Linux test job and PostgreSQL 16 integration job on this branch.
- Windows portable smoke job on the same source head.
- Review any intermittent failures in the concurrency harness; the current test shares a TestClient between two worker threads, so CI results must be inspected rather than assumed.
- Independent code/security review, browser E2E, UAT, production TLS/secrets and SSO/MFA, backup/restore/DR, monitoring/runbooks, and 500+ user load/soak testing.

**Release state:** GO-LIVE = NO-GO pending all release gates.
