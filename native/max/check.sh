#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname "$0")" && pwd -P)
PYTHONPATH="$here/../../src" exec python3 -B "$here/check.py" "$@"
