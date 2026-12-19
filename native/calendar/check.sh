#!/usr/bin/env bash
# Run on an isolated x86-64 Linux host with the pinned Rattle distribution.
set -euo pipefail
here=$(cd -- "$(dirname "$0")" && pwd -P)
seed="$here/../../third_party/rattle-seeds"
module=$(realpath "${1:?Give the path of the Rattle module}")
out=${2:?Give a new evidence folder}
mkdir -p "$(dirname "$out")"
mkdir "$out"
out=$(realpath "$out")
(cd "$seed" && sha256sum --check SHA256SUMS)
cp "$seed/SHA256SUMS" "$out/"
git -C "$module" rev-parse HEAD > "$out/rattle.txt"
sha256sum < "$module/build/rattle" > "$out/compiler.sha256"
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
cp -R "$seed/civil_time" "$here/probe" "$here/checked" "$here/stream" "$dir/"
cd "$dir"
echo 'bazel_dep(name = "rattle")' > MODULE.bazel
cat > civil_time/BUILD.bazel <<'RULE'
load("@rattle//bazel:rules.bzl", "rattle_library")

rattle_library(
    name = "civil_time",
    deps = ["@rattle//library/std"],
)
RULE
build=(bazel --batch build --color=no --jobs=2 --sandbox_default_allow_network=false
       "--override_module=rattle=$module")
if [[ -n ${RATTLE_DISK_CACHE:-} ]]; then build+=("--disk_cache=$RATTLE_DISK_CACHE"); fi
run_probe() {
    local label=$1 status=0
    mkdir "$out/$label"
    sha256sum civil_time/src/lib.rt probe/src/main.rt checked/src/lib.rt stream/src/main.rs > "$out/$label/sources.sha256"
    "${build[@]}" //probe:probe //stream:stream 2>&1 | tee "$out/$label/build.log"
    sha256sum < bazel-bin/probe/probe > "$out/$label/probe.sha256"
    timeout 10s bazel-bin/probe/probe || status=$?
    printf 'Probe exit %s\n' "$status" | tee "$out/$label/result.txt"
    test "$status" = 0
    sha256sum < bazel-bin/stream/stream > "$out/$label/stream.sha256"
    python3 -B "$here/sweep.py" bazel-bin/stream/stream "$label" "$out/$label/sweep.json"
}
run_probe original
# Change the two expected boundary results only. The other three calls stay fixed.
patch --batch --fuzz=0 -p1 < "$here/../../examples/calendar/year-zero.patch"
sed -i -e '/days_from_civil(0, 1, 1)/s/-719162/-719528/' \
       -e '/days_from_civil(0, 2, 29)/s/-719103/-719469/' probe/src/main.rt
run_probe repaired
