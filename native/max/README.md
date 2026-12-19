# Does a weaker maximum still protect its clients?

This is a controlled case study using [Rattle at 3237c1496b](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). The caller requires a specific result independently of the changing library. [The protocol](../../research/NATIVE-PROTOCOL.md) states the hypothesis. Both generated clients use the same [reviewed requirement](../../examples/max/base.json).

## Reproduce

From the repository root with Python 3.11+, compare the checked-in callers against the generator and check predicate identity without invoking Bazel.

```sh
native/max/check.sh --static-only
```

For the actual native experiment, use an isolated Linux x86-64 host with AVX2, Git, Bash, Python, zstd and enough memory for Rattle. Review the pinned [source and community compiler script](../../ci/bootstrap.sh) first. The community bootstrap binary is a trust assumption. The following commands run downloaded software. Use an empty working location outside the checkout and private caches.

```sh
tools=$(mktemp -d)
ci/bootstrap.sh "$tools/pin"
export PATH="$tools/pin/bin:$PATH"
export RATTLE="$tools/pin/upstream/rattle"
export USE_BAZEL_VERSION=9.3.1
export RATTLE_DISK_CACHE="$tools/cache"
ci/smoke.sh "$RATTLE"
native/max/check.sh --rattle "$RATTLE" --out "$tools/evidence"
```

The evidence directory must be new. It receives log files and an evidence.json manifest with target names, input digests, compiler digest, source revision, return values and executable digests. Inspect any incomplete run before drawing conclusions. No executable is published. An incremental check or a failed build is insufficient to establish a difference.

## Controls

| Condition | Contract | Body | Required observation |
| --- | --- | --- | --- |
| A | [Exact](exact/specs/Lib.antt) | Larger input | [The protected caller](exact_caller/src/main.rt) verifies and exits 2. |
| B | [Upper bound](weak_original/specs/Lib.antt) | Same as A | Probe exits 2. The unchanged literal requirement cannot be recovered with the same proof. |
| C | Same upper bound | Constant 255 | The alternative builds and its probe exits 255. |
| D | Exact | Constant 255, then original | The incorrect body fails its proof. Rebuilding the original and probing it succeeds. |

The specifications contain two checks on the same input. The exact predicate excludes 255 at (1, 2), while the upper-bound predicate admits it. Each pair of libraries uses byte-identical predicate files. This directly tests the relation under review. The negative targets are manual so an ordinary positive build need not include them.

The probes call the actual library and return its byte as the Linux process status. They do not demand a particular result in their own contract. The separate protected callers do. Their proof template attempts to reuse a single anonymous postcondition. An inability to reuse that fact can have many explanations. Only a checked predicate witness and an actual replacement under the same revised contract support this study's stronger conclusion.

Upstream adaptations are listed in [ATTRIBUTION.md](ATTRIBUTION.md).
