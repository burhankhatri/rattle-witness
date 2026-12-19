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
cp -R "$seed/civil_time" "$here/probe" "$dir/"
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
"${build[@]}" //probe:probe 2>&1 | tee "$out/build.log"
sha256sum < bazel-bin/probe/probe > "$out/probe.sha256"
status=0
timeout 10s bazel-bin/probe/probe || status=$?
printf 'Probe exit %s\n' "$status" | tee "$out/result.txt"
test "$status" = 0
