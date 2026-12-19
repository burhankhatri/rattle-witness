"""Deterministic comparison of two finite contract records.

The comparator operates only on records parsed by :func:`records.loads` (or
validated with :func:`records.validate`).  It compares the two allowed-output
relations independently from observed body results:

* ``lost_calls`` / ``gained_calls`` compare call eligibility;
* ``newly_allowed`` / ``newly_forbidden`` count output-pair set differences on
  shared callable inputs;
* ``changed_results`` compares two present observations on shared calls; and
* ``base_violations`` / ``head_violations`` check each present observation
  against that revision's own allowed set.

No category is treated as proof that a program is correct or incorrect.  The
report is evidence from the finite records only.  Missing observations are
never silently interpreted as equal, changed, or violating: they are counted
explicitly under ``observations``.  Callers that require complete observations
may pass ``missing_observations="error"``.
"""

from __future__ import annotations

from typing import Final

from . import records

REPORT_FORMAT: Final = "rattle-witness/report/v1"
_SEMANTIC_CATEGORIES: Final = (
    "lost_calls",
    "gained_calls",
    "newly_allowed",
    "newly_forbidden",
    "changed_results",
    "base_violations",
    "head_violations",
)


def _scalar_key(value: records.Scalar) -> tuple[int, int | str]:
    """Sort supported scalars without ever comparing unlike Python types."""

    if type(value) is int:
        return (0, value)
    return (1, value)


def _args_key(args: tuple[records.Scalar, ...]) -> tuple[tuple[int, int | str], ...]:
    return tuple(_scalar_key(value) for value in args)


def _json_args(args: tuple[records.Scalar, ...]) -> list[records.Scalar]:
    return list(args)


def _json_allowed(allowed: frozenset[records.Scalar]) -> list[records.Scalar]:
    return sorted(allowed, key=_scalar_key)


def _empty_examples() -> dict[str, object | None]:
    return {category: None for category in _SEMANTIC_CATEGORIES}


def _check_same_universe(base: records.Record, head: records.Record) -> None:
    if base.format != head.format:
        raise ValueError("records must use the same format")
    if base.function != head.function:
        raise ValueError("records must name the same function")
    if frozenset(base.outputs) != frozenset(head.outputs):
        raise ValueError("records must use the same output universe")
    base_args = {case.args for case in base.cases}
    head_args = {case.args for case in head.cases}
    if base_args != head_args:
        raise ValueError("records must use the same case universe")


def _violation_example(
    case: records.Case,
) -> dict[str, object]:
    # Validation guarantees allowed is not None here.
    assert case.allowed is not None
    return {
        "args": _json_args(case.args),
        "allowed": _json_allowed(case.allowed),
        "observed": case.observed,
    }


def compare(
    base: records.Record,
    head: records.Record,
    *,
    missing_observations: str = "count",
) -> dict[str, object]:
    """Compare two validated finite records and return a stable JSON-shaped dict.

    ``base`` and ``head`` must have exactly the same function, case universe,
    and output universe; case and output ordering may differ.  The baseline
    must have at least one callable case, while a head with no callable cases
    is valid and reports all baseline calls as lost.

    Missing observations are counted by default. Use "error" to reject them.
    """
    if missing_observations not in ("count", "error"):
        raise ValueError("missing_observations must be 'count' or 'error'")
    base = records.validate(base)
    head = records.validate(head)
    _check_same_universe(base, head)

    base_cases = {case.args: case for case in base.cases}
    head_cases = {case.args: case for case in head.cases}
    ordered_args = tuple(sorted(base_cases, key=_args_key))

    baseline_callable = 0
    head_callable = 0
    shared_calls = 0
    lost_calls = 0
    gained_calls = 0
    newly_allowed = 0
    newly_forbidden = 0
    changed_results = 0
    base_violations = 0
    head_violations = 0

    base_present = 0
    base_missing = 0
    head_present = 0
    head_missing = 0
    comparable = 0
    incomparable = 0

    examples = _empty_examples()
    for args in ordered_args:
        left = base_cases[args]
        right = head_cases[args]
        left_callable = left.allowed is not None
        right_callable = right.allowed is not None

        if left_callable:
            baseline_callable += 1
            assert left.allowed is not None
            if left.observed is None:
                base_missing += 1
            else:
                base_present += 1
                if left.observed not in left.allowed:
                    base_violations += 1
                    if examples["base_violations"] is None:
                        examples["base_violations"] = _violation_example(left)
        if right_callable:
            head_callable += 1
            assert right.allowed is not None
            if right.observed is None:
                head_missing += 1
            else:
                head_present += 1
                if right.observed not in right.allowed:
                    head_violations += 1
                    if examples["head_violations"] is None:
                        examples["head_violations"] = _violation_example(right)

        if left_callable and not right_callable:
            lost_calls += 1
            if examples["lost_calls"] is None:
                examples["lost_calls"] = {"args": _json_args(args)}
            continue
        if right_callable and not left_callable:
            gained_calls += 1
            if examples["gained_calls"] is None:
                examples["gained_calls"] = {"args": _json_args(args)}
            continue
        if not left_callable and not right_callable:
            continue

        shared_calls += 1
        assert left.allowed is not None and right.allowed is not None
        extra = right.allowed - left.allowed
        removed = left.allowed - right.allowed
        newly_allowed += len(extra)
        newly_forbidden += len(removed)
        if examples["newly_allowed"] is None and extra:
            output = min(extra, key=_scalar_key)
            examples["newly_allowed"] = {"args": _json_args(args), "output": output}
        if examples["newly_forbidden"] is None and removed:
            output = min(removed, key=_scalar_key)
            examples["newly_forbidden"] = {"args": _json_args(args), "output": output}

        if left.observed is not None and right.observed is not None:
            comparable += 1
            if left.observed != right.observed:
                changed_results += 1
                if examples["changed_results"] is None:
                    examples["changed_results"] = {
                        "args": _json_args(args),
                        "base": left.observed,
                        "head": right.observed,
                    }
        else:
            incomparable += 1

    if baseline_callable == 0:
        raise ValueError("base record has no callable case")
    if missing_observations == "error" and (base_missing or head_missing):
        raise ValueError("missing observation on a callable case")

    counts: dict[str, int] = {
        "lost_calls": lost_calls,
        "gained_calls": gained_calls,
        "newly_allowed": newly_allowed,
        "newly_forbidden": newly_forbidden,
        "changed_results": changed_results,
        "base_violations": base_violations,
        "head_violations": head_violations,
        "baseline_callable": baseline_callable,
        "head_callable": head_callable,
        "shared_calls": shared_calls,
    }
    return {
        "format": REPORT_FORMAT,
        "function": base.function,
        "case_count": len(base.cases),
        "output_count": len(base.outputs),
        "counts": counts,
        "examples": examples,
        "observations": {
            "base": {"present": base_present, "missing": base_missing},
            "head": {"present": head_present, "missing": head_missing},
            "comparable": comparable,
            "incomparable": incomparable,
        },
        "missing_observations": missing_observations,
    }


__all__ = ["REPORT_FORMAT", "compare"]
