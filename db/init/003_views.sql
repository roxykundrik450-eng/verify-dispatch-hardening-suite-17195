-- Reporting views and follow up migrations for the dispatch desk.
-- The manifest view keeps operational columns exact for finance
-- reconciliation while contact columns are presented in short form.

ALTER TABLE users ADD COLUMN IF NOT EXISTS salt TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;
ALTER TABLE shipments ADD COLUMN IF NOT EXISTS zone TEXT;
ALTER TABLE audit_entries ADD COLUMN IF NOT EXISTS recorded_at
    TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE OR REPLACE VIEW manifest_rows AS
SELECT
    shipment_id,
    driver_id,
    status,
    weight_kg,
    price_cents,
    CASE
        WHEN phone IS NULL THEN NULL
        ELSE '***-***-' || RIGHT(REGEXP_REPLACE(phone, '[^0-9]', '', 'g'), 4)
    END AS phone,
    CASE WHEN address IS NULL THEN NULL ELSE '***' END AS address
FROM shipments;

CREATE OR REPLACE VIEW manifest_totals AS
SELECT
    COUNT(*) AS count,
    COALESCE(SUM(weight_kg), 0) AS total_weight_kg,
    COALESCE(SUM(price_cents), 0) AS total_price_cents
FROM shipments;

CREATE OR REPLACE VIEW driver_assignment_counts AS
SELECT driver_id, COUNT(*) AS assigned_count,
       COALESCE(SUM(weight_kg), 0) AS total_weight_kg
FROM shipments
WHERE driver_id IS NOT NULL
GROUP BY driver_id;

CREATE OR REPLACE VIEW retention_due AS
SELECT shipment_id, legal_hold, personal_expires_at
FROM shipments
WHERE personal_expires_at IS NOT NULL
  AND (phone IS NOT NULL OR address IS NOT NULL);

CREATE OR REPLACE VIEW audit_chain_links AS
SELECT
    seq,
    actor,
    action,
    subject,
    prev_hash,
    LAG(hash) OVER (ORDER BY seq) AS expected_prev_hash,
    hash
FROM audit_entries;

CREATE INDEX IF NOT EXISTS shipments_zone_idx
    ON shipments (zone, shipment_id);
