# M4 checkpoint

Mutation run, live integration, anti-cheat audit, packaging. Status complete.

Evidence files:

- `verification/mutation_report.json`
- `tests/test_live_integration.py`
- `verification/anti_cheat_audit.md`
- `verification/package_report.json`
- `verification/SHA256SUMS`
- `checkpoints/m4/verify.sh`

Behaviors frozen at this checkpoint:

- mutation kill rate at or above floor
- live integration and anti-cheat records present
- package shape gates pass
- checksum manifest verifies

Replay with `bash checkpoints/m4/verify.sh`, which runs the staged selection in an isolated copy.
