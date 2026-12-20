# Two New Year's Days map to the same Unix day

In [civil_time 0.1.1 at 4e7ee0d](https://github.com/apenugon/rattle-seeds/tree/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time), `days_from_civil(0, 1, 1)` and `days_from_civil(1, 1, 1)` both return `-719162`. The dates are 366 days apart. The library accepts year zero, but its [postcondition at line 96](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L88-L102) rules out the right answer for January and February of that year.

| Valid input | Expected Unix day | Original native result | Proposed repair |
| --- | ---: | ---: | ---: |
| 0000-01-01 | −719528 | −719162 | −719528 |
| 0000-02-29 | −719469 | −719103 | −719469 |
| 0000-03-01 | −719468 | −719468 | −719468 |
| 0001-01-01 | −719162 | −719162 | −719162 |
| 1970-01-01 | 0 | 0 | 0 |

The [native sweep](https://github.com/burhankhatri/rattle-witness/actions/runs/50543453163) built both versions under Rattle and ran **3,652,425 valid dates per version**. All [60 original mismatches](../../evidence/calendar/mismatches.csv) were 366 days late. The repaired version had zero mismatches. This is an application-level specification and implementation error in this pinned revision. Both versions satisfied their own written contracts. No failure of Rattle's proof checker is implied.

## Reproduce the contradiction without installing a compiler

From the Witness repository root with Python 3.11 or later, run

```sh
seed=third_party/rattle-seeds/civil_time
PYTHONPATH=src python3 -m rattle_witness audit "$seed/src/lib.rt" \
  examples/calendar/first-day.json --spec "$seed/specs/Lib.antt" --exact
```

The command exits 1. The example asks for `-719528` and also tries `-719162`. The first fails the lower bound. The second satisfies all three postconditions. Witness reads the [original source](../../third_party/rattle-seeds/civil_time/src/lib.rt) and [predicate definitions](../../third_party/rattle-seeds/civil_time/specs/Lib.antt). The only independent input is a [one-call requirement](first-day.json). This command never executes the body. Running the native program separately tells us which result it actually returns.

With [january-february.json](january-february.json), all 60 required answers are excluded. With [controls.json](controls.json), all eight required answers pass. Run without `--exact` to ask only whether the expected values are possible.

## Why year zero matters

The [date and timestamp types](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L12-L28) explicitly include year zero. The forward function takes an unsigned year up to 9999. Every date in the failing interval meets its month and day preconditions. The inverse function's narrower year-one boundary does not restrict the forward function. The [Gregorian convention](https://docs.python.org/3/library/calendar.html) gives year zero a leap day. From the known March 1 value, going back 60 days reaches January 1.

[Hinnant's reference algorithm](https://howardhinnant.github.io/date_algorithms.html#days_from_civil) treats January and February as part of the preceding computational year. The [unsigned helper](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L62-L86) clamps that year to zero instead of going to −1. The result collides with the next year's January and February. Its unsigned return type cannot express a date before its March epoch.

## What the proposed change guarantees

[year-zero.patch](year-zero.patch) handles the first two months directly in the signed function. It makes their results exact in the postconditions and adjusts the dependent timestamp lower bound. It narrows the **public unsigned helper** to its representable domain starting March 1, year zero. Callers of that helper need to check this new precondition or use the signed API. The forward signed function keeps its input domain. Inverse functions are unchanged. This is a candidate change in this repository only.

A weaker repair could lower the bound while continuing to allow the observed wrong answer. Excluding year zero from the signed API would block all 60 examples. The [regression tests](../../tests/test_calendar.py) check both alternatives and the proposed repair over 60 inputs and 61 output candidates.

```sh
python3 examples/calendar/generate.py
PYTHONPATH=src python3 -B -m unittest discover -s tests -p 'test_calendar*.py' -v
```

## Check a second issue using only the library's tests

```sh
PYTHONPATH=src python3 -m rattle_witness audit \
  third_party/rattle-seeds/civil_time/src/lib.rt --tests is_leap_year --exact
```

The [existing assertions](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L309-L316) expect false for 1900 and true for 2024. The [two implications](https://github.com/apenugon/rattle-seeds/blob/4e7ee0d92c29f66f9c19b4340a8e11a98b28b30d/civil_time/src/lib.rt#L31-L39) also allow true for 1900 and false for 2024. The implementation contains the correct Gregorian check. This second finding concerns the strength of the specification alone and is outside the date-conversion patch.

## How to inspect the evidence

- [generate.py](generate.py) uses Python date subtraction. For year zero it shifts both dates by 400 years, preserving the Gregorian cycle.
- [The native driver](../../native/calendar/check.sh) first checks the vendor hashes and builds a separate Rattle caller against the unchanged library, then applies the patch to a temporary copy. Each build checks five literal results and runs a [binary stream](../../native/calendar/stream/src/main.rs) of all valid dates through a [range-checked wrapper](../../native/calendar/checked/src/lib.rt). The [sweep](../../native/calendar/sweep.py) enumerates calendar dates in order and increments the expected day once per date. The output manifests record every mismatch and SHA-256 values of the complete streams.
- [The archived runs](../../evidence/calendar/README.md) contain logs, hashes and reports, without executables. A [separate build without cache restoration](https://github.com/burhankhatri/rattle-witness/actions/runs/50548310588) reproduced all four executable hashes and both result summaries. The builds share a pinned community compiler. Its provenance remains a trust assumption.
- [An optional local check](../../research/calendar_bodies.py) uses `rustc` on the two Rust-compatible arithmetic bodies. Run `python3 research/calendar_bodies.py` with Git and Rust installed. This check omits the Rattle clauses and proofs.

The exhaustive count covers valid forward dates from 0000-01-01 through 9999-12-31. It makes no claim about invalid inputs, other functions, arbitrary implementations, later revisions or the incidence of this class of error in other libraries.
