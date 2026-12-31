# Candidate173 — PostgreSQL concurrency pool telemetry
**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Base:** Candidate172 commit `7346e76983aa6219c3824c1cecf3397ad21ffbbf`

## Change
The PostgreSQL multi-user concurrency harness now samples process-local pool pressure during each simultaneous phase rather than relying only on a final pool snapshot.

The sampler:
- samples `postgres_pool_stats()` every 20 ms while the simultaneous phase is running;
- captures login, contract creation, supplier creation and cross-tenant denial as separate phases;
- records sample count, peak observed open connections, peak observed queued requests, request-counter delta and pool-error-counter delta;
- verifies that samples were collected and observed connections did not exceed the configured process-local pool maximum;
- adds the per-phase pool telemetry to pytest properties and the structured `POSTGRES_MULTI_USER_CONCURRENCY` output.

## Interpretation
The 20 ms sampler is observational telemetry, not a complete trace: a shorter spike may occur between samples. `peak_requests_waiting` is therefore the highest queue depth observed at a sample, not a mathematical upper bound. Pool limits and PostgreSQL `max_connections` are still checked separately. Pool capacity is per application process; deployment-wide possible connections depend on the number of workers and other database clients.

## Verification
This change must pass the PostgreSQL 16 integration job and the full CI workflow before it is considered validated. A passing CI run on the existing 250-user profile demonstrates the telemetry works at 250 concurrent synthetic identities; it does not certify a production multi-worker deployment.

## 501-user staging run
Run only against a disposable PostgreSQL test database or isolated staging environment with synthetic accounts/data. Never run against production.

```bash
HOLDING_SMART_CONCURRENCY_TEST_ENABLED=true \
HOLDING_SMART_CONCURRENT_USERS=501 \
HOLDING_SMART_CONCURRENCY_PHASE_TIMEOUT_SECONDS=240 \
HOLDING_SMART_DB_POOL_MAX_SIZE=30 \
HOLDING_SMART_DB_POOL_MAX_WAITING=500 \
HOLDING_SMART_DB_POOL_TIMEOUT_SECONDS=20 \
pytest -s -q tests/test_postgres_multi_user_concurrency.py
```

The test harness supports up to 600 users. This document does not claim that a 501-user run has happened; record the exact host topology, worker count, database limits, CI/run identifier and raw telemetry before marking the >500-user target complete.

## Release boundary
A successful automated 250-user CI smoke is not GO-LIVE approval. Multi-worker staging load, 501+ users, multi-hour soak, sizing, independent security review, SSO/MFA, TLS/KMS and secret lifecycle, backup/restore/DR, Persian legal/commercial UAT, accessibility and organizational sign-off remain separate release gates.
