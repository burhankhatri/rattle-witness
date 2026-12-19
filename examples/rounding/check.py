"""Compare the rattleR rounding postconditions with its independent tie policy.

Run from a Witness checkout with PYTHONPATH=src python3 -m examples.rounding.check PATH.
PATH is the pinned upstream kernel/src/lib.rt. No upstream code is run here.
"""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

from native.rounding.kernel import variant
from native.rounding.sweep import FUNCTIONS, LIMIT
from rattle_witness.audit import audit
from rattle_witness.clauses import extract
from rattle_witness.snapshot import snapshot

HERE = Path(__file__).resolve().parent


def fixture(name: str, divisor: int) -> bytes:
    half = divisor // 2
    tests = [0, half - 1, half, half + 1, divisor, divisor + half, LIMIT - half, LIMIT]
    candidates = sorted({0, 1, 2, LIMIT // divisor - 1, LIMIT // divisor})
    return snapshot(
        name,
        inputs=[(n,) for n in tests],
        outputs=candidates,
        permits=lambda args, y: y == round(Fraction(int(args[0]), divisor)),
    )


def sweep(source: bytes, name: str, divisor: int) -> dict:
    contract = extract(source.decode("utf-8"), name)
    extras = []
    for s in range(LIMIT + 1):
        env = contract.bind((s,))
        if contract.failures(contract.requires, env):
            raise ValueError(f"{name} unexpectedly rejects {s}")
        # The two source inequalities put the result within 1/2 of s / divisor.
        # Among integers, only floor and ceiling can be within that interval.
        q, r = divmod(s, divisor)
        candidates = {q, q + int(r != 0)}
        permitted = {
            value
            for value in candidates
            if not contract.failures(contract.ensures, {**env, "result": value})
        }
        expected = round(Fraction(s, divisor))
        if expected not in permitted:
            raise ValueError(f"{name}({s}) excludes {expected}")
        for other in sorted(permitted - {expected}):
            if 2 * r != divisor or other % 2 != 1:
                raise ValueError(f"unexpected permission at {name}({s})")
            extras.append([s, expected, other])
    return {"inputs": LIMIT + 1, "extras": len(extras), "first": extras[:2], "last": extras[-1:]}


def check(source: bytes) -> dict:
    results = {}
    for mode in ("original", "even_rule"):
        candidate = variant(source, mode)
        results[mode] = {}
        for name, divisor in FUNCTIONS.items():
            data = fixture(name, divisor)
            if (HERE / f"{name}.json").read_bytes() != data:
                raise ValueError(f"{name} fixture differs from the exact-rational oracle")
            report = audit(candidate, data, exact=True)
            target = 3 if mode == "original" else 0
            if report["counts"] != {
                "blocked_calls": 0,
                "excluded_results": 0,
                "extra_results": target,
            }:
                raise ValueError(f"{mode} {name} finite audit changed")
            observed = sweep(candidate, name, divisor)
            if observed["extras"] != (LIMIT // divisor if mode == "original" else 0):
                raise ValueError(f"{mode} {name} permission count changed")
            results[mode][name] = observed
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pinned rattleR kernel/src/lib.rt")
    args = parser.parse_args()
    print(json.dumps(check(args.source.read_bytes()), indent=2, sort_keys=True))
