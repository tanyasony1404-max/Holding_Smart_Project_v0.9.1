# Project Discovery, Architecture and Assurance Baseline — 2026-12-16

## Executive classification

**Product:** `Holding_Smart_Project_v0.9.1` is an enterprise, multi-company business application for contract lifecycle and commercial/procurement operations. It is primarily a **web application + networked multi-user enterprise system** (categories C, D and G in the project discovery model), with a hybrid deployment target. A Windows portable build is a local single-device utility for development/demo and must not be mistaken for the production multi-user architecture.

**Not the product:** a brochure website, e-commerce storefront, native mobile app, or a desktop-first contract editor. No mobile-native client is in the accepted scope at this checkpoint.

**AI status:** there is no verified predictive/LLM component in the current runtime. The current “smart” capabilities are workflow rules, tenant-aware authorization, idempotent writes, document integrity checks and reconciliation. Any future document extraction, classification or semantic search must be assistive, measured against a labelled evaluation set, privacy reviewed and gated by human approval for legal/financial decisions.

## Phase assessment

| Phase | Current evidence-based state | Notes |
| --- | --- | --- |
| 0 — Idea | Complete | Business goal and holding context are known. |
| 1 — Analysis | Substantially complete; details remain | Contracts and commercial affairs are the approved priority; some organization-specific policy/retention rules still need owner confirmation. |
| 2 — Architecture | Implemented baseline; production review open | Modular monolith, FastAPI, PostgreSQL 16 target, tenant controls, encrypted file storage. |
| 3 — UX/UI | Implemented in part | Persian RTL operational dashboard/forms exist; full WCAG 2.2 evaluation is not complete. |
| 4 — Development | Active | Candidate 112 is the last prior verified source baseline in Dropbox; Candidate 113 is a local engineering candidate with a Paper evidence record, not a remote release. |
| 5 — Integration | Active / partial | Contract, procurement, inventory, document ledger and reconciler are integrated in the codebase; full enterprise acceptance is open. |
| 6 — Test & defect correction | Partial | Focused SQLite/API/regression tests run; PostgreSQL 16 CI and real-browser CI remain external gates. |
| 7 — Security & independent assessment | Partial / not independently assessed | Baseline controls exist, but SAST/DAST, penetration test, independent review and security certification are not evidenced for Candidate 113. |
| 8 — Deployment & release | Not production-ready | Compose/PostgreSQL and Windows portable paths exist, but Candidate 113 is not remotely built or released. |
| 9 — Operations | Not accepted for production | Monitoring/DR/restore, SSO/MFA, operating runbooks and load/soak/UAT gates remain open. |

## Architecture decision record — ADR-001

**Decision:** retain and harden the existing modular monolith; do not rewrite or split into microservices at this stage.

| Criterion | Option A — Modular monolith (chosen) | Option B — Microservices now |
| --- | --- | --- |
| Fit to current product | Strong: contracts, procurement, inventory and document workflows share tenant, identity, audit and transaction boundaries. | Weak-to-moderate: boundaries exist but core workflows still need atomic cross-domain decisions. |
| Data integrity | Strong: transactional writes and a single authority for tenant/audit rules. | More complex: distributed transactions, outbox, sagas and idempotent inter-service contracts become mandatory. |
| Security | Fewer service identities and network edges to harden initially. | More identities, mTLS/service authorization, secrets and network policies required. |
| Operability/cost | Lower operational burden for the current team and release maturity. | Higher deployment, observability and on-call costs. |
| Scale path | Horizontal API replicas with PostgreSQL, connection pooling, external encrypted document storage and a separately scalable worker where measurements justify it. | Useful later if a domain/worker needs independent scaling or release cadence demonstrated by metrics. |
| Decision | **Adopt now** | Defer until measured workload or team boundaries justify extraction. |

**Technology baseline retained:** FastAPI/Python API; current static Persian RTL JavaScript frontend; PostgreSQL 16 for multi-user production target; SQLite only for development and single-device portable use; versioned SQL migrations; encrypted document objects; a durable per-document write-intent ledger and reconciler. API-first, tenant-aware RBAC/RLS, immutable audit and transaction-scoped idempotency remain foundational.

**Production boundary:** SQLite/Windows Portable is not a substitute for PostgreSQL 16 and does not provide production multi-company concurrency. PostgreSQL, object storage durability, connection pooling, failover and worker scheduling require deployment-specific tests.

## Candidate 113 implementation delta

The document reconciler used per-intent leases and final lease-owner fencing, but transient filesystem I/O failures could escape before finalization and leave an intent leased until timeout. The `next_attempt_at` column existed but was not used for eligibility/backoff. Candidate 113 adds bounded exponential retry (5 seconds to 5 minutes), lease release restricted to the current owner, sanitized error codes, due-time filtering and batch ordering that gives unleased/expired work priority over currently leased rows. It adds SQLite and PostgreSQL CI tests but does not add a batch-wide idempotency key, a new migration or automatic deletion. See `DOCUMENT_RECONCILIATION_RECOVERY_CANDIDATE_113.md`.

## Standards and assurance applicability register

The versions below were checked against public standards-owner/project sources on **2026-12-16**. This is a project engineering baseline, not a declaration of conformance or certification.

| Standard / framework | Version checked | Applicability and implementation target | Current evidence status |
| --- | --- | --- | --- |
| OWASP ASVS | 5.0.0 stable | Primary requirement-level verification catalogue for web/API. Proposed target: Level 2 after risk/owner approval. | In Progress; no requirement-by-requirement assessment yet. |
| OWASP Top 10 | 2025 | Awareness/risk coverage for web app: access control, misconfiguration, supply-chain, crypto, injection, insecure design, auth, integrity, logging and exceptional-condition handling. | In Progress; not a substitute for ASVS or penetration testing. |
| OWASP API Security Top 10 | 2023 | API-specific BOLA/function/property access, resource consumption, sensitive business flows, SSRF and API inventory. | In Progress; endpoint-by-endpoint test matrix open. |
| NIST SSDF | SP 800-218 v1.1 Final; SP 800-218 Rev.1 v1.2 remains an Initial Public Draft in the latest NIST publication list checked | Secure development lifecycle, provenance, vulnerability handling and release evidence. Reassess when Rev.1 is finalized. | In Progress against final v1.1; draft 1.2 is monitor-only, not a final baseline. |
| NIST CSF | 2.0 (2024) | Organization-level Govern/Identify/Protect/Detect/Respond/Recover risk outcomes. | In Progress; organizational risk owner and target profile not yet baselined. |
| ISO/IEC 27001 | 2022, Edition 3 (with amendment noted by ISO) | Organization ISMS requirements; the product can provide evidence/support but cannot itself be “ISO 27001 certified.” | Not Assessed at operating-organization scope. |
| ISO/IEC 27002 | 2022, Edition 3 | Control guidance for access, cryptography, operations, incident handling, suppliers and continuity. | In Progress as control-design reference; no control applicability statement approved. |
| ISO/IEC 27701 | 2025, Edition 2; 2019 edition withdrawn | PIMS for PII controllers/processors; relevant because user, supplier and contract-contact data may be processed. Jurisdiction and controller/processor roles need confirmation. | In Progress for privacy design; legal applicability and PIMS assessment are open. |
| ISO/IEC 25010 | 2023, Edition 2 | Product-quality model for functional suitability, performance, compatibility, interaction, reliability, security, maintainability, flexibility and safety. | In Progress; measurable acceptance criteria are not yet mapped to all characteristics. |
| ISO/IEC 27034-1 | 2011, Edition 1; ISO record shows confirmed in 2022 | Application security lifecycle guidance. | In Progress as engineering guidance; not independently assessed. |
| WCAG | 2.2 Recommendation | Applicable to the web UI, especially keyboard operation, focus, target size, contrast, forms and authentication accessibility. | Not Tested for full conformance; automated + human audit required. |
| OpenAPI | Current project API contract | API description, schema and contract tests; version must be pinned in release tooling. | Implemented in part through FastAPI OpenAPI; generated schema review still required. |

## Iran / AFTA laboratory readiness

A mandatory AFTA certification requirement is **not inferred** from this codebase alone. Before choosing a laboratory or declaring applicability, the owner must identify the legal operator, customer sector, product distribution model, deployment/data classification and any procurement/security mandate. The official portal `https://arzyabi.ito.gov.ir/` could not be independently retrieved in this review session; therefore no current lab roster, fees, mandatory test scope, accreditation scope or certificate path is claimed. The industry-federation reference to that portal is historical and is not treated as a current regulatory instruction.

Readiness tasks, when the operator confirms the requirement: obtain current written guidance from the competent Iranian authority; confirm the approved lab and its exact scope in writing; prepare architecture/data-flow and threat models, secure installation guide, access/audit evidence, SBOM, backup/restore test, vulnerability reports, penetration-test evidence, remediation log and exact release hash. **Readiness work is not a certificate and does not guarantee lab acceptance.**

## Security and operations gaps to close

1. Run Candidate 112 and Candidate 113 PostgreSQL 16 tests in the connected GitHub Actions pipeline on the exact candidate commit; the local runtime does not have `psycopg`, `DATABASE_URL`, a PostgreSQL service or GitHub Actions access.
2. Run real Chromium E2E and full repository tests on the same immutable commit; attach artifacts and logs.
3. Perform SAST, SCA/dependency audit, secret scan, SBOM generation and DAST under an authorized scope; remediate and retest findings.
4. Independent architecture and penetration review, including tenant isolation, object-level/function-level authorization, upload/path controls, session/MFA, audit integrity, SSRF and exceptional storage/DB failure cases.
5. UAT, backup/restore and DR exercise, immutable off-host audit retention, monitoring/alerts, runbooks/rollback, PostgreSQL pooling/failover and load/soak for more than 500 users and 20+ companies.
6. Confirm data residency, retention/legal hold, privacy roles, contract-signature evidence requirements and the applicable Iranian/other jurisdictional requirements with the product owner/legal authority.

## Evidence discipline

- `Implemented` means code exists; `Tested` means the specified test passed; `Verified` means evidence was independently reviewed against criteria; `Independently Assessed` requires a competent third party; `Certified` requires a valid certificate for the exact scope. These states must never be conflated.
- Local SQLite results do not prove PostgreSQL concurrency, real-browser behavior, production load or certification.
- Candidate 113 is a local source candidate. No remote branch, PR, CI run, merge or production deployment is claimed.
