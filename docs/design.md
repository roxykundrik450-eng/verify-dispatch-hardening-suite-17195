# Design notes

The verifier is behavior first. Tests drive `DispatchService` through
its public methods with a virtual clock, so expiry, lockout and
retention boundaries are exact rather than sleep based. The starter
passes the happy path characterization and operations tests and fails
the hardening tests, which gives the oracle contrast: a submission
that changes nothing cannot pass, and two structurally different
hardened implementations can.

The starter is split by desk concern so the repair lands where the
behavior lives. Identity sits in `session_store`, `auth_rbac` and
`rate_limiter`; slips in `assignment_signer`; contact presentation in
`pii_masker` and `manifest_exporter`; the day book in `audit_chain`;
aged contact fields in `retention_policy`; partner routes in
`legacy_endpoints`. Route planning, repository SQL shapes, cache key
shapes, settings, the clock and record shapes carry the operational
weight a real depot desk would have, and the operations tests pin
that behavior down so a hardening pass cannot break the board.

Route coverage is the central trap. Legacy assign and export
endpoints share internals with the new routes in the starter, so a
fix that only guards the new surface still leaks through the legacy
one. The negative controls in `verification/run_neg_controls.py`
encode that failure mode, plus masking that breaks reconciliation
totals, a purge that ignores legal hold, raw storage of session keys
and passwords, and slip or day book checks that always pass. Each
one must be rejected by the suite.

Masking and totals are checked together on purpose: an export that
hides contact fields by dropping rows or zeroing money would look
private and still be wrong for reconciliation. The audit chain is
checked by tampering with copies of real entries, so a chain that
only verifies itself cosmetically does not survive.

The deployment shape mirrors the desk: Postgres holds the board
tables, Redis holds short lived board summaries with a TTL, and the
api service exposes the board over HTTP on the same internal
network. The repository module connects through the pg8000 DB-API
driver and the cache module through the redis-py client whenever
PGHOST and REDIS_HOST are configured, so the live integration checks
read back real rows and real keys. The HTTP handlers resolve the
service operation at request time, which keeps the hardened code in
the workspace tree as the code that answers.
