# Replaying the native maximum experiment

The rule changed from “return the larger byte” to “return a byte at least as large as both inputs.” The same caller still requested exactly 2 for inputs 1 and 2.

| Condition | Observed exit byte | Native evidence |
| --- | ---: | --- |
| Exact maximum | 2 | The independent client and the probe built and ran. |
| Upper bound, original body | 2 | The probe passed. The original client could no longer get equality from the pair of inequalities. |
| Upper bound, constant body | 255 | The alternative met the identical revised predicate and ran. |
| Exact maximum, constant body | No executable accepted | The return proof failed with the result fixed at 255. |
| Exact maximum restored | 2 | The original target built and ran again. |

A proof failure by itself is ambiguous. The [exact predicate](../native/max/exact/specs/Lib.antt) excludes 255 on this call. The [revised predicate](../native/max/weak_original/specs/Lib.antt) admits it. The successful alternate build supplies a concrete implementation that uses the extra freedom. These intentionally constructed conditions do not identify an upstream bug.

## Try the actual observations

From an installed checkout, run

```sh
rattle-witness compare evidence/records/exact.json evidence/records/weak_original.json --fail-on never
rattle-witness compare evidence/records/exact.json evidence/records/weak_constant.json --fail-on never
```

The first comparison shows one newly permitted result with zero observed changes. The second shows that same permission and one changed observation. These records project the two checked candidate values, 2 and 255, onto the finite CLI format. The permissions are explicitly supplied by the experiment and the observations come from the native probes. The CLI never reconstructs a full contract from an executable.

## What is archived

The two paired ZIP files are unmodified GitHub Actions evidence artifacts, with identifiers and SHA-256 values in [runs.json](runs.json). They contain no compiler or program binaries. The maximum manifest records the project and Rattle revisions, source and compiler digests, target results, log digests and probe output. The Base64 report records a separate pinned workshop CLI comparison. Its 22 fixture calls, 256 one-byte encodes and 256 corresponding canonical decodes include overlapping inputs.

Use a reviewed checkout when checking these archives. Comparing hashes against a locally modifiable manifest checks consistency, not the identity of the publisher. The community compiler is pinned but was not independently bootstrapped. The Rattle front end, AnTT and machine model retain their [upstream limitations](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md).

## Published runs

| Workflow | Revision | What was checked |
| --- | --- | --- |
| [50535870989](https://github.com/burhankhatri/rattle-witness/actions/runs/50535870989) | [fc1d3b0](https://github.com/burhankhatri/rattle-witness/commit/fc1d3b0da8580538e88d95d11e1d6dfb65d55dec) | Maximum and Base64 CLI with a restored library cache. |
| [50536298230](https://github.com/burhankhatri/rattle-witness/actions/runs/50536298230) | [fc1d3b0](https://github.com/burhankhatri/rattle-witness/commit/fc1d3b0da8580538e88d95d11e1d6dfb65d55dec) | Same source on a fresh hosted runner, skipping cache restoration. |
| [50537039518](https://github.com/burhankhatri/rattle-witness/actions/runs/50537039518) | [b72710e](https://github.com/burhankhatri/rattle-witness/commit/b72710e758bd1ee5047d15e102940eacdbe76694) | Stricter diagnostic checks and the same 20 literal requirements on Workshop and Coilback. |

“Fresh” means the workflow skipped restoring the prior Bazel disk cache. It still used the pinned community compiler, and later targets could reuse objects built in the same run. The two runs at fc1d3b0 produced identical SHA-256 values for every recorded executable and the Base64 observation stream. The raw log files differ in timestamps, invocation identifiers and timing. These runs establish reproducibility on these runners only.

## Transfer across two libraries

The [third archive](clients/50537039518.zip) adds the actual generated programs, build transcripts, source revisions and client binary hashes for both library adapters. Both accepted the same 20 requirements and refused a client asking for the wrong first byte. The negative example required byte 47 (slash) where both libraries supplied byte 43 (plus). The study controlled the input and checked the diagnostic in addition to the build status. The deliberate error was in our expected value.

The SHA-256 of that GitHub artifact is `675f44be3c9b7e72fe1e55f869f440dffdaaf28f93e5facd86b60809e7e6d835`. The [offline tests](../tests/test_archives.py) regenerate the client sources, check both negative diagnostics and compare the recorded observations between runs.

## Offline checks

From the repository root, using Python 3.11 or later, run

```sh
python3 research/verify_native.py --check-sources
python3 -m unittest discover -s tests -p test_archives.py -v
```

The first command checks the two paired archives, including the recorded source hashes, both specific proof failures, and the expected digest of the 534 calls. The second checks the third archive and compares it with the two earlier runs. Neither command runs a compiler, checks a fresh proof, executes archived code or contacts a server.
