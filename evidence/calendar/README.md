# Native calendar evidence

[View all 60 mismatches as a table](mismatches.csv). The CSV is derived from the original sweep report.

These are the original GitHub Actions artifacts. They contain source fingerprints, build logs, probe statuses and executable hashes. The second one also includes every mismatch in the full calendar sweep. No executables are included.

| Commit and workflow | Archive | SHA-256 |
| --- | --- | --- |
| [439ce36](https://github.com/burhankhatri/rattle-witness/commit/439ce367454560fe16e627b458b533ec1c18b7ce) · [Five dates on each build](https://github.com/burhankhatri/rattle-witness/actions/runs/50543054433) | [50543054433.zip](50543054433.zip) | `ca389fd675f81504e790787b2bfdc81b6c0797dc63fc4d71f5c8860598a25251` |
| [71cffd3](https://github.com/burhankhatri/rattle-witness/commit/71cffd3c2dae8cf515a679d51d3d1c023ff8f94f) · [Five probes and every valid date](https://github.com/burhankhatri/rattle-witness/actions/runs/50543453163) | [50543453163.zip](50543453163.zip) | `8b7a47524d0953b575c6ebb6a5cd5c0c8b93345ce3c3168ffc65e8f80ec522ef` |

[The separate caller](../../native/calendar/probe/src/main.rt) exits zero when it reproduces all five recorded values. In the original build this includes the two wrong answers for January 1 and February 29 of year zero. The [driver](../../native/calendar/check.sh) updates only those two expectations for the repaired probe. The exhaustive stream uses the same input generator, expected values and Rattle client in both runs.

To inspect the two native result summaries from the repository root, run

```sh
unzip -p evidence/calendar/50543453163.zip original/sweep.json
unzip -p evidence/calendar/50543453163.zip repaired/sweep.json
PYTHONPATH=src python3 -B -m unittest discover -s tests -p test_calendar_archive.py -v
```

The [case study](../../examples/calendar/README.md) describes the inputs, independent calculations and proposed repair. See [the pinned source](../../third_party/rattle-seeds/README.md), [toolchain setup](../../ci/bootstrap.sh) and [native workflow](../../.github/workflows/calendar.yml) to review the build. Both runs used a Linux x86-64 runner, the same checksum-pinned community compiler and a restored library cache. The archive hashes check consistency with the recorded artifacts. They do not authenticate the toolchain or replace rerunning the experiment.
