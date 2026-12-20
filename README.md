# Rattle Witness

[![Tests](https://github.com/burhankhatri/rattle-witness/actions/workflows/test.yml/badge.svg)](https://github.com/burhankhatri/rattle-witness/actions/workflows/test.yml)
[![Native Rattle](https://github.com/burhankhatri/rattle-witness/actions/workflows/native.yml/badge.svg)](https://github.com/burhankhatri/rattle-witness/actions/workflows/native.yml)
[![Calendar](https://github.com/burhankhatri/rattle-witness/actions/workflows/calendar.yml/badge.svg)](https://github.com/burhankhatri/rattle-witness/actions/workflows/calendar.yml)

**Can a proved function return an answer your tests forbid?** Witness checks Rattle contracts against concrete examples and points to the clause or test behind a disagreement.

## A real calendar error

In [rattle-seeds `civil_time` at 4e7ee0d](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L88-L102), January 1 of year zero and January 1 of year one produce the same Unix day. The written contract excludes the correct answer for all 60 days before March of year zero.

| Native Rattle build | Valid dates checked | Wrong results |
| --- | ---: | ---: |
| Unchanged library | 3,652,425 | 60 |
| Our proposed repair | 3,652,425 | 0 |

Both builds passed Rattle's checks. [Read the case study](examples/calendar/README.md) · [Inspect the native run](https://github.com/burhankhatri/rattle-witness/actions/runs/50543453163) · [Review the patch](examples/calendar/year-zero.patch)

### Try it in a checkout

Python 3.11+ with no runtime dependencies. These two examples intentionally return exit code 1.

```sh
seed=third_party/rattle-seeds/civil_time
PYTHONPATH=src python3 -m rattle_witness audit "$seed/src/lib.rt" \
  examples/calendar/first-day.json --spec "$seed/specs/Lib.antt" --exact
```

```text
days_from_civil  |  1 calls  ·  2 results checked  ·  exact within candidates
1 × postcondition excludes a required result
  days_from_civil(0, 1, 1) → -719528
  Line 96  neg_ℤ (pos 719468) ≤ℤ result
1 × postcondition permits an unwanted result
  days_from_civil(0, 1, 1) → -719162
  Expected one of [-719528]
  Satisfies all postconditions on lines 96, 97, 98

Finite scalar clauses only. No program execution or proof checking.
```

**Already have tests?** Use their literal assertions as expectations. This second example needs no JSON. It finds two cases where the leap-year contract permits the opposite of what the library's own tests require. The leap-year implementation itself is correct on both cases.

```sh
PYTHONPATH=src python3 -m rattle_witness audit \
  third_party/rattle-seeds/civil_time/src/lib.rt --tests is_leap_year --exact --examples 2
```

[Source audit](docs/source-audit.md) covers a small subset of scalar clauses and literal assertions. It checks candidate results without running programs. The native workflow independently measures actual behavior.

### Can a different implementation pass the same proof?

[In rattleR](examples/rounding/README.md), the original implementation correctly rounds halfway cases to even. Its published Rattle bounds also accept an implementation that rounds every tie to odd. That alternative changed 1,500 labels and 300 bar widths in our [native sweep](https://github.com/burhankhatri/rattle-witness/actions/runs/50545514213). Adding one clause per function preserved every original result and let Rattle reject both changes. The upstream project documents the distinction between bounds and its separate rounding tests.

## Review a pull request

Run `rattle-witness review base.rt head.rt --tests is_leap_year` to hold the old tests fixed while checking both contracts. By default, existing problems stay visible and new ones fail the check. Blocking a previously valid call cannot make its old result problems count as fixes. [Try a calendar repair and its reverse](docs/review.md).

## Compare two finite contracts

[We ran this experiment in Rattle](evidence/README.md). The original implementation of `max(1, 2)` returned 2 before and after we weakened its contract to require only an upper bound. A replacement that always returns 255 passed the weaker contract and failed the original one.

```console
$ rattle-witness demo
max  |  2 inputs, 2 candidate outputs
Shared calls 2  ·  paired observations 2  ·  changed results 0
Missing observations  base 0, head 0

newly allowed          1   max(1, 2) may now return 255

Finite records only. No Rattle proof or program execution.
```

### Install the CLI

From the checkout, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
rattle-witness demo
rattle-witness compare examples/max/base.json examples/max/upper-bound.json --fail-on never
```

For a checkout without installation, use `PYTHONPATH=src python3 -m rattle_witness demo`.

## Reproduce the native observations offline

```sh
rattle-witness compare evidence/records/exact.json evidence/records/weak_original.json --fail-on never
python3 research/verify_native.py --check-sources
```

[The cached run](https://github.com/burhankhatri/rattle-witness/actions/runs/50535870989) and [fresh run](https://github.com/burhankhatri/rattle-witness/actions/runs/50536298230) produced matching executable hashes. The [transfer experiment](https://github.com/burhankhatri/rattle-witness/actions/runs/50537039518) checked 20 literal requirements in each of two Base64 libraries. Both refused the planted error. The archived results are small enough to inspect without downloading a compiler.

## Review a change

| Try these two files | What to look for |
| --- | --- |
| [Exact maximum](examples/max/base.json) and [upper bound](examples/max/upper-bound.json) | Three newly permitted pairs. All observed results stay the same. |
| [Exact maximum](examples/max/base.json) and [restricted calls](examples/max/restricted.json) | A previous caller loses access. |
| [Base64](examples/base64/base.json) and [body swap](examples/base64/body-swap.json) | Two changed observations violate an unchanged rule. |
| [Base64](examples/base64/base.json) and [joint swap](examples/base64/joint-swap.json) | The implementation and rule move together. Both agree internally yet two new answers become legal. |

```sh
rattle-witness compare examples/base64/base.json examples/base64/joint-swap.json \
  --format markdown --report run.json --fail-on never
rattle-witness replay run.json examples/base64/base.json examples/base64/joint-swap.json \
  --fail-on never
```

A comparison exits 1 by default for lost calls, newly permitted results or violations. Invalid evidence exits 2. The CLI never overwrites a report. A replay recomputes the findings and checks both input hashes. See the [record format and policy guide](docs/format.md) or [export records from Python](examples/export_max.py).

## Check a real Rattle client

Generate a separate caller from a reviewed example, then check the exact generated source before a native build. This command compares the three checked-in client files without executing Rattle.

```sh
rattle-witness caller examples/max/base.json --crate exact --args 1 2 --out native/max/exact_caller --check
```

[Caller generation](docs/callers.md) covers a narrow u8 signature. The [maximum experiment](native/max/README.md) checks an alternative implementation and two deliberate proof failures. The [Base64 replay](native/base64/README.md) exercises 534 calls. The [codec client generator](native/clients/README.md) checks the same library requirements against two projects.

## Evidence and scope

The compare and replay commands use explicit finite JSON records. The audit command reads a limited source subset. Neither path executes supplied programs or certifies Rattle proofs. The report is only as reliable as the recorded permissions, observations and domain. The [native study](research/NATIVE-PROTOCOL.md) tests the stronger claim separately.

The [research suite](research/README.md) exhausts 65,536 pairs of byte inputs for maximum. Weakening equality to an upper bound adds 5,559,680 possible input/output combinations. A separate experiment checks all 2,016 single alphabet swaps in a synthetic Base64 codec. Two full-alphabet fixtures catch the 1,430 swaps missed by the initial 20 cases. The maximum and Base64 experiments use planted changes. The calendar finding comes from the original upstream source.

```sh
python -B -m unittest discover -s tests
(cd research && python -B -m unittest discover && python -B reproduce.py)
```

This is an independent project. See [upstream attribution](native/max/ATTRIBUTION.md) for adapted Rattle examples. [Rattle](https://github.com/anthropics/rattle) is an unmaintained research preview. The native workflow runs only on trusted main-branch changes. It uses a checksum-pinned [community bootstrap compiler](https://github.com/iluebbe/coilback/releases/tag/toolchain-3237c14) with pinned Rattle source. A matching hash identifies the binary and does not verify its provenance.
