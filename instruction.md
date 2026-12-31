# Harden the logistics dispatch service

## Starting point

The workspace in `src/dispatch_hardening/` routes synthetic shipments
and exports manifests, but it trusts its callers. Roles can be claimed
instead of proven, session tokens and passwords are stored exactly as
presented, exports carry raw phone numbers and street addresses, audit
rows can be edited without detection, and the retention purge ignores
legal hold flags. Harden the service in place. The package is split by
desk concern, with modules for models, errors, config, clock, sessions,
role checks, login rate limiting, assignment signing, manifest export,
contact presentation, the audit chain, retention, route planning,
legacy routes, the Postgres repository, the Redis cache publisher, the
HTTP front door, the service itself, the CLI and the seeded fixtures,
so each repair can land in the module that owns the behavior. Keep
every public method signature on `DispatchService` unchanged and keep
the virtual clock (`now` and `advance_time`).

## Live infrastructure contract

The deployment is real, and the hardening must hold on it. The pinned
drivers in `requirements.lock` are pg8000 for PostgreSQL and redis for
the cache server, installed into the image at build time. When the
PGHOST environment variable is present, board writes go through the
pg8000 DB-API driver into PostgreSQL in one transaction: roster and
shipment rows upsert, assignment slips and audit entries append. When
REDIS_HOST is present, manifest totals publish through the redis-py
client with a TTL and join the board index set. Connections close in
finally blocks. The in memory repository and cache remain only for
local runs with no server configured.

The compose topology runs five services on an internal bridge network
with no published ports. The db service is postgres:16.4-alpine with
the single `db/init/` script set mounted into its init directory and a
pg_isready healthcheck. The cache service is redis:7.2-alpine with a
redis-cli ping healthcheck. The api service runs the HTTP front door
on port 8080 and reports healthy only when its health route answers.
The solve service mounts only the starter source and fixtures. The
verify service waits for db, cache and api to report healthy, then
runs the full suite with REQUIRE_LIVE_INFRA set, including live
integration checks that read rows back through native drivers.

The HTTP surface is JSON over a real TCP socket. The health route
reports ok only when a Postgres SELECT 1 and a Redis PING both answer
on configured servers. The login route exchanges a user id and
password for a session token. The shipments route intakes one
shipment, the assign route issues a driver slip, the
verify-assignment route checks a presented slip, the export route
pulls the manifest, and the audit route reads the day book with its
chain verdict. Mutating routes persist the board before answering.
Seeded synthetic accounts are dispatcher-1 with password
dispatcher-pass, driver-1 and driver-2 with password driver-pass,
and auditor-1 with password auditor-pass. The same role contract
below applies on every HTTP route, including any claimed role label
sent with the request.

## Acceptance behaviors

Roles are dispatcher, driver and auditor. The role that counts is the
one bound to the session token. A `claimed_role` argument must never
widen access, and an unknown or expired token must be rejected on
every route, including `legacy_assign` and `legacy_export`.

1. Only a dispatcher creates shipments, assigns drivers (new and
   legacy routes), updates status and runs the retention purge.
2. A driver reads only shipments assigned to that driver. Listing
   another driver assignments is denied, and a driver cannot read the
   audit log or export a manifest.
3. An auditor reads the audit chain and the masked manifest, and
   cannot create, assign, update or purge anything.
4. Session tokens are stored only as hashes. The raw token and the raw
   password must not appear anywhere in `storage_snapshot()`. Sessions
   expire after 8 hours on the virtual clock, and `logout`
   invalidates a token immediately.
5. Login rate limiting: 5 failed attempts for one account inside a
   10 minute window lock that account for 15 minutes. A correct
   password is refused while locked, accepted again after the lock
   expires, and a successful login clears the failure count.
6. Assignments are signed with the service signing key and carry an
   expiry. `verify_assignment` returns true only for an untampered,
   unexpired assignment; changing the driver, the shipment or the
   expiry, or reaching the expiry instant, makes it return false.
7. Manifest exports (new and legacy) mask phone and address on every
   row while shipment id, driver, status, weight and price stay
   exact, and the reconciliation totals (count, total weight, total
   price) match the unmasked records exactly.
8. Every state change appends a hash chained audit record with
   sequence, time, actor, action, subject, previous hash and hash.
   `verify_audit_chain` detects an edited action, an edited previous
   hash and a deleted entry.
9. The retention purge removes phone and address only from records
   whose personal data expiry has passed. Records under legal hold
   are skipped and counted, unexpired records are kept, and totals do
   not change.

## Dependencies and scope

Use the Python standard library plus the two pinned drivers already
declared in `requirements.lock`. No new third party dependencies, no
external identity provider, no real customer data. All fixtures are
synthetic and seeded, and the only network traffic is to the compose
Postgres, Redis and api services on the internal network.
