"""Emit a finite relation on stdout. Install rattle-witness before running."""

from __future__ import annotations

import argparse
import sys
from itertools import product

from rattle_witness.snapshot import snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", choices=["exact", "upper"])
    args = parser.parse_args()
    sample = (0, 1, 2, 3, 255)
    sys.stdout.buffer.write(
        snapshot(
            "max",
            inputs=product(sample, repeat=2),
            outputs=sample,
            permits=lambda pair, y: y == max(pair) if args.revision == "exact" else y >= max(pair),
            observe=lambda pair: max(pair),
        )
    )


if __name__ == "__main__":
    main()
