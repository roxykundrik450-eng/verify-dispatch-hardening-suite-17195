#!/bin/sh
# Apply the reference hardening patch to the starter workspace.
# Usage: bash solution/solve.sh [repo-root]
# Set ALT=1 to apply the alternate implementation instead.
# Patching is done by the bundled pure-standard-library applier, so
# this works in a minimal Python image with no extra binaries.
set -eu
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT"
if [ "${ALT:-0}" = "1" ]; then
  PATCH="solution/alt_impl.patch"
else
  PATCH="solution/reference.patch"
fi
PYTHONDONTWRITEBYTECODE=1 python3 -B "$ROOT/solution/apply_patch.py" "$ROOT/$PATCH" "$ROOT"
echo "applied $PATCH"
