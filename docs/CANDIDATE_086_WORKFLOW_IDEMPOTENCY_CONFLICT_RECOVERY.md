# Candidate 086 — workflow idempotency conflict recovery

Date: 2026-12-13

## Problem

The submit-for-approval, approval-decision and archive controls already send durable Idempotency-Key values. However, the dashboard retained a pending key after an HTTP 409 from the authoritative server. A later retry could remain blocked by a key whose request fingerprint belonged to an older contract version or a now-invalid lifecycle precondition.

The UI must distinguish a definitive server conflict from an uncertain transport failure:
- HTTP 409 means the server rejected the attempted state transition or idempotency fingerprint; release only that operation's pending key.
- Network failures, timeouts and 5xx responses remain uncertain; keep the key so the same committed operation can be safely replayed.

## Implementation

- Track the exact pending workflow scope for submit, approval decision and archive operations.
- On HTTP 409 only, clear the matching operation key; do not clear another company, contract, stage or action.
- Preserve the key for all other errors, including lost responses and server errors.
- Preserve the existing authoritative server checks: approval sequence, current contract version, independent signature review and database archive guards are unchanged.
- Add a Node behavior test for key stability, per-stage isolation, changed fingerprint rotation, reload persistence and scoped clearing.
- Add test assertions that all three workflow actions set their scope and only the active scope is cleared on HTTP 409.

## Release boundary

This is a user-interface recovery fix only. It does not relax business rules or change database/approval/archive semantics. Candidate 086 is stacked on Candidate 085 and must pass all CI jobs and independent review before merge.
