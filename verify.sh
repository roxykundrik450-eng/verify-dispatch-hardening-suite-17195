#!/bin/sh
# Convenience wrapper: the canonical entrypoint is verification/run_all.sh.
set -eu
cd "$(dirname "$0")"
exec bash verification/run_all.sh "$@"
