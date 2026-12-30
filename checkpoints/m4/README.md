# M4 checkpoint

Mutation run, isolated replay, anti-cheat audit, packaging. Status complete.

Evidence files:

- `verification/mutation_report.json`
- `verification/model_trial_report.md`
- `verification/anti_cheat_audit.md`
- `verification/package_report.json`
- `verification/SHA256SUMS`
- `checkpoints/m4/verify.sh`

Behaviors frozen at this checkpoint:

- mutation kill rate at or above floor
- replay and anti-cheat records present
- package shape gates pass
- checksum manifest verifies

Replay with `bash checkpoints/m4/verify.sh`, which runs the staged selection in an isolated copy.
