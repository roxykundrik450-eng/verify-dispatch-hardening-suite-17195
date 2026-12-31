# Anti-cheat audit

Scope of this audit: could a solver pass without doing the hardening,
and does anything in the package leak the answer or real data?

Findings, each checked against the delivered files:

1. Solve container isolation. The Dockerfile installs the pinned
   drivers and copies only the lockfile, starter workspace, database
   init scripts, seed fixtures and instruction. Tests, solution
   patches, checkpoints, audit and verification artifacts are absent
   from the image and excluded again by `.dockerignore`. Compose
   runs db, cache, api, solve and verify on an internal bridge
   network with no published ports, and solve mounts only the
   starter source and fixtures.
2. Instruction leakage. `instruction.md` states acceptance behaviors,
   thresholds and the live infrastructure contract, but contains no
   implementation detail, patch name or library call.
   `tests/test_anti_cheat.py` asserts this mechanically.
3. Source reach-around. The starter source imports stay on a fair
   allowlist, the whole standard library minus a short banned set
   plus pg8000, redis and the application package, and reference no
   grading path by path pattern. The anti-cheat suite scans both on
   every run, including on submitted code, and ordinary English
   words in docstrings cannot trip it.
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
   555 phone numbers and invented streets. The seeded HTTP accounts
   and the compose database password are synthetic values for the
   internal test network. The SPDX scan confirms the pinned pg8000
   and redis drivers and their transitive dependencies carry only
   permissive licenses.
8. Live honesty. The live integration checks write through the HTTP
   API and read back through native drivers, so a solution that
   only behaves in memory cannot pass the compose verify run. The
   compose verify run waits for db, cache and api healthchecks
   and executes with REQUIRE_LIVE_INFRA set, so the live proof
   covers real Postgres rows, Redis keys and HTTP responses.

Residual risk: a solver could hardcode responses to the exact
fixture ids, but the behavior suite builds its own users and
shipments through the public API, and the live checks use freshly
generated shipment ids, so fixture memorization does not satisfy
either suite.
