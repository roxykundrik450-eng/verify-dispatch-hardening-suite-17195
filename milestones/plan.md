# Milestone plan

M1 (12h) builds the seeded synthetic fixtures, the vulnerable starter
service and characterization tests for the happy dispatch path.
Checkpoint: `checkpoints/m1`.

M2 (15h) hardens identity: session bound role checks on new and legacy
routes, SHA-256 hashed session storage, HMAC signed assignments with
expiry, session expiry and login rate limiting. Checkpoint:
`checkpoints/m2`.

M3 (13h) hardens data flows: masked manifest export with exact
reconciliation totals, hash chained audit records, retention purge that
skips legal hold, and the negative control set. Checkpoint:
`checkpoints/m3`.

M4 (10h) proves the package: mutation testing, an isolated model trial,
the anti-cheat audit, SPDX and container checks, logs and the checksum
manifest. Checkpoint: `checkpoints/m4`.

Token counts in `trace.jsonl` are recorded as 0 because the authoring
sandbox does not meter model tokens for this build; wait times are the
recorded stage durations in milliseconds. Nothing in the trace is used
by the grader.
