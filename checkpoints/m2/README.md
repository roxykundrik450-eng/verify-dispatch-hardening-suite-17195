# M2 checkpoint

Role checks, hashed sessions, signed assignments, rate limiting. Status complete.

Evidence files:

- `solution/reference.patch`
- `tests/test_dispatch_hardening.py`

Behaviors frozen at this checkpoint:

- claimed role never widens access
- raw token absent from storage snapshot
- tampered assignment fails verification
- fifth failed login locks the account
