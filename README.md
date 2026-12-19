# Rattle Witness

Can a code change weaken a guarantee while every observed result stays the same?

A function returning the larger of two bytes should give 2 for `max(1, 2)`. If its contract now only requires an upper bound, a future implementation returning 255 also satisfies it. The code can stay exactly the same while its promise changes.

## Reproduce the experiments

From this checkout with Python 3.11 or later, run

```sh
cd research
python3 -B -m unittest discover -v
python3 -B reproduce.py
```

The [finite model](research/README.md) checks all 65,536 byte pairs. The weakened rule adds 5,559,680 possible input/output combinations. A separate Base64 experiment compares 2,016 synthetic alphabet swaps with two fixture sets.

These counts describe explicitly constructed Python models. The [native experiment](research/NATIVE-PROTOCOL.md) has a separate evidence standard. A failed proof alone cannot establish a lost guarantee.

This is an independent research project. [Rattle](https://github.com/anthropics/rattle) is an unmaintained research preview. The native workflow runs on trusted main-branch changes and uses a checksum-pinned [community bootstrap compiler](https://github.com/iluebbe/coilback/releases/tag/toolchain-3237c14) with pinned Rattle source. A matching hash identifies the binary and does not verify its provenance.
