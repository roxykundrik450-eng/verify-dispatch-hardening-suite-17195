#!/bin/sh
# Milestone M1 checkpoint: staged acceptance selection from the
# behavior suite, run in an isolated copy by run_checkpoint.py.
set -eu
cd "$(dirname "$0")/../.."
exec python3 checkpoints/run_checkpoint.py M1
