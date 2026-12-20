# Native calendar evidence

[View all 60 mismatches as a table](mismatches.csv). The CSV is derived from the original sweep report.

These are the original GitHub Actions artifacts. They contain source fingerprints, build logs, probe statuses and executable hashes. The three complete sweeps also include every mismatch. No executables are included.

| Commit and workflow | Archive | SHA-256 |
| --- | --- | --- |
| [439ce36](https://github.com/burhankhatri/rattle-witness/commit/439ce367454560fe16e627b458b533ec1c18b7ce) · [Five dates on each build](https://github.com/burhankhatri/rattle-witness/actions/runs/50543054433) | [50543054433.zip](50543054433.zip) | `ca389fd675f81504e790787b2bfdc81b6c0797dc63fc4d71f5c8860598a25251` |
| [71cffd3](https://github.com/burhankhatri/rattle-witness/commit/71cffd3c2dae8cf515a679d51d3d1c023ff8f94f) · [Five probes and every valid date](https://github.com/burhankhatri/rattle-witness/actions/runs/50543453163) | [50543453163.zip](50543453163.zip) | `8b7a47524d0953b575c6ebb6a5cd5c0c8b93345ce3c3168ffc65e8f80ec522ef` |
| [e234c62](https://github.com/burhankhatri/rattle-witness/commit/e234c62dd6c098b68078679bd13c966ffc20cea2) · [Rebuilt without restoring the library cache](https://github.com/burhankhatri/rattle-witness/actions/runs/50548310588) | [50548310588.zip](50548310588.zip) | `f36958821aa17e089ff4df09f09c6e8771bf6fe6b854ca124542a557f0b6090f` |
| [e234c62](https://github.com/burhankhatri/rattle-witness/commit/e234c62dd6c098b68078679bd13c966ffc20cea2) · [Same revision with library cache](https://github.com/burhankhatri/rattle-witness/actions/runs/50548310891) | [50548310891.zip](50548310891.zip) | `e6bb947e16b901e1a09b45f3ac71cbab53361807da06a7a1b897913c53069300` |

[The separate caller](../../native/calendar/probe/src/main.rt) exits zero when it reproduces all five recorded values. In the original build this includes the two wrong answers for January 1 and February 29 of year zero. The [driver](../../native/calendar/check.sh) updates only those two expectations for the repaired probe. The exhaustive stream uses the same input generator, expected values and Rattle client for both variants.

## Does the result depend on a prior library build?

The two runs of e234c62 used separate hosted runners. The first skipped cache restoration. The second had a cache hit. All four executable hashes, both complete sweep summaries, input fingerprints, compiler hashes, probe exits and source manifests match byte for byte, including the earlier sweep at 71cffd3. Elapsed times and temporary paths in the build logs differ. On a trusted main branch, the workflow's `fresh` input requests the same uncached start.

Skipping restoration rebuilds the standard library using the pinned community compiler. Both variants in one run may share intermediate build products. This experiment does not rebuild the compiler from source.

To inspect the two native result summaries from the repository root, run

```sh
unzip -p evidence/calendar/50543453163.zip original/sweep.json
unzip -p evidence/calendar/50543453163.zip repaired/sweep.json
PYTHONPATH=src python3 -B -m unittest discover -s tests -p test_calendar_archive.py -v
```

The [case study](../../examples/calendar/README.md) describes the inputs, independent calculations and proposed repair. See [the pinned source](../../third_party/rattle-seeds/README.md), [toolchain setup](../../ci/bootstrap.sh) and [native workflow](../../.github/workflows/calendar.yml) to review the build. All runs used Linux x86-64 and the same checksum-pinned community compiler. The archive hashes check consistency with the recorded artifacts. They do not authenticate the toolchain or replace rerunning the experiment.
