#!/bin/sh
# Behavior suite entrypoint used by the Harbor verifier.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=src exec python3 -B -m unittest discover -s tests -v
