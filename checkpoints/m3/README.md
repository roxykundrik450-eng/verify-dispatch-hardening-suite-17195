# M3 checkpoint

Masked export, audit chain, legal hold purge, negative controls. Status complete.

Evidence files:

- `solution/alt_impl.patch`
- `verification/run_neg_controls.py`
- `checkpoints/m3/verify.sh`

Behaviors frozen at this checkpoint:

- export masks contact fields with exact totals
- audit tampering is detected
- purge skips legal hold records
- partial fixes are rejected

Replay with `bash checkpoints/m3/verify.sh`, which runs the staged selection in an isolated copy.
