# Model trial report

One isolated trial was run before delivery. The trial workspace held
only `instruction.md` and the starter source; tests, solutions,
checkpoints and verification artifacts were not visible while the
attempt was made. The attempt was a scripted partial fix that masked
export phone and address fields and changed nothing else, which stands
in for a shallow solver pass.

Measured outcome: 37 tests ran, 17 failures, 0 errors, exit code 1,
so the partial attempt did not pass. Wall time was 77 ms between the
recorded start and finish timestamps in `model_trial_log.jsonl`.
Token counts are recorded as 0 because the authoring sandbox does not
meter model tokens for this run; no token figure is claimed.

The trial confirms the oracle contrast from the solver side: masking
alone earns the export tests and still fails role checks, session
storage, signed assignments, audit chaining, purge and rate limiting.
