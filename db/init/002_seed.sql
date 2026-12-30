-- Seeded depot reference data. Every value here is invented for the
-- workspace: reserved 555 phone numbers and fictional streets only.
-- Staff passwords are set by the desk at registration time, so the
-- seed carries roster rows with a disabled marker instead of secrets.

INSERT INTO depots (depot_id, name) VALUES
    ('example-city', 'Example City depot')
ON CONFLICT (depot_id) DO NOTHING;

INSERT INTO users (user_id, role, password, depot_id) VALUES
    ('dispatcher-1', 'dispatcher', 'set-at-registration', 'example-city'),
    ('dispatcher-2', 'dispatcher', 'set-at-registration', 'example-city'),
    ('driver-1', 'driver', 'set-at-registration', 'example-city'),
    ('driver-2', 'driver', 'set-at-registration', 'example-city'),
    ('driver-3', 'driver', 'set-at-registration', 'example-city'),
    ('auditor-1', 'auditor', 'set-at-registration', 'example-city')
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO shipments (
    shipment_id, phone, address, weight_kg, price_cents,
    legal_hold, personal_expires_at, driver_id, status
) VALUES
    ('SHP-001', '+1-555-0100-1000', '10 Depot Row, Example City',
     12.5, 7300, TRUE, 1699654400, NULL, 'created'),
    ('SHP-002', '+1-555-0101-1037', '13 Harbor Lane, Example City',
     4.25, 4100, FALSE, 1699740800, NULL, 'created'),
    ('SHP-003', '+1-555-0102-1074', '16 Quarry Road, Example City',
     22.0, 12900, FALSE, 1699827200, NULL, 'created'),
    ('SHP-004', '+1-555-0103-1111', '19 Signal Street, Example City',
     1.75, 2600, FALSE, 1699913600, NULL, 'created')
ON CONFLICT (shipment_id) DO NOTHING;
