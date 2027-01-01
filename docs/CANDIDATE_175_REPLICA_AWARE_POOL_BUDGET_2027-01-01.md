# Candidate175 — Replica-aware PostgreSQL connection-pool budget input

**Date:** 2027-01-01  
**Project:** Holding_Smart_Project_v0.9.1  
**Parent:** Candidate174 \`c02cdb8f2a1e33dfceef472dce4071266e0eeb39\`  
**Scope:** Operator-input safety for the pre-deployment pool-budget guard; no runtime pool, database schema, or deployment topology changes.

## Finding

Candidate174 correctly evaluates the total number of API worker processes, but required operators to multiply the maximum replica count by workers per replica themselves. This manual step can silently understate the process count and therefore the deployment-wide maximum number of PostgreSQL connections.

## Change

The CLI now supports exactly one of two mutually exclusive input modes:

- \`--max-workers N\`: explicitly provide the total maximum API process count across all replicas (backward-compatible mode).
- \`--max-replicas R --workers-per-replica W\`: provide the maximum simultaneous replicas and maximum API processes per replica; the CLI calculates \`N = R × W\`.

The JSON output includes \`worker_topology\`, the selected input mode, and the derived total. Partial replica inputs, zero/negative topology values, booleans passed to the calculation API, and conflicting modes are rejected. The existing pool budget calculation, reserved connection allowance, exit codes and defaults remain unchanged.

## Example

For a deployment that can autoscale to three replicas with two API worker processes per replica, PostgreSQL \`max_connections=100\`, 20 non-API connections reserved, and a per-process pool maximum of 15:

\`\`\`bash
python -m scripts.validate_postgres_pool_budget \\
  --max-replicas 3 \\
  --workers-per-replica 2 \\
  --pool-min-size 2 \\
  --pool-max-size 15 \\
  --postgres-max-connections 100 \\
  --reserved-connections 20
\`\`\`

The CLI derives six API processes and 90 possible API connections. The available API budget is 80, so it returns exit code 1 and reports an overcommitted configuration. The operator does not need to calculate six manually.

## Validation boundary

Focused tests cover explicit-total compatibility, topology multiplication, missing/conflicting inputs, invalid values, JSON reporting and non-zero over-budget behavior. Full CI must run against this exact commit before this Candidate is considered verified.

The tool still does not discover or enforce the real autoscaling ceiling, inspect live PostgreSQL settings, account automatically for non-API clients, or prove runtime capacity. Deployment owners must enter the actual maximum replica and worker counts and reserve enough headroom for migrations, provisioners, maintenance, monitoring, background work and administration.

Candidate174's 250-user CI smoke remains a single TestClient process. This change does not claim 501+ user capacity, true multi-worker staging load, multi-hour soak, production readiness or GO-LIVE approval. GO-LIVE remains NO-GO until the remaining technical, security, legal/commercial UAT and organizational acceptance gates pass.
