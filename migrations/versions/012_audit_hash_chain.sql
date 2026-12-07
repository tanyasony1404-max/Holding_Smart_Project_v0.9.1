-- Add a per-company SHA-256 audit event chain.
-- Existing records remain unchanged and are reported as legacy (unchained).
ALTER TABLE audit_events ADD COLUMN previous_hash TEXT;
ALTER TABLE audit_events ADD COLUMN event_hash TEXT;

COMMENT ON COLUMN audit_events.previous_hash IS
    'SHA-256 digest of the preceding chained event for this company; zero-hash genesis for first event';
COMMENT ON COLUMN audit_events.event_hash IS
    'SHA-256 digest over immutable audit event fields and previous_hash';
