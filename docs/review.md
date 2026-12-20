# Review two Rattle revisions

Use `review` to tell a new regression apart from a pre-existing gap. Both revisions receive the same inputs, expected results and alternative candidates. The command always checks every candidate in the chosen finite domain. It evaluates [supported source clauses](source-audit.md) without executing the source.

## Reproduce a repair from the checkout

This snippet applies the proposed calendar patch in a temporary directory and checks the original and repaired declarations against one independently calculated example. Use Python 3.11+ and Git.

```sh
(
  set -eu
  temp=$(mktemp -d)
  trap 'rm -rf "$temp"' EXIT
  seed=third_party/rattle-seeds/civil_time
  cp -R "$seed" "$temp/civil_time"
  (cd "$temp" && git apply "$OLDPWD/examples/calendar/year-zero.patch")
  PYTHONPATH=src python3 -m rattle_witness review \
    "$seed/src/lib.rt" "$temp/civil_time/src/lib.rt" examples/calendar/first-day.json \
    --spec "$seed/specs/Lib.antt" --fail-on any
)
```

Two findings resolve for the same date. The signed function can now return the correct day, −719528, and the new clause excludes the observed wrong answer, −719162. Reversing the files reports two introduced findings and exits 1. The [native sweep](../examples/calendar/README.md) checks runtime behavior independently.

## Check a working change in another project

With Witness installed and the previous version committed at HEAD, extract the base source and its specification. Adapt the paths and function to the project.

```sh
(
  set -eu
  temp=$(mktemp -d)
  trap 'rm -rf "$temp"' EXIT
  git show HEAD:src/lib.rt > "$temp/base.rt"
  git show HEAD:specs/Lib.antt > "$temp/base.antt"
  rattle-witness review "$temp/base.rt" src/lib.rt --tests is_leap_year \
    --base-spec "$temp/base.antt" --head-spec specs/Lib.antt --examples 3
)
```

With `--tests`, direct literal assertions come from the **base** by default, even if the candidate rewrote the tests. Pass `--test-source reviewed.rt` to select a separate file. For a wider candidate set, replace `--tests FUNCTION` with the path to a [reviewed record](format.md) containing only callable examples and no observations. Use `--spec` for one shared file or the two revision-specific options for separate files. The command rejects changes in argument types, arity or result type. It permits parameter renaming.

## Read the verdict

| Status | Meaning |
| --- | --- |
| Introduced | A required call became blocked or a result check started failing. |
| Newly checked | A formerly blocked call became available, exposing a failing result check. |
| Persistent | The same call or result failed in both revisions. |
| Resolved | A blocked call became available or a previously failing result check passed. |
| Masked | A new precondition blocked a call, preventing reassessment of an old result problem. |

A lost call can mask several result problems. A change in source line numbers alone never creates a new issue. The count of findings includes distinct result candidates, so one call can produce multiple findings. `--examples N` controls displayed detail per status and category. Counts always include the full selection. JSON includes the line references, clauses, input digests and numbers of checked pairs per side. Use `--format markdown` for a pull request summary.

Exit 1 covers introduced and newly checked problems by default. Use `--fail-on any` to include persistent problems, or `--fail-on never` to report differences without failing. A successful default review can still have existing problems. Invalid or unsupported input exits 2. A passing review says nothing about inputs or candidate outputs outside the selection.
