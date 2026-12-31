# Verification

`bash verification/run_all.sh` is the single offline entrypoint. It
copies the package into isolated temporary directories and proves, in
order: the untouched starter fails the behavior suite
(`baseline_fail.log`), the reference patch passes it
(`reference_pass.log`), the alternate patch passes it
(`alternative_pass.log`), `solution/solve.sh` applies cleanly with no
argument and with `ALT=1` plus a path argument, six negative
controls are rejected (`neg_controls.log`), semantic mutants are
killed at or above the recorded floor (`mutation_report.json`),
milestone checkpoints replay (`milestones_report.json`), the package
shape gates pass (`package_report.json`), the SPDX scan finds no
copyleft dependency (`spdx_inventory.json` at the repository root),
the container definition is isolated and pinned
(`container_check.json`), the anti-cheat audit record exists, and
`python3 verification/make_manifest.py --check` matches every file.
The offline runs strip live infrastructure variables, so the three
live integration checks skip there and the contrast stays
deterministic.

The live proof runs in compose: `docker compose run --rm verify`
waits for the db, cache and api services to report healthy, then
runs the full suite with REQUIRE_LIVE_INFRA set. The live checks
drive the HTTP API over TCP and read the results back through
native pg8000 and redis clients, so board rows, cache keys with a
TTL, command counters and the hardening contract are all verified
against real servers. The untouched starter fails that suite too.

Pass `--write-logs` to refresh the recorded logs, reports and
manifest after an intentional change. Without the flag nothing in
the repository is modified, which is how a clean clone verifies
itself. Checkpoint scripts under `checkpoints/m1` to
`checkpoints/m4` each run a staged selection in an isolated copy
and preserve the selection exit code.
