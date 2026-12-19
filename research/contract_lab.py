"""Finite reference semantics for the proposed Rattle experiment.

Models are mathematical examples written here, never extracted from source.
Every allowed set is relative to a stated output universe. None means the
precondition is false. Empty sets on valid inputs invalidate the experiment.
"""
from __future__ import annotations

import base64
import itertools
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from typing import Generic, TypeVar

X = TypeVar("X")
Y = TypeVar("Y")


@dataclass(frozen=True)
class Model(Generic[X, Y]):
    allowed: Callable[[X], frozenset[Y] | None]
    body: Callable[[X], Y]


@dataclass(frozen=True)
class Result(Generic[X, Y]):
    input_count: int
    output_count: int
    shared_inputs: int
    lost_inputs: int
    gained_inputs: int
    newly_allowed_pairs: int
    newly_forbidden_pairs: int
    different_results_on_shared_inputs: int
    base_body_violations: int
    head_body_violations: int
    first_lost_input: X | None
    example_new_pair: tuple[X, Y] | None


def compare(
    inputs: Iterable[X],
    outputs: tuple[Y, ...],
    base: Model[X, Y],
    head: Model[X, Y],
    *,
    example: tuple[X, Y] | None = None,
) -> Result[X, Y]:
    """Count semantic differences and body violations independently.

    A requested example must be checked by the same relation as the count.
    Deterministic order comes from the passed iterables, never set iteration.
    """
    universe = frozenset(outputs)
    if not universe or len(universe) != len(outputs) or None in universe:
        raise ValueError("outputs must be distinct, nonempty and exclude None")
    seen: set[X] = set()
    shared = lost = gained = added = removed = different = 0
    bad_base = bad_head = 0
    first_lost = witness = None
    for x in inputs:
        if x is None or x in seen:
            raise ValueError("input values must be distinct and exclude None")
        seen.add(x)
        left, right = base.allowed(x), head.allowed(x)
        for allowed in (left, right):
            if allowed is not None and (
                not isinstance(allowed, frozenset) or not allowed or not allowed <= universe
            ):
                raise ValueError(f"invalid or unsatisfiable allowed set at {x!r}")
        if left is not None:
            old_value = base.body(x)
            bad_base += old_value not in left
        if right is not None:
            new_value = head.body(x)
            bad_head += new_value not in right
        if left is None:
            gained += right is not None
            continue
        if right is None:
            if lost == 0:
                first_lost = x
            lost += 1
            continue

        shared += 1
        different += old_value != new_value
        extra = right - left
        added += len(extra)
        removed += len(left - right)
        if extra and example is None and witness is None:
            witness = (x, next(y for y in outputs if y in extra))
        if example is not None and example[0] == x and example[1] in extra:
            witness = example

    if not seen or not (shared + lost):
        raise ValueError("no baseline input is callable")
    if example is not None and witness is None:
        raise ValueError("requested witness is not a newly allowed pair")
    return Result(len(seen), len(outputs), shared, lost, gained, added, removed,
                  different, bad_base, bad_head, first_lost, witness)


ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def word(x: int) -> str:
    """One byte turns into two six-bit indices and two pad characters."""
    if not 0 <= x < 256:
        raise ValueError("expected a byte")
    return ALPHABET[x >> 2] + ALPHABET[(x & 3) << 4] + "=="


def model_results() -> dict[str, Result]:
    """Exhaust the two declared finite domains, including the negative controls."""
    octets = tuple(range(256))
    words = tuple(map(word, octets))
    canonical = frozenset(words)

    def standard(x: int) -> str:
        return base64.b64encode(bytes([x])).decode("ascii")

    def swapped(x: int) -> str:
        return standard(x).translate(str.maketrans("BC", "CB"))

    def exact(x: int) -> frozenset[str]:
        return frozenset([word(x)])

    original = Model(exact, standard)

    def b64(head: Model[int, str], example=None) -> Result:
        return compare(octets, words, original, head, example=example)

    # For a pair of bytes, a weakened maximum may return any upper bound.
    bounds = tuple(frozenset(range(n, 256)) for n in octets)

    def larger(pair: tuple[int, int]) -> int:
        x, y = pair
        return y if x < y else x

    def upper(pair: tuple[int, int]) -> frozenset[int]:
        return bounds[larger(pair)]

    old_max = Model(lambda xy: frozenset([larger(xy)]), max)

    def maximum(head: Model[tuple[int, int], int]) -> Result:
        return compare(itertools.product(octets, repeat=2), octets, old_max, head,
                       example=((1, 2), 255))

    return {
        "max_weakened": maximum(Model(upper, max)),
        "max_alternate_body": maximum(Model(upper, lambda _: 255)),
        "b64_equivalent": b64(Model(lambda x: frozenset([standard(x)]), standard)),
        "b64_weakened": b64(Model(lambda _: canonical, standard), (251, "/w==")),
        "b64_body_only": b64(Model(exact, swapped)),
        "b64_joint_change": b64(Model(lambda x: frozenset([swapped(x)]), swapped),
                                (4, "CA==")),
        "b64_restricted_input": b64(Model(lambda x: exact(x) if x < 128 else None,
                                          standard)),
    }


def run() -> dict:
    return {
        "experiment": "finite-contract-model/v1",
        "scope": "Handwritten finite Python models. No native compilation or Rattle verdict.",
        "domains": {
            "max": "All ordered byte pairs and all byte results.",
            "b64": "One byte in. Only the 256 canonical one-byte Base64 words as results.",
        },
        "cases": {key: asdict(value) for key, value in model_results().items()},
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
