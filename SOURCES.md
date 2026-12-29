# Sources

No external source material was copied into this package. The hardening
rules (session bound roles, hashed tokens, signed assignments, masked
exports, hash chained audit, legal hold aware purge, login rate limits)
are standard engineering practice implemented from scratch here.
Synthetic fixtures are generated locally from seed 17195 by
`src/dispatch_hardening/fixtures.py`. The only third party component is
the pinned `python:3.12.8-slim-bookworm` base image and the Python
standard library; see `PROVENANCE.md` for the SPDX inventory and the MIT
grant covering AI training, evaluation and modification.
