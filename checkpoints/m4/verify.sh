#!/bin/sh
# Milestone M4 checkpoint: staged acceptance selection from the
# behavior suite, run in an isolated copy by run_checkpoint.py.
# The selection output goes to a temporary file first so the exit
# code is judged before any summary is printed; a failing selection
# exits 1 here instead of being masked by a pipeline.
set -u
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
tmp_out="$(mktemp)"
trap 'rm -f "$tmp_out"' EXIT INT TERM
python3 -B checkpoints/run_checkpoint.py M4 > "$tmp_out" 2>&1
status=$?
cat "$tmp_out"
if [ "$status" -ne 0 ]; then
  exit 1
fi
exit 0
