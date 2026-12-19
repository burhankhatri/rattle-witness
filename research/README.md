# Rattle research pilot

**The question**
Can an independent example catch the loss of a guarantee while every observed result stays the same?

This directory contains two offline experiments and the [initial native protocol](NATIVE-PROTOCOL.md). The Python models use deliberately constructed changes. The [native evidence](../evidence/README.md) comes from separate Linux runs.

## Reproduce

Use CPython 3.12 with its standard library. From the directory containing this file, run

```sh
python3.12 -B -m unittest discover -v
python3.12 -B reproduce.py
```

The tests also check the archived native observations and negative controls. The finite tests include independent enumeration of 258,048 pairs of small models, cross-checks of the analytic counts, malformed data checks, and a test that a changed result fails comparison without rewriting the reference. A successful reproduction prints two PASS lines and a scope reminder. A mismatch returns 1 and prints a unified diff. An exception is an incomplete run. No network calls, installed packages or random seeds are needed.

To inspect the full reports, open `expected/contracts.json` and `expected/swaps.json`. To obtain fresh observations on stdout without comparing against snapshots, run

```sh
python3.12 -B contract_lab.py
python3.12 -B swap_lab.py | python3.12 -m json.tool
```

The public entry points are `contract_lab.run()` and `swap_lab.run(path)`. Stable JSON snapshots exclude machine names, version strings, timings and filesystem locations. Reproduction prints Python and host information separately. The snapshots are regression checks for the experiment. They were produced after the experiments were designed, so they supply no held-out evidence.

## What to inspect first

1. Open `expected/contracts.json` and compare `max_weakened` with `max_alternate_body`. The first keeps the same implementation. The second always returns 255 under the same weakened promise. Both permit the pair ((1, 2), 255).
2. Inspect `b64_body_only` versus `b64_joint_change`. A body-only B/C swap violates the original contract on eight one-byte inputs. If the specification and implementation change together, those eight body violations disappear. The separate baseline still identifies a change in the permitted outputs.
3. Inspect `expected/swaps.json`. The original 20 fixtures miss 1,430 of 2,016 two-symbol swaps. Adding a single full-alphabet vector in each direction catches every swap in this fault family. This says nothing about unrelated defects.
4. Inspect the [native evidence](../evidence/README.md) and run `python3.12 -B verify_native.py --check-sources` to check the archived results against the source files.

## Experiment design

### Finite contracts

`contract_lab.compare` takes an ordered input collection, an explicit output tuple and two models. A model has an eligibility/result function and a body. The eligibility function returns None for an excluded call and a nonempty frozen set of permitted results otherwise. An empty result set on an eligible input invalidates this model of a total function. The program rejects duplicate domain values and spurious proposed witnesses. The enumerated domains use ordinary Python integers, tuples and strings. Do not mix types with equal Python hashes and equality, such as True and 1.

On each shared input the experiment counts set differences in both directions. It separately counts observed result changes and each implementation's violations on its own eligible inputs. One removed call contributes one lost input, regardless of how many outputs were allowed. The selected witness is checked against both relations.

- **Maximum** ranges over 256 × 256 inputs and 256 possible outputs. Under the old rule the result is the larger input. The new rule admits any byte at least that large. For an output y, exactly y² ordered inputs now permit that output in addition to the prior result. The sum of the squares from 0 to 255 is 5,559,680. Constant 255 changes the output on precisely 255² inputs.
- **Base64** ranges over 256 single bytes and the 256 canonical one-byte encodings. The loose rule intentionally permits every word in that bounded universe. It adds 256 × 255 = 65,280 pairs. This is a constructed weakening. It should never be attributed to the upstream encoder.

### Alphabet swaps

The first 20 JSONL records are the original smoke cases, including LF endings. Their SHA-256 is `0636a6a320512ccc1277b01733539cf35a662572a026555098efccf3452b6bad`. The final two records pack the six-bit indices 0 through 63 into 48 bytes and check forward and inverse directions against the ordered [RFC 4648 alphabet](https://www.rfc-editor.org/rfc/rfc4648.html#section-4). The complete file's SHA-256 is `ee030b7fd915cf18548387a58ac1a4c2ccd89176cb8b17dc344493d644196498`.

Each trial applies one transposition to the same alphabet for encoding and decoding. Padding is fixed. Transpositions are self-inverse. Strict decoding requires recoding to reproduce the input exactly. The simulator computes a status and two byte streams for each fixture. It never starts the workshop programs. Each trial is detected on the first violated fixture. There are no sampled pairs. The two additional cases were designed after inspecting the weakness, so their result measures deterministic coverage of one known fault family.

### Upstream evidence

`guarantees.tsv` records the 61 distinct paths ending in Guarantee.antt returned by the GitHub code search for both `"main-guarantee"` and `"its_claim"` in anthropics/rattle. All links point to commit 3237c1496bb7566637d2bacf51c67d8c984d4e56. Of these paths 54 begin with rattle/tests/. The list documents a pattern in one repository. It does not measure independent users, authorship effort, maintenance frequency or buying interest.

To cross-check the inventory locally in a trusted checkout of that revision, without compiling anything, run

```sh
git grep -l -e 'main-guarantee' -- ':(glob)**/Guarantee.antt' | while IFS= read -r path; do
  grep -q 'its_claim' "$path" && printf '%s\n' "$path"
done | LC_ALL=C sort
```

Search indexing may omit paths. Treat any extra paths as additions to investigate. The TSV is an observed search result, not an assertion of completeness.

## Research context

[IronSpec, OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/goldweber) established specification testing and mutation techniques. [DafnyCert, preprint](https://arxiv.org/abs/2611.15548) gives closely related certificates using alternate implementations and distinguishing inputs. [Rattle Diff](https://github.com/MacHatter1/rattle-diff/blob/main/docs/analysis.md) and [rattle-audit](https://github.com/dhruvildarji/rattle-audit) are useful comparison tools. The proposed research asks whether independent, replayable checks across Rattle revisions reduce review work. Neither novelty nor demand has been established.
