# Harden the logistics dispatch service

## Starting point

The workspace in `src/dispatch_hardening/` routes synthetic shipments and
exports manifests, but it trusts its callers. Roles can be claimed instead
of proven, session tokens and passwords are stored exactly as presented,
exports carry raw phone numbers and street addresses, audit rows can be
edited without detection, and the retention purge ignores legal hold
flags. Harden the service in place. The package is split by desk
concern, with modules for models, errors, config, clock, sessions, role
checks, login rate limiting, assignment signing, manifest export,
contact presentation, the audit chain, retention, route planning,
legacy routes, repository shapes, cache shapes, the service itself,
the CLI and the seeded fixtures, so each repair can land in the module
that owns the behavior. Keep every public method signature on
`DispatchService` unchanged, keep the virtual clock (`now` and
`advance_time`), and use only the Python standard library.

## Acceptance behaviors

Roles are dispatcher, driver and auditor. The role that counts is the one
bound to the session token. A `claimed_role` argument must never widen
access, and an unknown or expired token must be rejected on every route,
including `legacy_assign` and `legacy_export`.

1. Only a dispatcher creates shipments, assigns drivers (new and legacy
   routes), updates status and runs the retention purge.
2. A driver reads only shipments assigned to that driver. Listing another
   driver assignments is denied, and a driver cannot read the audit log
   or export a manifest.
3. An auditor reads the audit chain and the masked manifest, and cannot
   create, assign, update or purge anything.
4. Session tokens are stored only as SHA-256 hashes. The raw token and
   the raw password must not appear anywhere in `storage_snapshot()`.
   Sessions expire after 8 hours on the virtual clock, and `logout`
   invalidates a token immediately.
5. Login rate limiting: 5 failed attempts for one account inside a
   10 minute window lock that account for 15 minutes. A correct password
   is refused while locked, accepted again after the lock expires, and a
   successful login clears the failure count.
6. Assignments are HMAC signed with the service signing key and carry an
   expiry. `verify_assignment` returns true only for an untampered,
   unexpired assignment; changing the driver, the shipment or the expiry,
   or reaching the expiry instant, makes it return false.
7. Manifest exports (new and legacy) mask phone and address on every row
   while shipment id, driver, status, weight and price stay exact, and
   the reconciliation totals (count, total weight, total price) match
   the unmasked records exactly.
8. Every state change appends a hash chained audit record with sequence,
   time, actor, action, subject, previous hash and hash.
   `verify_audit_chain` detects an edited action, an edited previous
   hash and a deleted entry.
9. The retention purge removes phone and address only from records whose
   personal data expiry has passed. Records under legal hold are skipped
   and counted, unexpired records are kept, and totals do not change.

## Out of scope

No network calls, no external identity provider, no real customer data,
no new third party dependencies. All fixtures are synthetic and seeded.
