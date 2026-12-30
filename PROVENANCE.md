# Provenance and licensing

## Origin

Every line of code, test, prose and fixture data in this package was
written for this task. The dispatch scenario is an original synthetic
reproduction of common security engineering, not a copy of any production
system. Shipment records come from the seeded generator in
`src/dispatch_hardening/fixtures.py` (seed 17195): invented streets,
reserved 555 phone numbers and generated weights and prices. No real
customer data, production data, credential or personal information is
present anywhere in the repository.

## License grant

The package is released under the MIT License in `LICENSE`. That grant
explicitly covers use for AI model training and evaluation, and
modification and adaptation of the task, tests and fixtures, with the
copyright and permission notice retained.

## Dependency inventory (SPDX)

| Component | Version | SPDX license | Role |
| --- | --- | --- | --- |
| Python standard library | 3.12.8 | PSF-2.0 | runtime and tests (hashlib, hmac, secrets, unittest) |
| python base image | 3.12.8-slim-bookworm | PSF-2.0 and Debian package licenses in the image | pinned solve container base |
| postgres image | 16-alpine | PostgreSQL | depot database service in compose |
| redis image | 7.2-alpine | BSD-3-Clause | depot cache service in compose |

There are no third party Python dependencies: `requirements.txt` is
intentionally empty of packages, so no copyleft component is
required, vendored or downloaded. `verification/scan_spdx.py`
re-checks the import surface and dependency files and writes
`verification/spdx_inventory.json`.

## Reproducibility

Fixtures regenerate deterministically from the documented seed, the
service clock is virtual, and `verification/SHA256SUMS` pins every file
so a clean clone can prove it matches the recorded evidence.
