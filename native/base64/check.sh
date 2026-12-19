#!/usr/bin/env bash
# Build and probe the pinned workshop Base64 CLI in an isolated temporary tree.
# Usage: check.sh /absolute/path/to/rattle/module
set -euo pipefail

WORKSHOP_REPO='https://github.com/pete-builds/rattle-workshop.git'
WORKSHOP_REV='7fe0833797b8d9f3d199d0a8feda5ad44aa407fa'
CORPUS_SHA256='ee030b7fd915cf18548387a58ac1a4c2ccd89176cb8b17dc344493d644196498'
STEP_TIMEOUT_SECONDS=1800
PROBE_TIMEOUT_SECONDS=5

die() {
    echo "base64 native check: $*" >&2
    exit 1
}

[[ $# -eq 1 ]] || {
    echo "usage: $0 RATTLE_MODULE" >&2
    exit 2
}

command -v git >/dev/null 2>&1 || die 'git is required'
command -v bazel >/dev/null 2>&1 || die 'bazel is required'
command -v python3 >/dev/null 2>&1 || die 'python3 is required'
command -v timeout >/dev/null 2>&1 || die 'GNU timeout is required'
command -v sha256sum >/dev/null 2>&1 || die 'sha256sum is required'

[[ $(uname -s) == Linux ]] || die 'Rattle requires Linux'
[[ $(uname -m) == x86_64 ]] || die 'Rattle requires x86-64'
grep -qm1 -w avx2 /proc/cpuinfo || die 'Rattle requires AVX2'

[[ -d $1 ]] || die "RATTLE module is not a directory: $1"
rattle=$(cd -- "$1" && pwd -P) || die "cannot resolve RATTLE module: $1"
[[ -f $rattle/bazel/rules.bzl ]] || die "RATTLE module has no bazel/rules.bzl: $rattle"

repo_root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
corpus=$repo_root/research/base64-22.jsonl
[[ -f $corpus ]] || die "missing corpus: $corpus"
corpus_sha=$(sha256sum "$corpus" | awk '{print $1}')
[[ $corpus_sha == "$CORPUS_SHA256" ]] || die "corpus digest changed: $corpus_sha"

tmp_root=${TMPDIR:-/tmp}
work=$(mktemp -d "$tmp_root/rattle-witness-base64.XXXXXXXX") || die 'cannot create temporary directory'
cleanup() {
    rm -rf -- "$work"
}
trap cleanup EXIT

disk_cache_args=()
if [[ -n ${RATTLE_DISK_CACHE:-} ]]; then
    mkdir -p -- "$RATTLE_DISK_CACHE" || die "cannot create RATTLE_DISK_CACHE: $RATTLE_DISK_CACHE"
    disk_cache_args=("--disk_cache=$RATTLE_DISK_CACHE")
fi

run_timed() {
    timeout --foreground --kill-after=10s "${STEP_TIMEOUT_SECONDS}s" "$@"
}

workshop=$work/workshop
git init -q "$workshop"
git -C "$workshop" remote add origin "$WORKSHOP_REPO"
fetch_log=$work/fetch.log
if run_timed git -C "$workshop" fetch --quiet --no-tags --depth=1 origin "$WORKSHOP_REV" >"$fetch_log" 2>&1; then
    :
else
    rc=$?
    cat "$fetch_log" >&2
    die "workshop fetch failed (exit $rc)"
fi
git -C "$workshop" checkout --quiet --detach FETCH_HEAD
actual_rev=$(git -C "$workshop" rev-parse HEAD)
[[ $actual_rev == "$WORKSHOP_REV" ]] || die "workshop revision mismatch: $actual_rev"

project=$workshop/projects/base64-rattle
[[ -f $project/MODULE.bazel ]] || die "workshop target has no MODULE.bazel"
[[ -f $project/cli/src/main.rs ]] || die "workshop target has no cli/src/main.rs"
[[ -f $project/cli/BUILD.bazel ]] || die "workshop target has no cli/BUILD.bazel"

build_log=$work/build.log
if (
    cd -- "$project"
    run_timed bazel \
        --batch \
        build \
        --jobs=2 \
        "${disk_cache_args[@]}" \
        "--override_module=rattle=$rattle" \
        //cli:cli //:base64
) >"$build_log" 2>&1; then
    :
else
    rc=$?
    tail -n 100 "$build_log" >&2
    die "Bazel build failed (exit $rc)"
fi

cli=$project/bazel-bin/cli/cli
[[ -x $cli ]] || die "Bazel did not produce executable: $cli"
source_sha=$(sha256sum "$project/cli/src/main.rs" | awk '{print $1}')
exe_sha=$(sha256sum "$cli" | awk '{print $1}')

probe_log=$work/probe.log
if run_timed python3 - "$cli" "$corpus" "$PROBE_TIMEOUT_SECONDS" >"$probe_log" 2>&1 <<'PY'
from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path


cli = sys.argv[1]
corpus_path = Path(sys.argv[2])
probe_timeout = float(sys.argv[3])
rows = []
seen_ids: set[str] = set()

for line_number, raw in enumerate(corpus_path.read_bytes().splitlines(), 1):
    try:
        row = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid JSON at corpus line {line_number}: {exc}")
    required = {"exit", "id", "input_hex", "op", "stderr_hex", "stdout_hex"}
    if set(row) != required:
        raise SystemExit(f"unexpected fields at corpus line {line_number}")
    if not isinstance(row["id"], str) or row["id"] in seen_ids:
        raise SystemExit(f"duplicate or invalid id at corpus line {line_number}")
    seen_ids.add(row["id"])
    if row["op"] not in {"encode", "decode"}:
        raise SystemExit(f"invalid operation at corpus line {line_number}")
    try:
        input_bytes = bytes.fromhex(row["input_hex"])
        expected_out = bytes.fromhex(row["stdout_hex"])
        expected_err = bytes.fromhex(row["stderr_hex"])
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"invalid hex at corpus line {line_number}: {exc}")
    if not isinstance(row["exit"], int) or row["exit"] < 0:
        raise SystemExit(f"invalid exit status at corpus line {line_number}")
    rows.append((row["id"], row["op"], input_bytes, row["exit"], expected_out, expected_err))

observations: list[tuple[str, str, str, str, str, str]] = []
failures: list[str] = []


def probe(
    family: str,
    case_id: str,
    op: str,
    payload: bytes,
    expected_status: int,
    expected_out: bytes,
    expected_err: bytes,
) -> None:
    try:
        result = subprocess.run(
            [cli, op],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=probe_timeout,
            check=False,
        )
        status = str(result.returncode)
        out = result.stdout
        err = result.stderr
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        out = exc.stdout or b""
        err = exc.stderr or b""
    except OSError as exc:
        status = "os-error"
        out = b""
        err = str(exc).encode("utf-8", "backslashreplace")

    observations.append((family, case_id, op, status, out.hex(), err.hex()))
    if status != str(expected_status) or out != expected_out or err != expected_err:
        failures.append(
            f"{family} {case_id}: expected status={expected_status} stdout={expected_out.hex()} "
            f"stderr={expected_err.hex()}; observed status={status} stdout={out.hex()} stderr={err.hex()}"
        )


for case_id, op, payload, status, expected_out, expected_err in rows:
    probe("corpus", case_id, op, payload, status, expected_out, expected_err)

for value in range(256):
    payload = bytes([value])
    encoded = base64.b64encode(payload)
    probe("one-byte", f"{value:02x}-encode", "encode", payload, 0, encoded, b"")
    probe("one-byte", f"{value:02x}-decode", "decode", encoded, 0, payload, b"")

canonical = "".join("\t".join(item) + "\n" for item in observations).encode("ascii")
observation_sha = hashlib.sha256(canonical).hexdigest()
print(f"corpus_rows={len(rows)}")
print("one_byte_encode=256")
print("one_byte_decode=256")
print(f"probes_total={len(observations)}")
print(f"observations_sha256={observation_sha}")
if failures:
    print(f"mismatches={len(failures)}")
    for failure in failures:
        print(failure)
    raise SystemExit(1)
print("mismatches=0")
PY
then
    :
else
    rc=$?
    cat "$probe_log" >&2
    die "runtime probe failed (exit $rc)"
fi

printf '%s\n' \
    "status=PASS" \
    "workshop_commit=$WORKSHOP_REV" \
    "corpus_sha256=$corpus_sha" \
    "cli_source_sha256=$source_sha" \
    "native_exe_sha256=$exe_sha" \
    "disk_cache=$([[ -n ${RATTLE_DISK_CACHE:-} ]] && echo enabled || echo disabled)"
cat "$probe_log"
