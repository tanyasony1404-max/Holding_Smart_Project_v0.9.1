# Candidate171 — PostgreSQL connection pooling and bounded request queue

**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Parent:** Candidate170 commit 691ca248433efab9b49f72d55f66cf6d61a9688a

## Finding

Candidate170 passed PostgreSQL 16 concurrency smoke tests at 25 and 50 users. Source review found that each API request previously created a new psycopg connection and closed it after the operation. This coupled connection churn to request concurrency and was not an adequate basis for claiming safe 500+ user capacity.

## Changes

- Install psycopg[binary,pool] and use one bounded ConnectionPool per API process.
- Defaults per API process: minimum 2 connections, maximum 30, at most 500 queued waiters, and 20-second acquisition timeout. Values are validated.
- Keep explicit provisioning/maintenance URLs on isolated direct connections.
- Return pooled connections after commit/rollback; discard a connection if safe return fails.
- Close the pool through the ASGI lifespan on normal shutdown and startup failure.
- Map pool exhaustion to HTTP 503, error code database_pool_exhausted and Retry-After: 2. Writes are not automatically replayed.
- Expose pool configuration in Compose and .env.example.
- Add unit tests for configuration bounds and connection return/rollback, plus a PostgreSQL integration test for reuse and bounded size.
- Capacity is per worker process: aggregate potential connections = worker count × pool max. Reserve headroom for migrations, maintenance, administration and other clients.

## Validation boundary

Candidate171 has no exact-head CI result yet. Parent Candidate170 CI #1860 was 5/5 successful, including PostgreSQL 16, 50-user concurrency smoke, Windows Portable, Browser E2E and OCR engine smoke. Candidate171 requires a fresh exact-head full CI and repeat concurrency testing at 50 and 100 users.

A 30-connection pool is a bounded starting configuration, not proof that a production service can support 500 active requests or a production SLA. Actual worker topology, PostgreSQL max_connections, traffic mix, P95/P99, wait/timeout metrics and multi-hour soak must be measured in staging.

**GO-LIVE = NO-GO** pending exact-head CI, 100/500+ user load and soak, independent security review, backup/restore/DR, TLS/KMS/SSO/MFA, business UAT and organizational approval.


## Final exact-head verification — CI #1868

The exact tested HEAD is `58c9ae8ca8c5264150915852b3f959f869ce6321`. GitHub Actions run #1868 / ID `53045871377` completed **SUCCESS, 5/5 jobs**.

- PostgreSQL 16 integration and explicit pool reuse/bounds test: PASS.
- 100 authenticated users / 100 companies: 100 contract creates and 100 supplier creates succeeded; 200 cross-tenant reads were denied with HTTP 403.
- P50/P95 ms: login 1322.91/1887.20; contract create 690.48/766.27; supplier create 548.58/718.95; cross-tenant denial 614.12/680.16.
- Full pytest, Docker build, PostgreSQL Compose smoke, ClamAV clean/EICAR live smoke, hardened OCR worker runtime, Windows SQLite/launcher/Portable EXE/out-of-checkout smoke/guided installer, Browser E2E and OCR engine smoke: PASS.
- Exact-run GitHub artifacts: source bundle 18361434903; Windows Portable 18362762657; source manifest 18363625576 (expires 2027-01-30).
- Downloaded source ZIP CRC passed and all 290 manifest entries matched; Portable ZIP CRC passed and all 1,521 SHA256SUMS entries matched.
- Source ZIP SHA-256: `633bb3a11099f7bff45cb0ab5cf2962b767187a8d45ed6d8b96cf095223d899d`.
- Windows Portable ZIP SHA-256: `c3206f590ae5691e26879dd2e77bf1611f5134ba675f81d432c4afbd8ab01944`.
- The Dropbox Paper handover record is stored; binary ZIPs remain downloadable artifacts and are not claimed as uploaded to Dropbox.
- PR #172 remains Draft/Open/Unmerged; main is unchanged.

**Release boundary:** 100-user CI smoke is verified, but 500+ capacity/soak is not. GO-LIVE remains NO-GO pending staging load/soak, independent security review, backup/restore/DR, TLS/KMS/SSO/MFA, Persian legal/commercial UAT and organizational approval. Overall project progress remains NOT CERTIFIED without an approved weighted WBS.
