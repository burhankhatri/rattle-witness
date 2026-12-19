"""Parsing and typed representation for finite Rattle witness records.

The on-disk format is deliberately small.  A record is a UTF-8 JSON object
with exactly four top-level fields::

    {"format": "rattle-witness/v1", "function": "max",
     "outputs": [0, 1, 2, 3],
     "cases": [{"args": [1, 2], "allowed": [2], "observed": 2}]}

Only strings and integers are scalar values.  JSON ``null`` is reserved for
the ``allowed`` field to mean that a call is excluded by the precondition;
an excluded call cannot carry an observation.  Missing observations are
represented by ``Case.observed is None``.  Since ``None`` is not a legal
output, this does not conflate a missing observation with an observed value.

This module performs validation at the file boundary so that the comparator
can safely assume a finite, hashable, deterministic domain.  It intentionally
does not execute any user supplied code.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, TypeAlias, TypeGuard

FORMAT: Final = "rattle-witness/v1"
# Keep a generous but finite ceiling for an external report.  The comparator
# is intended for small finite domains, not as a general JSON ingestion API.
MAX_FILE_BYTES: Final = 1_048_576

Scalar: TypeAlias = int | str


def _is_scalar(value: object) -> TypeGuard[Scalar]:
    """Return whether *value* is one of the two supported scalar types."""

    # ``bool`` is an ``int`` subclass, so exact type checks are intentional.
    return type(value) is int or type(value) is str


def _scalar_type(value: Scalar) -> type[int] | type[str]:
    return int if type(value) is int else str


def _validate_scalar(value: object, *, where: str) -> Scalar:
    if not _is_scalar(value):
        raise ValueError(f"{where} must be a string or integer scalar")
    return value


def _ensure_unique(values: Iterable[Scalar], *, where: str) -> tuple[Scalar, ...]:
    """Validate scalar values and reject duplicates while preserving order."""

    result: list[Scalar] = []
    seen: set[Scalar] = set()
    for index, value in enumerate(values):
        scalar = _validate_scalar(value, where=f"{where}[{index}]")
        if scalar in seen:
            raise ValueError(f"duplicate value in {where}: {scalar!r}")
        seen.add(scalar)
        result.append(scalar)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class Case:
    """One finite call and its allowed outputs.

    ``allowed is None`` means that the call is excluded.  ``observed`` is
    ``None`` when the optional JSON field was absent; it can never be a legal
    scalar value itself.
    """

    args: tuple[Scalar, ...]
    allowed: frozenset[Scalar] | None
    observed: Scalar | None = None


@dataclass(frozen=True, slots=True)
class Record:
    """A validated finite contract record loaded from JSON."""

    format: str
    function: str
    outputs: tuple[Scalar, ...]
    cases: tuple[Case, ...]

    @property
    def output_universe(self) -> frozenset[Scalar]:
        """The immutable output universe used by the contract."""

        return frozenset(self.outputs)


def _reject_duplicate_object_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object field: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> object:
    raise ValueError(f"non-finite JSON number is not supported: {value}")


def _expect_exact_fields(
    value: Mapping[object, object],
    expected: frozenset[str],
    *,
    where: str,
) -> None:
    keys = set(value)
    if keys != expected:
        missing = sorted(expected - keys, key=str)
        unexpected = sorted(keys - expected, key=str)
        details: list[str] = []
        if missing:
            details.append(f"missing {missing!r}")
        if unexpected:
            details.append(f"unexpected {unexpected!r}")
        raise ValueError(f"{where} has invalid fields ({'; '.join(details)})")


def _parse_case(raw: object, *, index: int) -> Case:
    where = f"cases[{index}]"
    if not isinstance(raw, dict):
        raise ValueError(f"{where} must be an object")
    keys = frozenset(raw)
    expected = {"args", "allowed"}
    if "observed" in keys:
        expected.add("observed")
    _expect_exact_fields(raw, frozenset(expected), where=where)

    raw_args = raw["args"]
    if not isinstance(raw_args, list):
        raise ValueError(f"{where}.args must be an array")
    args: list[Scalar] = []
    for position, value in enumerate(raw_args):
        args.append(_validate_scalar(value, where=f"{where}.args[{position}]"))

    raw_allowed = raw["allowed"]
    if raw_allowed is None:
        allowed: frozenset[Scalar] | None = None
    else:
        if not isinstance(raw_allowed, list):
            raise ValueError(f"{where}.allowed must be an array or null")
        values = _ensure_unique(raw_allowed, where=f"{where}.allowed")
        if not values:
            raise ValueError(f"{where}.allowed must not be empty")
        allowed = frozenset(values)

    observed: Scalar | None = None
    if "observed" in raw:
        if allowed is None:
            raise ValueError(f"{where} cannot observe an excluded call")
        observed = _validate_scalar(raw["observed"], where=f"{where}.observed")

    return Case(tuple(args), allowed, observed)


def _validate_record(record: Record) -> Record:
    """Validate a typed record, including records manually constructed by a caller."""

    if type(record) is not Record:
        raise ValueError("expected a records.Record")
    if record.format != FORMAT:
        raise ValueError(f"format must be exactly {FORMAT!r}")
    if type(record.function) is not str or not record.function.strip():
        raise ValueError("function must be a nonempty string")
    if not isinstance(record.outputs, tuple) or not record.outputs:
        raise ValueError("outputs must be a nonempty tuple")
    outputs = _ensure_unique(record.outputs, where="outputs")
    output_type = _scalar_type(outputs[0])
    if any(type(value) is not output_type for value in outputs):
        raise ValueError("outputs must use one scalar type")
    output_set = frozenset(outputs)

    if not isinstance(record.cases, tuple) or not record.cases:
        raise ValueError("cases must be a nonempty tuple")
    seen_args: set[tuple[Scalar, ...]] = set()
    arity: int | None = None
    position_types: list[type[int] | type[str]] = []
    checked_cases: list[Case] = []
    for index, case in enumerate(record.cases):
        where = f"cases[{index}]"
        if type(case) is not Case:
            raise ValueError(f"{where} must be a records.Case")
        if not isinstance(case.args, tuple):
            raise ValueError(f"{where}.args must be a tuple")
        if arity is None:
            arity = len(case.args)
            position_types = []
            for value in case.args:
                scalar = _validate_scalar(value, where=f"{where}.args")
                position_types.append(_scalar_type(scalar))
        elif len(case.args) != arity:
            raise ValueError("all cases must have the same args arity")
        for position, value in enumerate(case.args):
            scalar = _validate_scalar(value, where=f"{where}.args[{position}]")
            if type(scalar) is not position_types[position]:
                raise ValueError(f"args position {position} must use one scalar type")
        # Only hash after every argument has been established as a supported
        # scalar; malformed direct constructions must raise ValueError rather
        # than leaking an implementation TypeError for an unhashable value.
        if case.args in seen_args:
            raise ValueError(f"duplicate case args: {case.args!r}")
        seen_args.add(case.args)

        allowed = case.allowed
        if allowed is not None:
            if not isinstance(allowed, frozenset) or not allowed:
                raise ValueError(f"{where}.allowed must be a nonempty frozenset or None")
            if any(not _is_scalar(value) for value in allowed):
                raise ValueError(f"{where}.allowed contains a non-scalar value")
            if any(type(value) is not output_type for value in allowed):
                raise ValueError(f"{where}.allowed must use the output scalar type")
            if not allowed <= output_set:
                raise ValueError(f"{where}.allowed must be a subset of outputs")
            if case.observed is not None:
                observed = _validate_scalar(case.observed, where=f"{where}.observed")
                if type(observed) is not output_type or observed not in output_set:
                    raise ValueError(f"{where}.observed must be a member of outputs")
        elif case.observed is not None:
            raise ValueError(f"{where} cannot observe an excluded call")
        checked_cases.append(case)

    return Record(record.format, record.function, outputs, tuple(checked_cases))


def loads(data: bytes) -> Record:
    """Parse and validate one UTF-8 finite witness record.

    ``ValueError`` is used for every malformed or unsupported input, including
    invalid UTF-8, malformed JSON, duplicate fields, and schema violations.
    The byte limit is checked before parsing to keep this public boundary
    bounded for external files.
    """

    if not isinstance(data, bytes):
        raise ValueError("loads expects bytes")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"record exceeds the {MAX_FILE_BYTES}-byte limit")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("record must be UTF-8 JSON") from exc
    try:
        raw = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_object_keys,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            raise
        raise ValueError("invalid JSON record") from exc

    if not isinstance(raw, dict):
        raise ValueError("record root must be an object")
    _expect_exact_fields(raw, frozenset({"format", "function", "outputs", "cases"}), where="record")
    if raw["format"] != FORMAT or type(raw["format"]) is not str:
        raise ValueError(f"format must be exactly {FORMAT!r}")
    if type(raw["function"]) is not str or not raw["function"]:
        raise ValueError("function must be a nonempty string")

    raw_outputs = raw["outputs"]
    if not isinstance(raw_outputs, list) or not raw_outputs:
        raise ValueError("outputs must be a nonempty array")
    outputs = _ensure_unique(raw_outputs, where="outputs")
    output_type = _scalar_type(outputs[0])
    if any(type(value) is not output_type for value in outputs):
        raise ValueError("outputs must use one scalar type")

    raw_cases = raw["cases"]
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("cases must be a nonempty array")
    cases = tuple(_parse_case(value, index=index) for index, value in enumerate(raw_cases))
    record = Record(FORMAT, raw["function"], outputs, cases)
    return _validate_record(record)


def validate(record: Record) -> Record:
    """Validate and return a typed record supplied by Python code."""

    return _validate_record(record)


__all__ = [
    "FORMAT",
    "MAX_FILE_BYTES",
    "Scalar",
    "Case",
    "Record",
    "loads",
    "validate",
]
