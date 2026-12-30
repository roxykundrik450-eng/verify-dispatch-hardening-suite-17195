# Examples

Run the starter smoke path with `PYTHONPATH=src python3 -m
dispatch_hardening`. It seeds four synthetic shipments, assigns one
driver and prints manifest totals as JSON. Add `--format text` for
counter text or `--count 12` for the full seeded board. The seeded
fixture file is `environment/fixtures/dispatch_seed.json`;
regenerating it from `dispatch_hardening.fixtures.synthetic_shipments`
with seed 17195 reproduces the recorded digest byte for byte.
