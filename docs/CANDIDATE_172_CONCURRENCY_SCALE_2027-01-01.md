# Candidate172 — concurrency and tenant-isolation validation
**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Base:** Candidate171 checkpoint commit `da5a6f90985548b7b734f556288c2d09bf26bb0a`

## Implemented test-harness changes
- The PostgreSQL multi-user test accepts a controlled range of 2–600 independent authenticated identities and company scopes.
- Per-phase timeout is configurable through `HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS` (30–300 seconds; default 180 seconds); the barrier timeout is capped at 60 seconds.
- Client-side latency records P50, P95 and P99 for login, contract create, supplier create and cross-tenant denial.
- The test snapshots the process-local connection pool and reads PostgreSQL `max_connections`; it asserts that pool max size does not exceed the PostgreSQL connection ceiling and that observed pool connections stay within the configured pool bound.
- Every identity is scoped to one separate company; the test concurrently authenticates, creates one contract and supplier per user, denies cross-tenant contract/supplier reads with HTTP 403, and then confirms each identity can read only its own records.

## Verified 250-user PostgreSQL run
[CI #1873 / run 53049847073](https://github.com/tanyasony1404-max/Holding_Smart_Project_v0.9.1/actions/runs/53049847073) executed the 250-user concurrency profile on PostgreSQL 16 successfully on commit `1e203856fa03cc8738b006c0610ab75520430d67`.
- 250 authenticated users / 250 independent companies.
- 250 contract creates + 250 supplier creates = 500 successful writes.
- 500 cross-tenant read attempts denied with HTTP 403.
- Pool max_size=30; observed pool connections=30; PostgreSQL max_connections=100; requests_waiting snapshot=0.
- P50/P95/P99 milliseconds:
  - Login: 2454.71 / 4043.16 / 4075.07
  - Contract create: 1392.88 / 1469.02 / 1473.82
  - Supplier create: 933.74 / 1294.86 / 1342.42
  - Cross-tenant denial: 1669.00 / 1734.72 / 1745.58

The 250-user profile is a smoke/load gate on a single-process test application with a bounded process-local pool; it is not a multi-process production topology certification or multi-hour soak.

## Test profiles
Run only against a disposable PostgreSQL test database or isolated staging with synthetic data. Never run these profiles against production. The CI workflow is configured for the 250-user profile. For staging tests, set the profile explicitly.

250-user profile:
```bash
HOLDING_SMART_CONCURRENCY_TEST_ENABLED=true \
HOLDING_SMART_CONCURRENT_USERS=250 \
HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS=180 \
HOLDING_SMART_DB_POOL_MAX_SIZE=30 \
HOLDING_SMART_DB_POOL_MAX_WAITING=500 \
HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS=20 \
pytest -s -q tests/test_postgres_multi_user_concurrency.py
```

501-user extended profile (supported by the test harness; not yet executed):
```bash
HOLDING_SMART_CONCURRENCY_TEST_ENABLED=true \
HOLDING_SMART_CONCURRENT_USERS=501 \
HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS=240 \
HOLDING_SMART_DB_POOL_MAX_SIZE=30 \
HOLDING_SMART_DB_POOL_MAX_WAITING=500 \
HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS=20 \
pytest -s -q tests/test_postgres_multi_user_concurrency.py
```

## Validation status and evidence boundary
- Candidate172 exact 100-user CI run #1872 passed 5/5 jobs; its test result was 100 users, 200 successful writes and 200 cross-tenant denials.
- The 250-user PostgreSQL concurrency step passed in CI #1873. The complete CI #1873 Windows and Linux jobs were still running at the time of this checkpoint; use the workflow run for final overall status.
- The test harness now supports 501 users, but 501+ has not been run. A 501-user test is still required to demonstrate the stated target of more than 500 users.
- Local execution of PostgreSQL tests was unavailable in this ChatGPT runtime because Docker/PostgreSQL/psycopg are not installed. This is not a project test failure; GitHub Actions PostgreSQL 16 is the execution environment used for the verified test above.
- The 250-user run used one test application process; real multi-worker deployment behavior, network ingress/load balancer behavior and multi-hour soak remain unverified.

## Deployment sizing note
Pool maximum is per API worker process. Deployment-wide possible API connections are approximately `worker_count × pool_max_size`; reserve PostgreSQL headroom for migration, maintenance, monitoring and other clients. A multi-hour soak with production-like CPU/RAM, traffic mix, worker count, network and PostgreSQL settings remains mandatory.

`GO-LIVE = NO-GO` pending 501+ staging load/soak, production topology sizing, independent security review, SSO/MFA, TLS/KMS/secret lifecycle, backup/restore/DR, quarantine retention, Persian legal/commercial UAT, accessibility and organizational sign-off. Overall progress remains `NOT CERTIFIED` until an approved weighted WBS and release baseline exist.
