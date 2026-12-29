#!/bin/sh
# Behavior suite entrypoint used by the Harbor verifier.
set -eu
cd "$(dirname "$0")/.."
PYTHONPATH=src exec python3 -m unittest discover -s tests -v
