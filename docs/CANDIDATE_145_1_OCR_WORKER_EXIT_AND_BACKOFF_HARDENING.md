# Candidate145.1 — OCR worker process exit and polling backoff hardening — 2026-12-25

## Defect

The OCR worker CLI previously returned process exit code 0 for every `--once` result, including a job result whose status was `failed`. A scheduler or service manager could therefore record a failed OCR job as a successful invocation. In polling mode, a failed job did not sleep, so a persistent engine/configuration problem could cause repeated immediate claims and excessive CPU/log activity.

## Correction

- `--once` returns 0 for `completed` and `idle`, 1 for `failed`, and 2 for an unexpected worker status.
- Polling mode continues immediately after `completed`, sleeps for the configured interval after `idle` or `failed`, and terminates with exit code 2 for an unknown status.
- The worker's persisted job state/error-code behavior is unchanged; no retries, lease changes, or OCR results are synthesized.

## Regression tests

`tests/test_run_document_ocr_worker.py` verifies one-shot exit codes for completed/idle/failed results, polling backoff after failure, and fail-closed handling of an unexpected result status.

## Scope and evidence

This is a Candidate145.1 follow-up on Candidate145 exact head `f36be1e41d5206da8c9373b7e75cce7dcd3efc52`. The change is limited to the OCR worker CLI, isolated CLI regression tests, README operational instructions and this note. It is proposed in a separate draft pull request stacked on PR #161. The new exact-head CI matrix must pass before merge or release; no production readiness or GO-LIVE claim is made.
