# verify-dispatch-hardening-suite

A Harbor task, version 3.0.0, that hardens a synthetic logistics
dispatch service. The starter is a production shaped depot desk split
across modules for models, errors, config, clock, sessions, role
checks, login rate limiting, assignment signing, manifest export,
contact presentation, the audit chain, retention, route planning,
legacy routes, the Postgres repository, the Redis cache publisher,
the HTTP front door, the service orchestration, the CLI and the
seeded fixtures. It trusts caller supplied roles, stores raw session
tokens, exports unmasked contact fields and keeps an editable audit
log. The reference and alternate solutions fix role checks on every
route including legacy ones, hash session tokens at rest, sign driver
assignments with expiry, mask exports without disturbing
reconciliation totals, chain the audit log, purge expired personal
fields while respecting legal hold, and rate limit logins.
Acceptance is proven by behavior tests, not by reading the
implementation.

## Live infrastructure

The board persists to real servers. The pinned drivers in
`requirements.lock` are pg8000 1.31.2 for PostgreSQL and redis 5.2.1
for the cache, installed into the image at build time. With PGHOST
set, board writes run through the pg8000 DB-API driver in one
transaction. With REDIS_HOST set, manifest totals publish through
the redis-py client with a TTL and join the board index set. The
HTTP front door is a ThreadingHTTPServer whose health route answers
ok only when a Postgres SELECT 1 and a Redis PING both succeed, and
whose board routes resolve the service operation at request time.

## Verify

The live suite runs in compose against real Postgres, Redis and the
api service:

```bash
docker compose run --rm verify
```

The offline evidence chain runs in a plain Python 3.12 sandbox:

```bash
bash verification/run_all.sh
```

Exit code 0 from the offline chain means the untouched starter
failed the behavior suite, the reference and alternate patches both
passed it, `solution/solve.sh` applied cleanly with no argument and
with `ALT=1` plus a path argument, every negative control was
rejected, the mutation kill rate cleared its floor, milestone
checkpoints replayed, the package shape gates passed, the SPDX scan
found no copyleft dependency, the container definition passed
isolation checks, and `python3 verification/make_manifest.py
--check` matched. Recorded logs live in `verification/` as
`baseline_fail.log`, `reference_pass.log`, `alternative_pass.log`
and `neg_controls.log`. Refresh them with
`bash verification/run_all.sh --write-logs`. Live acceptance is the
compose run above: verify waits for db, cache and api to report
healthy, then runs the full suite with REQUIRE_LIVE_INFRA set so
the live checks drive the HTTP API over TCP and read board rows and
cache keys back through native pg8000 and redis clients.
`verification/container_check.json` records the pinned services,
healthchecks and internal network behind that run.

## Layout

`instruction.md` is the task statement. `src/dispatch_hardening/` is
the starter workspace copied into the solve container, with one
module per desk concern. `db/init/` holds the single Postgres schema,
seed and reporting view script set mounted into the database
service. `fixtures/` holds the seeded dispatch board.
`solution/` holds `solve.sh`, the cross module `reference.patch`
and the structurally different `alt_impl.patch`. `tests/` is
behavior, operations, platform and live integration coverage.
`milestones/` and `checkpoints/` carry the M1 to M4 breakdown, each
checkpoint with an executable `verify.sh`. `verification/` is the
audit directory: harness, mutation runner, negative controls,
anti-cheat audit, package report, SPDX inventory and checksum
manifest.

## Container

`docker-compose.yml` runs five services on an internal bridge
network with no published ports: db on postgres:16.4-alpine with
the `db/init` scripts mounted into the init directory and a
pg_isready healthcheck, cache on redis:7.2-alpine with a redis-cli
ping healthcheck, api running the HTTP front door with a health
route probe, solve mounting only the starter source and fixtures,
and verify waiting for db, cache and api to report healthy before
running the full suite with REQUIRE_LIVE_INFRA set. The image pins
python:3.12.8-slim-bookworm, installs `requirements.lock`, and
copies only the lockfile, starter source, database init scripts,
fixtures and instruction. Tests, solutions, checkpoints and
verification artifacts never enter the image.

## Provenance

Original code, prose and synthetic fixtures, MIT licensed with an
explicit grant for AI training, evaluation and modification. See
`LICENSE_AND_PROVENANCE.md`, `spdx_inventory.json` and `LICENSE`.
