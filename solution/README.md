# Solutions

`reference.patch` hardens the starter service with explicit role tables
per route, SHA-256 session digests, HMAC assignment signatures, masked
exports, a hash chained audit log, legal hold aware purge and login
lockout. `alt_impl.patch` reaches the same contract through a policy
table keyed by route name, a token vault object, a separate audit chain
object, dataclass shipment records, PBKDF2 password storage and
base64url signatures. Both patches apply to the untouched starter with
`bash solution/solve.sh` (set `ALT=1` for the alternate), which uses
the bundled pure-standard-library applier `apply_patch.py` so it works
in a minimal Python image with no extra binaries, and both pass
the full behavior suite, which is the point: the tests grade behavior,
not implementation shape.
