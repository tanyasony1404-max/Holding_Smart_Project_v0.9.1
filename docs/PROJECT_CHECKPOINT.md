# Checkpoint — 2026-12-13 (Candidate 085 implementation)

- Repository: `tanyasony1404-max/Holding_Smart_Project_v0.9.1`.
- Base: Candidate 084 branch head `c3c73e29db42111768816e0b3acedc691681a864`; Candidate 084 CI run `49125401643` succeeded in all three jobs (test, PostgreSQL 16 integration and Windows smoke).
- Work item: close the dashboard gap where contract document upload and DOCX/PDF generation endpoints accepted Idempotency-Key but the UI did not send it.
- Implemented: file SHA-256-bound upload keys; company/contract/operation-scoped DOCX/PDF keys; sessionStorage persistence; success-after-list-refresh clearing; HTTP 409 stale-key rotation; in-flight button protection.
- Added: Node behavior coverage for key reuse, reload persistence, changed-payload rotation and independent scope clearing; static assertions for all three document write endpoints.
- Candidate 085 branch/PR and CI results must be appended after GitHub validation.
- Candidate 084 remains open/unmerged as PR #97; Candidate 085 is stacked on its branch. Do not merge either candidate into `main` without review.
- Release gates remain: organizational PostgreSQL deployment, security review/penetration test, production identity and secret management, backup/restore/failover rehearsal, 500+ user soak, UAT, monitoring and operational ownership. GO-LIVE remains NO-GO.

---

