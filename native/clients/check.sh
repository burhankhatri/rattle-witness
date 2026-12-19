#!/usr/bin/env bash
# Checked callers are generated in clean temporary worktrees. No upstream files are edited.
set -euo pipefail
here=$(cd -- "$(dirname "$0")" && pwd -P)
module=$(realpath "${1:?Pass a pinned Rattle module directory}")
out=${2:?Pass a new output directory}
mkdir -p "$(dirname "$out")"
mkdir "$out"
out=$(realpath "$out")
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
cache=()
if [[ -n ${RATTLE_DISK_CACHE:-} ]]; then cache=("--disk_cache=$RATTLE_DISK_CACHE"); fi
check_library() (
    set -euo pipefail
    name=$1 repo=$2 rev=$3 subdir=$4
    dir="$root/$name"
    git init -q "$dir"
    git -C "$dir" fetch --quiet --depth=1 --no-tags "https://github.com/$repo.git" "$rev"
    git -C "$dir" checkout --quiet --detach FETCH_HEAD
    test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
    cd "$dir/$subdir"
    python3 -B "$here/generate.py" "$name" .
    mkdir "$out/$name"
    cp -R witness_cases wrong_alphabet "$out/$name/"
    printf '%s %s\n' "$repo" "$rev" > "$out/$name/revision.txt"
    build=(bazel --batch build --color=no --jobs=2 --sandbox_default_allow_network=false
           "${cache[@]}" "--override_module=rattle=$module")
    if ! "${build[@]}" //witness_cases:witness_cases > "$out/$name/positive.log" 2>&1; then
        tail -135 "$out/$name/positive.log" >&2
        exit 1
    fi
    # Coilback deliberately disables Bazel's workspace convenience symlinks.
    bin=$(bazel --batch info "--override_module=rattle=$module" bazel-bin)
    executable="$bin/witness_cases/witness_cases"
    test -x "$executable"
    sha256sum < "$executable" | tee "$out/$name/binary.sha256"
    timeout 10s "$executable"
    status=0
    "${build[@]}" //wrong_alphabet:wrong_alphabet > "$out/$name/negative.log" 2>&1 || status=$?
    tail -36 "$out/$name/negative.log"
    test "$status" = 1
    grep -Fq 'Checking the theorem of //wrong_alphabet:wrong_alphabet failed' "$out/$name/negative.log"
    grep -Fq 'known.encode.ensures.' "$out/$name/negative.log"
    grep -Fq 'expected type' "$out/$name/negative.log"
    grep -Fq '`47` (expected) and the other has `43` (found)' "$out/$name/negative.log"
    printf '%s accepted the 20 reviewed cases and refused the altered expectation.\n' "$name" | tee "$out/$name/status.txt"
)
# Run both even if the first adapter fails. Report failure if either failed.
failed=0
set +e
check_library workshop pete-builds/rattle-workshop 7fe0833797b8d9f3d199d0a8feda5ad44aa407fa projects/base64-rattle
if [[ $? != 0 ]]; then failed=1; fi
check_library coilback iluebbe/coilback 49cc8f4d2ae870c7ee5205b36151911dd74ccbbb .
if [[ $? != 0 ]]; then failed=1; fi
exit "$failed"
