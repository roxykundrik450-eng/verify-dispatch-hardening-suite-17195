# verify-dispatch-hardening-suite

A Harbor task that hardens a synthetic logistics dispatch service. The
starter trusts caller supplied roles, stores raw session tokens, exports
unmasked contact fields and keeps an editable audit log. The reference
and alternate solutions fix role checks on every route including legacy
ones, hash session tokens at rest, sign driver assignments with HMAC and
expiry, mask exports without disturbing reconciliation totals, chain the
audit log, purge expired personal fields while respecting legal hold,
and rate limit logins. Acceptance is proven by behavior tests, not by
reading the implementation.

## Verify offline

One command runs the whole evidence chain in a plain Python 3.12 sandbox
with no network and no third party packages:

```bash
bash verification/run_all.sh
```

Exit code 0 means the untouched starter failed the behavior suite, the
reference and alternate patches both passed it, every negative control
was rejected, the mutation kill rate cleared its floor, milestone
checkpoints replayed, the SPDX scan found no copyleft dependency, the
container definition passed isolation checks, and
`python3 verification/make_manifest.py --check` matched. Recorded logs live in
`verification/` as `baseline_fail.log`, `reference_pass.log`,
`alternative_pass.log` and `neg_controls.log`. Refresh them with
`bash verification/run_all.sh --write-logs`.

## Layout

`instruction.md` is the task statement. `src/dispatch_hardening/` is the
starter workspace copied into the solve container. `solution/` holds
`solve.sh`, `reference.patch` and the structurally different
`alt_impl.patch`. `tests/` is behavior only. `milestones/` and
`checkpoints/` carry the M1 to M4 breakdown. `verification/` is the
audit directory: harness, mutation runner, negative controls, model
trial record, anti-cheat audit, SPDX inventory and checksum manifest.

## Container

`Dockerfile` pins `python:3.12.8-slim-bookworm`, copies only the starter
workspace, fixtures and instructions, and installs nothing, so
`docker compose build --no-cache` needs no package downloads and the
solve service runs with `network_mode: none`. The authoring sandbox had
no Docker daemon, so the image build itself was not executed locally;
`verification/check_container.py` verifies the definition statically and
`verification/container_check.json` records that honestly.

## Provenance

Original code, prose and synthetic fixtures, MIT licensed with an
explicit grant for AI training, evaluation and modification. See
`PROVENANCE.md` and `LICENSE`.
