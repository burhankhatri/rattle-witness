# Native Base64 check

Run this check from the repository root after a trusted CI setup has placed the
pinned Rattle Bazel module in `RATTLE`:

```sh
native/base64/check.sh "$RATTLE"
```

The script creates a fresh temporary workspace, fetches
`pete-builds/rattle-workshop` at
`7fe0833797b8d9f3d199d0a8feda5ad44aa407fa`, and verifies the detached revision.
It does not copy or vendor workshop scripts. Bazel is invoked from the fetched
`projects/base64-rattle` directory with an explicit
`--override_module=rattle=<RATTLE>` so the workshop's container-only
`local_path_override` is not used. It builds both `//cli:cli` and `//:base64`.

The build uses `bazel --batch build --jobs=2`. A disk cache is used only when
trusted CI explicitly exports `RATTLE_DISK_CACHE`; otherwise this script adds
no cache path.

The runtime protocol is taken from the pinned
[`cli/src/main.rs`](https://github.com/pete-builds/rattle-workshop/blob/7fe0833797b8d9f3d199d0a8feda5ad44aa407fa/projects/base64-rattle/cli/src/main.rs):
`cli encode|decode` reads all stdin, writes bytes to stdout, reports `invalid\n`
on stderr and exits 1 for rejected decode input, and exits 2 for bad usage. The
check compares the 22 existing rows in
[`research/base64-22.jsonl`](../../research/base64-22.jsonl) byte-for-byte in
status, stdout and stderr. It then checks all 256 one-byte encodings against
Python's standard-library `base64.b64encode`, followed by all 256 canonical
decodes.

The output is a compact deterministic report containing the corpus digest,
source digest, native executable digest, probe count and observation digest.
The script fails on missing prerequisites, wrong platform/CPU, fetch or revision
errors, build errors, timeout, malformed corpus data, or any protocol mismatch.
Fetch, build and probing are each bounded by a 30-minute timeout; individual
CLI probes have a five-second timeout. Build and repository caches live under
the host's normal Bazel locations; the fetched source and diagnostics are under
the temporary workspace and are removed on exit. The optional CI disk cache is
not removed by the script.

Prerequisites are Linux x86-64 with AVX2, Bash, Git, Bazel, GNU `timeout`,
`sha256sum`, Python 3, network access to GitHub, and the already prepared Rattle
module path. The command executes the downloaded workshop source only when
explicitly run in the CI environment. No native result is recorded here.

## Limits

This is a finite runtime replay plus a proof-bearing Bazel build of the selected
targets. It is not an independent proof of the Rattle frontend, AnTT, the
specification's intent, the compiler binary's provenance, or behavior outside
the tested protocol and one-byte domain. A passing runtime check only records
that this executable emitted these bytes on this host; it does not upgrade the
upstream research preview into a security guarantee. Rattle's own warning about
untrusted code, its trusted frontend, and its x86/Linux model remain in force.
