# When half a unit gives two legal answers

[rattleR at 8848ef5](https://github.com/oryxonchain/rattleR/tree/8848ef59dcb02ea04e4e2f64e2b7c172910a0c96) rounds chart labels and bar widths to the nearest integer. At a tie, its [reference rule](https://github.com/oryxonchain/rattleR/blob/8848ef59dcb02ea04e4e2f64e2b7c172910a0c96/proof/README.md#two-formulations) selects the even integer. The [upstream tests](https://github.com/oryxonchain/rattleR/blob/8848ef59dcb02ea04e4e2f64e2b7c172910a0c96/tools/test_kernel.py#L23-L25) check this for every integer numerator from 0 through 9,000.

The [Rattle postconditions](https://github.com/oryxonchain/rattleR/blob/8848ef59dcb02ea04e4e2f64e2b7c172910a0c96/kernel/src/lib.rt#L25-L45) bound the rounding error. That distinction is [documented by the project](https://github.com/oryxonchain/rattleR/blob/8848ef59dcb02ea04e4e2f64e2b7c172910a0c96/kernel/README.md#what-the-contract-says). **The original code returned the expected result on every call.** The maintenance question is whether the written contract alone would prevent a future change to the tie rule.

## The smallest example

For `label_tenths(3)`, the unrounded label is 3 / 6 = 0.5. Rounding to even gives 0. The kernel's two inequalities allow both 0 and 1. The upper bound of 1,500 admits both. A neighboring case like 4 / 6 admits only 1.

| Call | Unrounded | Required | Also permitted |
| --- | ---: | ---: | ---: |
| `label_tenths(3)` | 0.5 | 0 | 1 |
| `label_tenths(9)` | 1.5 | 2 | 1 |
| `bar_width(15)` | 0.5 | 0 | 1 |
| `bar_width(45)` | 1.5 | 2 | 1 |

## Check the actual contract

Run these commands from a Witness checkout with Python 3.11 or later. The first command downloads four [pinned kernel files](../../native/rounding/kernel.py) into a new directory, verifies SHA-256 values and never executes those files. You can also point the audit at an existing checkout of the linked revision.

```sh
python3 native/rounding/kernel.py out/rounding-kernel
PYTHONPATH=src python3 -m rattle_witness audit out/rounding-kernel/src/lib.rt \
  examples/rounding/label_tenths.json --exact --examples 3
```

The audit intentionally exits 1. It shows the three ties in the small record and cites the two postconditions that permit each alternative. Try [bar_width.json](bar_width.json) for the second function. To check the entire domain, run

```sh
PYTHONPATH=src python3 -m examples.rounding.check out/rounding-kernel/src/lib.rt
```

[The checker](check.py) validates both example records against exact rational arithmetic. It evaluates the original clauses for all 9,001 inputs per function, then repeats after adding the proposed clauses. An error bound of one half restricts any integer result to the floor or ceiling, so those candidates suffice for these specific formulas. It finds 1,500 extra answers for the label and 300 for the width. With the proposed clauses, it finds zero.

## Check whether a different implementation really passes

In a [native Rattle workflow](https://github.com/burhankhatri/rattle-witness/actions/runs/50545514213), we changed the branch deciding ties in a temporary copy. Every exact half rounded to odd. The [generator](../../native/rounding/kernel.py) keeps the original postconditions unchanged in this alternative. We built the unmodified version first, then the alternative, then repeated both builds with one additional clause per function.

| Implementation | Rattle contract | Native verdict | Wrong labels | Wrong widths |
| --- | --- | --- | ---: | ---: |
| Upstream | Upstream | Passed | 0 | 0 |
| Ties to odd | Upstream | Passed | 1,500 | 300 |
| Upstream | With parity clauses | Passed | 0 | 0 |
| Ties to odd | With parity clauses | Both return proofs rejected | No run | No run |

The [executable comparison](../../native/rounding/sweep.py) checks every input against exact fractions. Counts are function calls. Some numerators affect both functions. Upstream's tests would already catch the alternative. The additional value is making the same behavior mandatory for any implementation checked against the stronger contract.

For `label_tenths`, the additional clause is

```rust
ensures { s % 6 ≡ 3 → result % 2 ≡ 0 }
```

For `bar_width`, the additional clause is

```rust
ensures { s % 30 ≡ 15 → result % 2 ≡ 0 }
```

The original and strengthened builds emitted identical result streams. A [second run with the source audit](https://github.com/burhankhatri/rattle-witness/actions/runs/50546129757) reproduced the three executable hashes and all three result summaries. The rejected alternative produced counterexamples at exactly 3 and 15 in the Rattle diagnostics. Both changes are experimental controls in this repository. No upstream changes were made.

## Evidence and scope

The [native artifact](../../evidence/rounding/50545514213.zip) comes from [commit 4e25344](https://github.com/burhankhatri/rattle-witness/commit/4e25344f753796dafe730d6f43f6bcc6558c9738). It includes logs, stream summaries and source, caller, compiler and binary hashes. Its SHA-256 is `a624bf793321218bdfd7dc4e4e3ca64c919c743860d835999ca09e88bba52c7d`. To check the archive and recompute the expected streams without downloading the kernel or running a compiler, use

```sh
PYTHONPATH=src python3 -B -m unittest discover -s tests -p test_rounding_archive.py -v
```

[The workflow](../../.github/workflows/rounding.yml) uses a checksum-pinned community compiler and a restored library cache on Linux x86-64. It builds the four upstream kernel files with separate Witness callers. Its results cover the two scalar functions. They say nothing about arbitrary R programs, the separate SMT model, or actual chart rendering.
