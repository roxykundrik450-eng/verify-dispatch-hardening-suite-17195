# Solutions

`reference.patch` hardens the starter across the modules that own
each behavior: session keys become SHA-256 digests with expiry in
`session_store`, role resolution reads the session alone and driver
scope narrows in `auth_rbac`, the rate limiter locks after repeated
failures, assignment slips carry an HMAC signature with expiry,
contact presentation masks phone and address, the audit chain links
and verifies each entry, retention skips legal hold records, and the
service stores salted password digests. `alt_impl.patch` reaches the
same contract through a different architecture: a session vault key
with lazy expiry sweep, capability scope tables, a sliding window
limiter, JSON slips sealed with a keyed BLAKE2 digest, city only
address presentation, a SHA3 sealed JSON audit chain, a rule table
retention classifier, a spec table legacy dispatcher, a column spec
manifest builder, and PBKDF2 password storage. Both patches leave
the live Postgres, Redis and HTTP wiring untouched, so the hardened
behavior is what the api service answers with. Both patches apply to the untouched starter with
`bash solution/solve.sh`, with no argument from inside the tree or
with the tree path as an argument, and `ALT=1` selects the alternate.
Patching uses the bundled pure standard library applier
`apply_patch.py`, so it works in a minimal Python image with no extra
binaries. Both pass the full behavior suite, which is the point: the
tests grade behavior, not implementation shape.
