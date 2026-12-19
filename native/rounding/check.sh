#!/usr/bin/env bash
# Controlled study on a trusted, ephemeral x86-64 Linux runner.
set -euo pipefail
here=$(cd -- "$(dirname "$0")" && pwd -P)
module=$(realpath "${1:?Give the pinned Rattle module path}")
out=${2:?Give a new evidence directory}
mkdir -p "$(dirname "$out")"
mkdir "$out"
out=$(realpath "$out")
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
git -C "$module" rev-parse HEAD > "$out/rattle.txt"
sha256sum < "$module/build/rattle" > "$out/compiler.sha256"
sha256sum < "$here/kernel.py" > "$out/generator.sha256"
cd "$dir"
python3 -B "$here/kernel.py" upstream > "$out/sources.json"
cp -R upstream kernel
mkdir examples
cp -R "$here/checked" examples/study
cp -R "$here/stream" .
echo 'bazel_dep(name = "rattle")' > MODULE.bazel
sha256sum examples/study/src/lib.rt stream/src/main.rs > "$out/callers.sha256"
export PYTHONPATH="$here"
build=(bazel --batch build --color=no --jobs=2 --sandbox_default_allow_network=false
       "--override_module=rattle=$module")
if [[ -n ${RATTLE_DISK_CACHE:-} ]]; then build+=("--disk_cache=$RATTLE_DISK_CACHE"); fi
for mode in original odd even_rule odd_with_rule; do
    mkdir "$out/$mode"
    python3 -B - "$mode" <<'PY'
import sys
from pathlib import Path
from kernel import variant
base = Path("upstream/src/lib.rt").read_bytes()
Path("kernel/src/lib.rt").write_bytes(variant(base, sys.argv[1]))
PY
    sha256sum < kernel/src/lib.rt > "$out/$mode/source.sha256"
    status=0
    "${build[@]}" //stream:stream > "$out/$mode/build.log" 2>&1 || status=$?
    tail -60 "$out/$mode/build.log"
    if [[ "$mode" == odd_with_rule ]]; then
        test "$status" = 1
        grep -Fq 'Checking the theorem of //kernel:flask failed' "$out/$mode/build.log"
        grep -Fq 'the goal does not follow' "$out/$mode/build.log"
        grep -Fq 'result % 2' "$out/$mode/build.log"
        echo 'Rejected the alternative at its return obligation.' > "$out/$mode/result.txt"
    else
        test "$status" = 0
        sha256sum < bazel-bin/stream/stream > "$out/$mode/binary.sha256"
        timeout 20s bazel-bin/stream/stream > "$mode.bin"
        python3 -B "$here/sweep.py" "$mode" "$mode.bin" | tee "$out/$mode/sweep.json"
    fi
done
cmp original.bin even_rule.bin
