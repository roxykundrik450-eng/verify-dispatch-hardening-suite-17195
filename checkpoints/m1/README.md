# M1 checkpoint

Fixtures, starter modules and characterization. Status complete.

Evidence files:

- `environment/fixtures/dispatch_seed.json`
- `src/dispatch_hardening/service.py`
- `src/dispatch_hardening/fixtures.py`
- `db/init/001_schema.sql`
- `instruction.md`
- `checkpoints/m1/verify.sh`

Behaviors frozen at this checkpoint:

- seeded fixtures regenerate deterministically
- starter happy path assigns and exports
- operations modules behave on the untouched starter

Replay with `bash checkpoints/m1/verify.sh`, which runs the staged selection in an isolated copy.
