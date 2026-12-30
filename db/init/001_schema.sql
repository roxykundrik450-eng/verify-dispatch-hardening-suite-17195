-- Dispatch desk schema for the depot database mirror.
-- Column lists match src/dispatch_hardening/pg_repository.py so the
-- in memory desk and the reporting database never drift apart.

CREATE TABLE IF NOT EXISTS depots (
    depot_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    timezone_label TEXT NOT NULL DEFAULT 'depot local time',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('dispatcher', 'driver', 'auditor')),
    password TEXT NOT NULL,
    depot_id TEXT REFERENCES depots (depot_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
    token_key TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    issued_at BIGINT NOT NULL,
    expires_at BIGINT,
    revoked_at BIGINT
);

CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions (user_id);
CREATE INDEX IF NOT EXISTS sessions_expiry_idx ON sessions (expires_at);

CREATE TABLE IF NOT EXISTS shipments (
    shipment_id TEXT PRIMARY KEY,
    phone TEXT,
    address TEXT,
    weight_kg DOUBLE PRECISION NOT NULL CHECK (weight_kg >= 0),
    price_cents BIGINT NOT NULL CHECK (price_cents >= 0),
    legal_hold BOOLEAN NOT NULL DEFAULT FALSE,
    personal_expires_at BIGINT,
    driver_id TEXT REFERENCES users (user_id),
    status TEXT NOT NULL DEFAULT 'created'
        CHECK (status IN ('created', 'assigned', 'in_transit',
                          'delivered', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS shipments_driver_idx
    ON shipments (driver_id, shipment_id);
CREATE INDEX IF NOT EXISTS shipments_status_idx
    ON shipments (status, shipment_id);
CREATE INDEX IF NOT EXISTS shipments_retention_idx
    ON shipments (personal_expires_at)
    WHERE personal_expires_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS assignments (
    assignment_id BIGSERIAL PRIMARY KEY,
    shipment_id TEXT NOT NULL REFERENCES shipments (shipment_id),
    driver_id TEXT NOT NULL REFERENCES users (user_id),
    issued_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    signature TEXT NOT NULL,
    CHECK (expires_at > issued_at)
);

CREATE INDEX IF NOT EXISTS assignments_shipment_idx
    ON assignments (shipment_id, issued_at DESC);

CREATE TABLE IF NOT EXISTS audit_entries (
    seq BIGINT PRIMARY KEY,
    at BIGINT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS audit_actor_idx ON audit_entries (actor, seq);
CREATE INDEX IF NOT EXISTS audit_action_idx ON audit_entries (action, seq);
CREATE INDEX IF NOT EXISTS audit_subject_idx
    ON audit_entries (subject, seq);

CREATE TABLE IF NOT EXISTS login_attempts (
    attempt_id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    attempted_at BIGINT NOT NULL,
    succeeded BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS login_attempts_user_idx
    ON login_attempts (user_id, attempted_at DESC);

CREATE TABLE IF NOT EXISTS login_locks (
    user_id TEXT PRIMARY KEY,
    locked_until BIGINT NOT NULL
);
