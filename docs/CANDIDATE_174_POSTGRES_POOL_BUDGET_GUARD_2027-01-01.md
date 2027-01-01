# Candidate174 — Deployment-wide PostgreSQL pool budget guard

**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Scope:** Pre-deployment sizing validation; no database schema or runtime pool defaults changed.

## Problem
The API PostgreSQL pool is process-local. The existing per-process check that \`pool_max_size <= PostgreSQL max_connections\` does not prove that the aggregate of all API workers/replicas fits the database connection limit. For example, three API workers with \`pool_max_size=30\` can open up to 90 application connections; with PostgreSQL \`max_connections=100\` and 20 connections reserved for migrations, administration, monitoring and other clients, the safe API budget is 80. That topology is overcommitted by 10.

## Implemented guard
\`scripts/validate_postgres_pool_budget.py\` calculates the aggregate minimum and maximum connections for the configured maximum worker count and compares the maximum against \`postgres_max_connections - reserved_connections\`. It is a standard-library-only CLI; it does not connect to the database, read secrets, change PostgreSQL settings, or tune the application automatically. It exits nonzero when the requested topology exceeds its connection budget.

The \`--max-workers\` value MUST equal the real maximum concurrently running API processes, including the configured autoscaling ceiling and all replicas sharing this database. Do not enter the number of machines if each machine starts multiple worker processes. \`--reserved-connections\` must account for all non-API connections, including migrations, account provisioning, maintenance, monitoring, background jobs and administrative sessions.

## Examples

A deployment with two API workers, each configured for a pool of 2–30 connections, a PostgreSQL limit of 100 and 20 reserved connections fits: 60 maximum API connections against an 80-connection API budget, leaving 20 connections of headroom.

\`\`\`bash
python -m scripts.validate_postgres_pool_budget \\
  --max-workers 2 \\
  --pool-min-size 2 \\
  --pool-max-size 30 \\
  --postgres-max-connections 100 \\
  --reserved-connections 20
\`\`\`

Three workers at 30 connections each do not fit the same database budget (90 requested versus 80 available); the script returns exit code 1:

\`\`\`bash
python -m scripts.validate_postgres_pool_budget \\
  --max-workers 3 \\
  --pool-min-size 2 \\
  --pool-max-size 30 \\
  --postgres-max-connections 100 \\
  --reserved-connections 20
\`\`\`

## Validation boundary
Unit tests cover valid configurations, exact-fit boundaries, overcommitted worker counts, invalid inputs, CLI JSON output and exit codes. This is a deterministic sizing calculation, not a live database load test and not a substitute for observing connection usage in the target environment. It cannot discover the actual autoscaling ceiling; deployment owners must provide and enforce that value in their release pipeline.

Candidate173's verified 250-user concurrency test remains a one-process TestClient smoke. No 501+ user run, real multi-worker staging load, or multi-hour soak is claimed by this utility. GO-LIVE remains NO-GO until those tests and the independent security, SSO/MFA, TLS/KMS, backup/restore/DR, commercial/legal UAT, accessibility and organizational acceptance gates pass.
