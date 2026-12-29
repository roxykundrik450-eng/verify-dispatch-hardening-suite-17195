# Design notes

The verifier is behavior first. Tests drive `DispatchService` through its
public methods with a virtual clock, so expiry, lockout and retention
boundaries are exact rather than sleep based. The starter passes the
happy path characterization tests and fails the hardening tests, which
gives the oracle contrast: a submission that changes nothing cannot
pass, and two structurally different hardened implementations can.

Route coverage is the central trap. Legacy assign and export endpoints
share internals with the new routes in the starter, so a fix that only
guards the new surface still leaks through the legacy one. The negative
controls in `verification/run_neg_controls.py` encode that failure mode,
plus masking that breaks reconciliation totals and a purge that ignores
legal hold, and each one must be rejected by the suite.

Masking and totals are checked together on purpose: an export that hides
contact fields by dropping rows or zeroing money would look private and
still be wrong for reconciliation. The audit chain is checked by
tampering with copies of real entries, so a chain that only verifies
itself cosmetically does not survive.
