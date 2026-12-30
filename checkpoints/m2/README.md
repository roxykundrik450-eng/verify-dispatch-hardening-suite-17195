# M2 checkpoint

Role checks, hashed sessions, signed assignments, rate limiting. Status complete.

Evidence files:

- `solution/reference.patch`
- `tests/test_dispatch_hardening.py`
- `checkpoints/m2/verify.sh`

Behaviors frozen at this checkpoint:

- claimed role never widens access
- raw token absent from storage snapshot
- tampered assignment fails verification
- fifth failed login locks the account

Replay with `bash checkpoints/m2/verify.sh`, which runs the staged selection in an isolated copy.
