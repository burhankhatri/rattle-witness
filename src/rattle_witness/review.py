"""Review changes in two scalar contracts under the same literal requirements."""

from __future__ import annotations

import hashlib
import html
import json
from typing import Any

from . import records
from .audit import LABELS, MAX_DETAIL_BYTES, SCOPE, requirements_record
from .clauses import Clause, Contract, extract, literal

STATES = ("introduced", "newly_checked", "persistent", "resolved", "masked")
HEAD_ISSUES = ("introduced", "newly_checked", "persistent")
Report = dict[str, Any]


def _signature(contract: Contract) -> tuple[tuple[str, ...], str]:
    return tuple(kind for _, kind in contract.parameters), contract.result_type


def _locations(clauses: list[Clause]) -> list[int]:
    return [c.line for c in clauses]


def _status(before: bool, after: bool) -> str:
    if before and after:
        return "persistent"
    return "resolved" if before else "introduced"


def review(
    base: bytes,
    head: bytes,
    requirements: bytes,
    *,
    base_spec: bytes = b"",
    head_spec: bytes = b"",
    examples_per_category: int = 1,
) -> Report:
    """Compare all selected pairs, retaining only a bounded number of examples.

    Eligibility and output findings are distinct. Losing the ability to call a
    function can mask an existing output issue, but can never resolve that issue.
    """
    record = requirements_record(
        requirements, exact=True, examples_per_category=examples_per_category
    )
    old = extract(base.decode("utf-8"), record.function, base_spec.decode("utf-8"))
    new = extract(head.decode("utf-8"), record.function, head_spec.decode("utf-8"))
    if _signature(old) != _signature(new):
        raise ValueError("source revisions have incompatible scalar signatures")
    candidates = {v: literal(v, old.result_type) for v in sorted(record.outputs)}
    counts = {state: dict.fromkeys(LABELS, 0) for state in STATES}
    findings: dict[str, dict[str, list[Report]]] = {state: {} for state in STATES}
    detail_bytes = 0
    pairs = {"base": 0, "head": 0, "shared": 0}

    def note(
        state: str,
        category: str,
        case: records.Case,
        value: records.Scalar | None,
        before: list[Clause],
        after: list[Clause],
    ) -> None:
        nonlocal detail_bytes
        counts[state][category] += 1
        entries = findings[state].setdefault(category, [])
        if len(entries) >= examples_per_category:
            return
        item = {
            "args": list(case.args),
            "output": value,
            "expected": sorted(case.allowed or ()),
            "base_failed_lines": _locations(before),
            "head_failed_lines": _locations(after),
        }
        detail_bytes += len(json.dumps(item))
        if detail_bytes > MAX_DETAIL_BYTES:
            raise ValueError("finding details exceed 8 MiB, request fewer examples")
        entries.append(item)

    for case in sorted(record.cases, key=lambda row: row.args):
        assert case.allowed is not None
        left, right = old.bind(case.args), new.bind(case.args)
        blocked_old = old.failures(old.requires, left)
        blocked_new = new.failures(new.requires, right)
        if blocked_old or blocked_new:
            note(
                _status(bool(blocked_old), bool(blocked_new)),
                "blocked_calls",
                case,
                None,
                blocked_old,
                blocked_new,
            )
            if blocked_old and blocked_new:
                continue
        pairs["base"] += 0 if blocked_old else len(candidates)
        pairs["head"] += 0 if blocked_new else len(candidates)
        if not blocked_old and not blocked_new:
            pairs["shared"] += len(candidates)
        for value, result in candidates.items():
            before = blocked_old or old.failures(old.ensures, {**left, "result": result})
            after = blocked_new or new.failures(new.ensures, {**right, "result": result})
            required = value in case.allowed
            # A required result fails when excluded. An unlisted result fails
            # when admitted. A blocked call has no result verdict on that side.
            issue_old = not blocked_old and (not before) != required
            issue_new = not blocked_new and (not after) != required
            if not issue_old and not issue_new:
                continue
            if blocked_old:
                state = "newly_checked"
            elif blocked_new:
                state = "masked"
            else:
                state = _status(issue_old, issue_new)
            note(
                state,
                "excluded_results" if required else "extra_results",
                case,
                value,
                before,
                after,
            )

    def describe(contract: Contract) -> dict:
        return {
            kind: [{"line": c.line, "clause": c.text} for c in clauses]
            for kind, clauses in (("requires", contract.requires), ("ensures", contract.ensures))
        }

    return {
        "format": "rattle-witness/review/v1",
        "function": record.function,
        "cases": len(record.cases),
        "candidates": len(candidates),
        "pairs_checked": pairs,
        "counts": counts,
        "findings": findings,
        "examples_per_category": examples_per_category,
        "clauses": {"base": describe(old), "head": describe(new)},
        "sha256": {
            k: hashlib.sha256(data).hexdigest()
            for k, data in (
                ("base", base),
                ("head", head),
                ("base_spec", base_spec),
                ("head_spec", head_spec),
                ("requirements", requirements),
            )
        },
        "scope": SCOPE,
    }


def should_fail(report: Report, policy: str) -> bool:
    if policy not in ("new", "any", "never"):
        raise ValueError("review policy must be new, any or never")
    if policy == "never":
        return False
    states = HEAD_ISSUES if policy == "any" else ("introduced", "newly_checked")
    return any(any(report["counts"][state].values()) for state in states)


def render_review(report: Report, output_format: str) -> str:
    if output_format == "json":
        return json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + "\n"
    fn = report["function"]
    totals = {key: sum(counts.values()) for key, counts in report["counts"].items()}
    lines = [
        f"{fn}  |  {report['cases']} calls  ·  {report['candidates']} candidate outputs",
        "  ·  ".join(f"{n} {key.replace('_', ' ')}" for key, n in totals.items()),
    ]
    if report["candidates"] == 1:
        lines.append("One candidate only. Extra results cannot be detected.")
    for state in STATES:
        for category, entries in report["findings"][state].items():
            n = report["counts"][state][category]
            lines.append(f"\n{state.replace('_', ' ')}  {n} × {LABELS[category]}")
            for row in entries:
                args = ", ".join(map(str, row["args"]))
                output = "" if row["output"] is None else f" → {row['output']}"
                lines.append(f"  {fn}({args}){output}")
                if category == "extra_results":
                    lines.append(f"  Expected one of {json.dumps(row['expected'])}")
                if "test_line" in row:
                    lines.append(f"  Reviewed test line {row['test_line']}")
                for side in ("base", "head"):
                    locations = row[f"{side}_failed_lines"]
                    if locations:
                        kind = (
                            "call"
                            if category == "blocked_calls"
                            or ((state, side) in (("newly_checked", "base"), ("masked", "head")))
                            else "result"
                        )
                        lines.append(
                            f"  {side} excludes the {kind} at line "
                            + ", ".join(map(str, locations))
                        )
                    elif category == "extra_results":
                        refs = report["clauses"][side]["ensures"]
                        lines.append(
                            f"  {side} permits the result under lines "
                            + ", ".join(str(c["line"]) for c in refs)
                        )
            if len(entries) < n:
                lines.append(f"  Showing {len(entries)} of {n}. Use --examples to show more.")
    if not any(totals.values()):
        lines.append("All selected candidate results match the requirements in both revisions.")
    lines.extend(["", SCOPE])
    body = "\n".join(lines)
    if output_format == "markdown":
        return "### Rattle Witness review\n\n<pre>" + html.escape(body) + "</pre>\n"
    return body + "\n"
