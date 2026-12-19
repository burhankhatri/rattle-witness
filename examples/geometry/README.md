# Check a Rattle bound against a C caller

The [fixed-point geometry example in rattle-mir2c](https://github.com/cokeandrice/rattle-mir2c/blob/bb431669b8edaf9e713c170ae4c39b4e67aa1f5e/README.md#L62-L68) documents that its absolute-difference postcondition is a bound. The [C tests](https://github.com/cokeandrice/rattle-mir2c/blob/bb431669b8edaf9e713c170ae4c39b4e67aa1f5e/examples/fixed_geo/tests/test_c11.c#L33-L36) require exact values. A maintainer can ask which of those expectations a caller could recover from the written contract.

For example, the input pair `(-180000000, 180000000)` passes the [signed coordinate predicate](https://github.com/cokeandrice/rattle-mir2c/blob/bb431669b8edaf9e713c170ae4c39b4e67aa1f5e/examples/fixed_geo/specs/Lib.antt#L6-L8). The C test requires 360,000,000. The [postcondition at line 18](https://github.com/cokeandrice/rattle-mir2c/blob/bb431669b8edaf9e713c170ae4c39b4e67aa1f5e/examples/fixed_geo/src/lib.rt#L14-L25) also permits 25, the answer for a different pair. Witness can check this directly from the source and the separately supplied definition of `specs.ValidCoord`.

From the Witness checkout, fetch an isolated copy of the pinned project. Skip the fetch if you already have that revision.

```sh
git init -q out/geometry-source
git -C out/geometry-source fetch --quiet --depth=1 --no-tags \
  https://github.com/cokeandrice/rattle-mir2c.git bb431669b8edaf9e713c170ae4c39b4e67aa1f5e
git -C out/geometry-source checkout --quiet --detach FETCH_HEAD
geo=out/geometry-source/examples/fixed_geo
PYTHONPATH=src python3 -m examples.geometry.check "$geo"
```

The [example checker](check.py) verifies all three upstream file hashes. It compares the [four reviewed examples](abs-difference.json) with the C assertions and Python integer arithmetic, then checks all eight input and candidate combinations against the unmodified Rattle clauses. It expects four extra permissions and exits zero when the study reproduces.

For an ordinary review, the following command returns exit 1 for the same findings.

```sh
PYTHONPATH=src python3 -m rattle_witness audit "$geo/src/lib.rt" \
  examples/geometry/abs-difference.json --spec "$geo/specs/Lib.antt" --exact --examples 4
```

This is a source-only example of an explicitly limited guarantee. It makes no claim of an incorrect runtime answer. The small checker recognizes only these four fixed C assertions. It neither runs C nor checks a compiler verdict. The [rounding experiment](../rounding/README.md) separately tests whether a changed implementation builds with native Rattle.
