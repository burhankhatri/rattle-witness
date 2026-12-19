# Check a Rattle contract against examples

A caller needs a particular answer. First check that the function accepts the call. Then check whether each written postcondition permits that answer. A single failing clause identifies a conflict even if the program has a valid proof of the written contract.

From an installed checkout, run either command below. Both findings deliberately exit 1.

```sh
seed=third_party/rattle-seeds/civil_time
rattle-witness audit "$seed/src/lib.rt" examples/calendar/first-day.json \
  --spec "$seed/specs/Lib.antt" --exact
rattle-witness audit "$seed/src/lib.rt" --tests is_leap_year --exact
```

## Pick a source of expectations

**For an independent check**, supply a [v1 record](format.md) with a nonempty list of required calls. Each case must have a nonempty `allowed` list and no `observed` field. Every listed answer must be possible under the contract. For a deterministic function, use one answer per call. Use the strings `"true"` and `"false"` for Boolean values. The [first day example](../examples/calendar/first-day.json) has one call and two candidates.

**For a quick review of an existing library**, use `--tests FUNCTION` instead of a file. Witness reads direct, single-line assertions under a top-level `#[test]` function in the same source file. It records the lines it used. Supported forms include

```rust
    assert!(is_leap_year(2024));
    assert!(!is_leap_year(1900));
    assert_eq!(days_in_month(2024, 2), 29);
```

Arguments and expected results must be integer or Boolean literals. The test attribute and function header occupy separate lines. The body uses four spaces or a tab and closes in column one. Duplicate assertions are folded together. Conflicting examples, absent selections and unsupported direct assertions produce an error. This narrow reader does not follow variables, expand macros, run tests or establish test coverage. Review the selected lines. Tests in the implementation repository can share its assumptions.

## Interpret the report

| Finding | What the example establishes |
| --- | --- |
| `blocked_calls` | A `requires` clause rules out a required input. The checker skips that call's results. |
| `excluded_results` | The call passes its preconditions, but a listed answer fails an `ensures` clause. |
| `extra_results` | With `--exact`, an unlisted candidate satisfies every checked postcondition. This alone says nothing about what the implementation returns. |

The default checks required answers only. With `--exact`, the checker also tries every other output in the record at each accepted call. When reading source tests, the candidates are both Boolean values or the distinct integer results in the extracted assertions. A single integer candidate cannot reveal another permitted result. Supply a record with additional candidates when the distinction matters.

The report counts every finding and prints the first example in argument order per category. JSON includes the source, specification and requirements digests. Use `--format markdown` for a CI summary or `--format json` for automation. Exit 0 means no differences within this selection. Exit 1 indicates a finding. Exit 2 indicates missing, invalid or unsupported input.

## Source subset

The reader handles one unambiguous single-line signature, simple names, fixed-width signed or unsigned integers and booleans. Put each `requires` or `ensures` on a single line with braces and the function body's opening brace on the following line. Clause labels are optional. Expressions can use literals, argument names, `result`, parentheses, `≡`, `<`, `≤`, `≤ℤ`, `→`, `×`, `¬`, natural remainder with a positive divisor, `pos`, `neg_ℤ` and signed subtraction `-ℤ`. A supplied `--spec` can define unary natural-number predicates with a declaration of the form `abbrev pub P : ℕ → Type 0` and a one-line equation immediately below. Predicate bodies cannot call other predicates.

Use reviewed, well-typed sources. The reader does not resolve modules, validate imports, check full AnTT types, parse arbitrary Rust syntax or evaluate function bodies. Supply the actual specification file imported by the function. Block comments and unknown evaluated expressions are rejected. Inputs are limited to 1 MiB per file, 128 tokens per expression and 250,000 candidate pairs. Run native Rattle separately to check proofs and runtime results.

## Use a stable requirement in CI

Keep the reviewed JSON under separate review from implementation changes. A change to both the examples and the contract can hide a regression. With Witness installed, the substantive check is one command.

```sh
rattle-witness audit src/lib.rt tests/required-dates.json --spec specs/Lib.antt --exact
```

See the [calendar case study](../examples/calendar/README.md) for a failing case, a proposed change and an independent native check.

### Check a new contract against a previous revision's tests

When a patch changes tests alongside the implementation, extract the examples from the reviewed parent. In a project with one Rattle library file, this shell snippet compares the working file to tests stored in the last commit. Adjust the two paths for your repository.

```sh
(
  set -eu
  base_tests=$(mktemp)
  trap 'rm -f "$base_tests"' EXIT
  git show HEAD:src/lib.rt > "$base_tests"
  rattle-witness audit src/lib.rt --tests is_leap_year --test-source "$base_tests" --exact
)
```

In CI, replace `HEAD` with the reviewed base commit and ensure that revision is present. The JSON report records the SHA-256 of the file supplying the tests separately from the file supplying the contract. Test line numbers always refer to the test file.
