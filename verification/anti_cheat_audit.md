# Anti-cheat audit

Scope of this audit: could a solver pass without doing the hardening,
and does anything in the package leak the answer or real data?

Findings, each checked against the delivered files:

1. Solve container isolation. The Dockerfile copies only the starter
   workspace, database init scripts, seed fixtures, instruction and
   task.yaml. Tests, solution patches, checkpoints and verification
   artifacts are absent from the image and excluded again by
   `.dockerignore`. Compose runs Postgres, Redis and the solve
   service on an internal network with no published ports.
2. Instruction leakage. `instruction.md` states acceptance behaviors
   and thresholds but contains no implementation detail, patch name
   or library call. `tests/test_anti_cheat.py` asserts this
   mechanically.
3. Source reach-around. The starter source imports no network or
   process module and references no grading path; the anti-cheat
   suite scans for both on every run, including on submitted code.
4. Starter presentation. The starter modules read as a working depot
   desk with no comments pointing at the repairs; the package check
   scans the source for spoiler wording.
5. Partial fix resistance. Six negative controls reintroduce legacy
   route bypass, totals dropping masking, legal hold ignoring purge,
   claimed role trust, raw storage, and always passing slip or day
   book checks. All six are rejected; see `neg_controls.log`.
6. Test strength. Semantic mutation testing over role tables,
   thresholds, masks, totals, chain links and purge rules is
   recorded in `mutation_report.json` with the kill rate and floor.
7. Data hygiene. Fixtures are seeded synthetic records with reserved
   555 phone numbers and invented streets. No credential, token or
   personal record exists in the repository; the SPDX scan confirms
   a standard library only dependency surface with no copyleft
   package.
8. Replay honesty. The isolated replay in `model_trial_report.md`
   ran the empty submission, the reference evolution and the
   alternative implementation in disposable copies and recorded
   measured counts and timings. Token figures are labeled character
   based estimates.

Residual risk: a solver could hardcode responses to the exact
fixture ids, but the behavior suite builds its own users and
shipments through the public API, so fixture memorization does not
satisfy it.
