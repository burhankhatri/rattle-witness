"""Export a small, finite model from a trusted Python test suite."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable

from .records import FORMAT, Scalar, loads

Args = tuple[Scalar, ...]


def snapshot(
    function: str,
    *,
    inputs: Iterable[Args],
    outputs: Iterable[Scalar],
    permits: Callable[[Args, Scalar], bool],
    requires: Callable[[Args], bool] | None = None,
    observe: Callable[[Args], Scalar] | None = None,
) -> bytes:
    """Evaluate finite predicates and return a validated v1 document.

    Use ordered, finite iterables. A rejected call never reaches permits or
    observe. Code comes from the caller, never from an input document.
    Predicates must return actual booleans to avoid accidental truthiness.
    """
    universe = list(outputs)
    cases: list[dict[str, object]] = []
    for args in inputs:
        if not isinstance(args, tuple):
            raise ValueError("each input must be a tuple of arguments")
        eligible = True if requires is None else requires(args)
        if type(eligible) is not bool:
            raise ValueError("requires must return a boolean")
        if not eligible:
            cases.append({"args": args, "allowed": None})
            continue
        allowed = []
        for candidate in universe:
            accepted = permits(args, candidate)
            if type(accepted) is not bool:
                raise ValueError("permits must return a boolean")
            if accepted:
                allowed.append(candidate)
        row: dict[str, object] = {"args": args, "allowed": allowed}
        if observe is not None:
            row["observed"] = observe(args)
        cases.append(row)
    raw = (
        json.dumps(
            {"format": FORMAT, "function": function, "outputs": universe, "cases": cases},
            allow_nan=False,
            separators=(",", ":"),
        ).encode("ascii")
        + b"\n"
    )
    loads(raw)
    return raw
