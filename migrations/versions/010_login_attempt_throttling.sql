-- Persistent, pseudonymous login throttling for the runtime application role.
-- The application stores HMAC-SHA256 identifiers, never raw email addresses or IPs.
CREATE TABLE auth_login_throttle (
    key_hash TEXT PRIMARY KEY CHECK (key_hash ~ '^[0-9a-f]{64}$'),
    failed_attempts INTEGER NOT NULL CHECK (failed_attempts >= 0),
    window_started_at BIGINT NOT NULL,
    locked_until BIGINT NOT NULL DEFAULT 0,
    updated_at BIGINT NOT NULL
);
CREATE INDEX ix_auth_login_throttle_updated
    ON auth_login_throttle(updated_at);

REVOKE ALL ON TABLE auth_login_throttle FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE auth_login_throttle TO holding_app;
