#!/bin/sh
# Reproducible offline verification entrypoint. Works in a plain
# sandbox with Python 3.12; live infrastructure variables are
# stripped inside the harness so the contrast stays deterministic.
# Pass --write-logs to refresh the recorded logs, reports and
# manifest. The live proof is docker compose run --rm verify.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
exec python3 -B verification/run_all.py "$@"
