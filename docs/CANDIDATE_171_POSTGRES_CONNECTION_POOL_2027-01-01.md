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
