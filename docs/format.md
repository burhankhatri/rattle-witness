# Finite contract records

Use a finite record to describe which calls a client can make, which outputs each call permits, and, optionally, which result was observed. Supply the same function, inputs and candidate outputs on both sides. The order of arrays can differ. The comparator checks all listed combinations, never unlisted inputs.

## One example

```json
{
  "format": "rattle-witness/v1",
  "function": "clamp",
  "outputs": [0, 1, 2],
  "cases": [
    {"args": [-1], "allowed": null},
    {"args": [0], "allowed": [0], "observed": 0},
    {"args": [1], "allowed": [1, 2]}
  ]
}
```

- `function` is a nonempty name. `outputs` is a nonempty set written as a JSON array with no duplicates.
- Each scalar is an integer or string. All candidate outputs share one type. Each argument position keeps its type, and all calls have one arity. Duplicate calls are invalid. Zero-argument functions use `[]`.
- `allowed: null` excludes a call. Omitting the whole case would hide that change, so both files must enumerate the same arguments. Excluded calls cannot have an observation.
- For a callable input, `allowed` is a nonempty array of distinct members of `outputs`. An empty array would make the rule impossible to meet, and the loader rejects it.
- Optional `observed` must be a member of `outputs`. A result outside the allowed set is a violation. To capture that result, include it in the candidate universe on both sides.
- Files must be UTF-8 JSON, at most 1 MiB each. Duplicate keys, extra fields, booleans, floats and mixed output types are rejected. The baseline must have at least one callable case.

## How a comparison is scored

Let A and B be the old and new allowed sets for a particular argument tuple. Call eligibility is considered before the output sets.

| Report field | Meaning |
| --- | --- |
| `lost_calls` | Only the base permits the call. |
| `gained_calls` | Only the head permits the call. |
| `newly_allowed` | Count each output in B but outside A, on shared calls. |
| `newly_forbidden` | Count each output in A but outside B, on shared calls. |
| `changed_results` | Both sides supplied an observation and those values differ. |
| `base_violations`, `head_violations` | Observations outside that side's allowed set, even on a call unique to that side. |

The first example in each category uses sorted argument order and then sorted output order. Missing observations are counted separately. With zero paired observations, zero changes means there were no pairs to compare. Use `--require-observed` to require observations on every eligible call.

## Exit codes

| Status | Meaning |
| --- | --- |
| 0 | Comparison met the selected policy, or the demo ran. |
| 1 | Findings triggered that policy. |
| 2 | Input or replay error, or an eligible observation is missing under strict observation mode. |

The default policy, `--fail-on regression`, flags lost calls, newly admitted outputs, or a violation on either side. A permitted change between observations alone does not trigger it. `--fail-on change` also flags gained calls, removed permissions and changed observations. `--fail-on never` is for inspection. It leaves status 2 intact.

## Reports and replay

```sh
rattle-witness compare examples/max/base.json examples/max/upper-bound.json \
  --report run.json --fail-on never
rattle-witness replay run.json examples/max/base.json examples/max/upper-bound.json \
  --fail-on never
```

The report records the input byte hashes and computed findings. It excludes paths, times and policy choices. Replay recomputes the canonical JSON independently from the two supplied files and checks the saved bytes exactly. Even a whitespace edit to a fixture changes its digest. The same findings can be reviewed under a different exit policy. A verified replay of a regression still exits 1 by default.

The CLI never executes a report, checks out source or contacts a service. A matching report confirms reproducibility under the current implementation. It does not authenticate its author. A report contains actual argument and output examples, so inspect it before sharing it.

## Integrating a trusted test suite

See [export_max.py](../examples/export_max.py). The Python helper accepts finite, ordered iterables, an optional precondition, a required permission predicate and an optional observation callback. Use pure callbacks. They come from your own Python process. A false precondition skips both the permission and observation callbacks.

```sh
python examples/export_max.py exact > old.json
python examples/export_max.py upper > new.json
rattle-witness compare old.json new.json --format markdown --fail-on never
```

Both example revisions use the same observation callback. This isolates a change to the contract. Real experiments should derive observations separately from the two implementations and supply expectations from an independently reviewed requirement. Keep inputs and candidate outputs fixed before looking at the results.
