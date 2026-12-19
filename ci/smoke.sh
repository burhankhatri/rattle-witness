#!/usr/bin/env bash
set -euo pipefail
rattle=$(realpath "${1:?Pass the Rattle module directory}")
cd "$(dirname "$0")/smoke"
bazel --batch build --override_module="rattle=$rattle" --jobs=2 --sandbox_default_allow_network=false //:smoke
status=0
./bazel-bin/smoke || status=$?
if [[ $status != 2 ]]; then
  printf 'Unexpected smoke result %s\n' "$status" >&2
  exit 1
fi
sha256sum bazel-bin/smoke
echo 'The native smoke target built and returned 2.'
