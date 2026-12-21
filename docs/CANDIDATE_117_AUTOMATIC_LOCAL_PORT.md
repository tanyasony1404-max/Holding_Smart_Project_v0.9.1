# Candidate 117 — Automatic localhost port allocation for Windows test builds

Date: 2026-12-21
Project: `Holding_Smart_Project_v0.9.1`
Baseline: Candidate 116 head `369000abc48ba7b8a486cb1c1ef3216e6a124523`
Parent work: Draft PR #129 (Candidate 116; this branch is intentionally stacked on its head).

## Purpose

Close the previously recorded local-test usability gap: Windows source and portable launchers must not assume TCP port 8000 is free. The application must remain loopback-only and must tell the user the actual address selected.

## Implementation

- `scripts/windows_portable_entry.py` now defaults to port 0. Uvicorn binds the socket; the launcher reads the actual port from that already-bound socket, prints Dashboard and API docs URLs, and passes the same socket to the server. This avoids a check-then-bind race.
- The Windows source launcher and portable PowerShell launcher pass `--port 0`.
- The host restriction remains loopback-only. Invalid ports outside 0..65535 are rejected.
- The Windows portable guide and README now instruct users to open the printed Dashboard URL rather than assuming port 8000.
- `tests/test_windows_portable_entry.py` verifies OS-assigned port reporting, default port zero, loopback restriction and port-range validation.
- Windows CI now deliberately occupies 127.0.0.1:8000 during both source-launcher and portable-EXE smoke tests. It parses the reported dynamic address and checks that it is not 8000, then tests authenticated health, Dashboard HTML and OpenAPI routes.

## Scope and compatibility

- No database migration, schema change, business-process change or external data connector is introduced.
- The portable package remains a single-machine SQLite/local-loopback development and demo build; it is not the multi-user production deployment.
- Candidate 116's version-pinned signature evidence and archive-readiness work remains the baseline and is not replaced by this candidate.

## Verification

- Before porting the change onto Candidate 116, the launcher unit suite passed 4/4 locally, and the focused contracts/commercial regression tests passed 29/29 on the earlier checkout. Those local results are not a substitute for Candidate 117's full CI.
- The first CI attempt exposed a test-harness defect: PowerShell returned null while the redirected stdout file was still empty, and the polling regex threw before the server log was ready. The workflow now initializes an empty string and only replaces it when captured content is non-null.
- Candidate 117 CI (Linux/SQLite, Windows smoke/portable build, PostgreSQL 16 and Chromium where configured by the baseline workflow) is the required acceptance gate. Do not merge or publish this candidate until all required checks pass.

## Continuing release gates

The system remains development/pre-pilot. Production use remains NO-GO pending independent security review and penetration testing, SSO/MFA and account recovery, production TLS/reverse proxy and secrets, external immutable audit retention/anchors, encrypted off-site backups/key rotation and DR drills, representative concurrency/load/soak for 20+ companies and 500+ users, browser/business UAT, operational monitoring/runbooks, and deployment rehearsal.

## Source and data governance boundary

The saved R135/R138/R136/R225/R226 evidence does not establish actual source systems or named data owners: the current intake snapshot has 22/22 dataset rows blocked or unverified, all nine G0-G8 gates pending, 10/10 endpoints disabled, and 0/20 commercial KPIs certified. These statements describe the reviewed records only; they do not prove that the organization has no such systems or data. No source integration or official KPI calculation is promoted by Candidate 117.

## Status at branch creation

- Branch: `feature/candidate-117-windows-auto-port-2026-12-21`
- Base: Candidate 116 head `369000abc48ba7b8a486cb1c1ef3216e6a124523`
- CI: pending.
- Merge: not performed.
