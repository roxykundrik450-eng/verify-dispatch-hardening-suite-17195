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
milestone checkpoints and the trace replay (`milestones_report.json`),
the package shape gates pass (`package_report.json`), the SPDX scan
finds no copyleft dependency (`spdx_inventory.json`), the container
definition is isolated and pinned (`container_check.json`), the
isolated replay and anti-cheat records exist, and
`python3 verification/make_manifest.py --check` matches every file.

Pass `--write-logs` to refresh the recorded logs, reports and
manifest after an intentional change. Without the flag nothing in
the repository is modified, which is how a clean clone verifies
itself. Checkpoint scripts under `checkpoints/m1` to
`checkpoints/m4` each run a staged selection in an isolated copy;
`milestones/trace.jsonl` records measured runs of those scripts.
