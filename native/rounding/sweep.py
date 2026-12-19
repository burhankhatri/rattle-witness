"""Check a Rattle output stream against exact rational rounding to even."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from fractions import Fraction
from pathlib import Path

ROW = struct.Struct("<III")
LIMIT = 9000
FUNCTIONS = {"label_tenths": 6, "bar_width": 30}


def check(data: bytes, mode: str) -> dict:
    if mode not in ("original", "odd", "even_rule") or len(data) != (LIMIT + 1) * ROW.size:
        raise ValueError("unexpected variant or stream length")
    differences = {name: [] for name in FUNCTIONS}
    for index, (s, label, width) in enumerate(ROW.iter_unpack(data)):
        if s != index:
            raise ValueError(f"out-of-order result at row {index}")
        for (name, divisor), value in zip(FUNCTIONS.items(), (label, width)):
            required = round(Fraction(s, divisor))
            if value != required:
                differences[name].append((s, required, value))
            # Verify the precise alternative, including which way the tie moved.
            expected = required
            if mode == "odd" and s % divisor == divisor // 2:
                expected = (2 * s // divisor) - required
            if value != expected:
                raise ValueError(f"{mode} {name}({s}) gave {value}, expected {expected}")
    return {
        "variant": mode,
        "inputs_per_function": LIMIT + 1,
        "stream_sha256": hashlib.sha256(data).hexdigest(),
        "disagreements_with_ties_to_even": {
            name: {"count": len(rows), "first": rows[:2], "last": rows[-1:]}
            for name, rows in differences.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode")
    parser.add_argument("stream", type=Path)
    opts = parser.parse_args()
    print(json.dumps(check(opts.stream.read_bytes(), opts.mode), sort_keys=True, indent=2))
