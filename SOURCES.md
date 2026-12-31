# Sources

No external source material was copied into this package. The
hardening rules (session bound roles, hashed tokens, signed
assignments, masked exports, hash chained audit, legal hold aware
purge, login rate limits) are standard engineering practice
implemented from scratch here. Synthetic fixtures are generated
locally from seed 17195 by `src/dispatch_hardening/fixtures.py`. The
third party components are the pinned `python:3.12.8-slim-bookworm`
base image, the `postgres:16.4-alpine` and `redis:7.2-alpine`
compose services, and the pinned pg8000 and redis drivers in
`requirements.lock` with their transitive dependencies; see
`LICENSE_AND_PROVENANCE.md` for the SPDX inventory and the MIT grant
covering AI training, evaluation and modification.
