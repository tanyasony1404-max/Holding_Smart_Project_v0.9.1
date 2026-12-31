# Candidate172 — concurrency and tenant-isolation test harness expansion
**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Base:** Candidate171 checkpoint commit `da5a6f90985548b7b734f556288c2d09bf26bb0a`

## Implemented test-harness changes
- The PostgreSQL multi-user test accepts a controlled range of 2–500 independent identities/companies instead of 2–100.
- Per-phase timeout is configurable through `HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS` (30–300 seconds; default 180 seconds); the barrier timeout is capped at 60 seconds.
- Client-side latency now records P50, P95 and P99 for login, contract create, supplier create and cross-tenant denial phases.
- The test snapshots the process-local connection pool and reads PostgreSQL `max_connections`; it asserts that pool max size does not exceed the PostgreSQL connection ceiling and that observed pool connections stay within the configured pool bound.
- The test continues to create one authenticated identity per company, concurrently logs in, creates one contract and one supplier per identity, denies cross-tenant contract/supplier reads with HTTP 403, and then confirms each user can read only its own records.

## Test profiles
Run only against a disposable PostgreSQL test database or an isolated staging environment with synthetic data. Do not run the 500-user profile against a production database.

250-user staged smoke:
```bash
HOLDING_SMART_CONCURRENCY_TEST_ENABLED=true \
HOLDING_SMART_CONCURRENT_USERS=250 \
HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS=180 \
HOLDING_SMART_DB_POOL_MAX_SIZE=30 \
HOLDING_SMART_DB_POOL_MAX_WAITING=500 \
HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS=20 \
pytest -s -q tests/test_postgres_multi_user_concurrency.py
```

500-user extended smoke:
```bash
HOLDING_SMART_CONCURRENCY_TEST_ENABLED=true \
HOLDING_SMART_CONCURRENT_USERS=500 \
HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS=240 \
HOLDING_SMART_DB_POOL_MAX_SIZE=30 \
HOLDING_SMART_DB_POOL_MAX_WAITING=500 \
HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS=20 \
pytest -s -q tests/test_postgres_multi_user_concurrency.py
```

## Evidence and limits
- Local Python compilation of the modified test passed.
- Local execution could not run the PostgreSQL test because `psycopg` is not installed in this runtime; pytest collected no runnable test and exited with code 5. This is not a PASS result.
- The inherited CI workflow was not changed in this candidate, so its automatic concurrency profile remains 100 users. The 250/500 commands above are supported profiles, not completed 250/500 test results.
- Exact-head GitHub CI for this branch must pass before accepting the test-harness code. A 100- or 250-user smoke is not production capacity certification.

## Deployment sizing note
The configured pool maximum is per application worker process. Deployment-wide possible API connections are approximately `worker_count × pool_max_size`; reserve additional PostgreSQL headroom for maintenance, migrations, monitoring and other clients. A multi-hour soak with production-like network, CPU/RAM, traffic mix, worker count and PostgreSQL settings is still required.

`GO-LIVE = NO-GO` pending 500+ user staging load/soak, independent security review, SSO/MFA, TLS/KMS/secret lifecycle, backup/restore/DR, Persian legal/commercial UAT and organizational approval. Overall progress remains `NOT CERTIFIED` until an approved weighted WBS and release baseline exist.
