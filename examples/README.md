# Examples

Run the starter smoke path with `PYTHONPATH=src python3 -B -m
dispatch_hardening`. It probes Postgres and Redis when PGHOST and
REDIS_HOST are set, persists the board snapshot, and reads the HTTP
health route back from a real socket. Serve the HTTP front door
with `PYTHONPATH=src python3 -B -m dispatch_hardening serve --port
8080`, or run the whole live topology with `docker compose run
--rm verify`. It seeds four synthetic shipments, assigns one
driver and prints manifest totals as JSON. Add `--format text` for
counter text or `--count 12` for the full seeded board. The seeded
fixture file is `fixtures/dispatch_seed.json`;
regenerating it from `dispatch_hardening.fixtures.synthetic_shipments`
with seed 17195 reproduces the recorded digest byte for byte.
