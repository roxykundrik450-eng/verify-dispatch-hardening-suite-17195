# Milestone plan

M1 (12h) builds the seeded synthetic fixtures, the multi module
starter service, the database init scripts and characterization
tests for the happy dispatch path. Checkpoint: `checkpoints/m1`.

M2 (15h) hardens identity: session bound role checks on new and
legacy routes, SHA-256 hashed session storage, HMAC signed
assignments with expiry, session expiry and login rate limiting.
Checkpoint: `checkpoints/m2`.

M3 (13h) hardens data flows: masked manifest export with exact
reconciliation totals, hash chained audit records, retention purge
that skips legal hold, and the negative control set. Checkpoint:
`checkpoints/m3`.

M4 (10h) proves the package: mutation testing, an isolated replay,
the anti-cheat audit, package shape gates, SPDX and container
checks, logs and the checksum manifest. Checkpoint:
`checkpoints/m4`.

Each checkpoint directory holds an executable `verify.sh` that runs
its staged selection in an isolated copy. `trace.jsonl` records
measured runs of those scripts: real timestamps, real elapsed
milliseconds, and token figures estimated from the character counts
of the files read and the output produced. Nothing in the trace is
used by the grader.
