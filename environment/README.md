# Environment

The solve image is pinned to `python:3.12.8-slim-bookworm` and built
from the repository root `Dockerfile`. The build installs the pinned
drivers in `requirements.lock` (pg8000 for PostgreSQL, redis for the
cache server) and copies only the lockfile, the starter workspace,
the database init scripts, the seeded fixtures in
`fixtures/dispatch_seed.json` and the instruction. Tests, solutions,
checkpoints, audit and verification artifacts stay outside the solve
container. Compose runs five services on an internal bridge network:
db, cache, api, solve and verify. The api service runs the HTTP
front door, solve mounts only the starter source and fixtures, and
verify waits for db, cache and api health before running the full
suite with REQUIRE_LIVE_INFRA set.
