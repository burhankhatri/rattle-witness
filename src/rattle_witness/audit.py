"""Check a reviewer's literal examples against a scalar source contract."""

from __future__ import annotations

import hashlib
import html
import json
from typing import Any

from . import records
from .clauses import Clause, extract, literal

SCOPE = "Finite scalar clauses only. No program execution or proof checking."
MAX_PAIRS = 250_000
MAX_EXAMPLES = 2000
MAX_DETAIL_BYTES = 8 * records.MAX_FILE_BYTES
LABELS = {
    "blocked_calls": "precondition excludes a required call",
    "excluded_results": "postcondition excludes a required result",
    "extra_results": "postcondition permits an unwanted result",
}


def requirements_record(
    requirements: bytes, *, exact: bool, examples_per_category: int
) -> records.Record:
    """Validate the common finite domain before evaluating any source."""
    if type(examples_per_category) is not int or not 1 <= examples_per_category <= MAX_EXAMPLES:
        raise ValueError(f"examples per category must be between 1 and {MAX_EXAMPLES}")
    record = records.loads(requirements)
    if any(c.allowed is None or c.observed is not None for c in record.cases):
        raise ValueError("audit expects callable examples without observations")
    pairs = (
        len(record.outputs) * len(record.cases)
        if exact
        else sum(len(c.allowed or ()) for c in record.cases)
    )
    if pairs > MAX_PAIRS:
        raise ValueError(f"audit exceeds {MAX_PAIRS} candidate pairs")
    return record


def audit(
    source: bytes,
    requirements: bytes,
    spec: bytes = b"",
    *,
    exact: bool = False,
    examples_per_category: int = 1,
) -> dict[str, Any]:
    """Require every listed answer, optionally ruling out all other candidates."""
    record = requirements_record(
        requirements, exact=exact, examples_per_category=examples_per_category
    )
    contract = extract(source.decode("utf-8"), record.function, spec.decode("utf-8"))
    outputs = {v: literal(v, contract.result_type) for v in record.outputs}
    counts = dict.fromkeys(LABELS, 0)
    findings: dict[str, list[dict[str, Any]]] = {}
    detail_bytes = 0

    def record_finding(
        category: str,
        case: records.Case,
        failures: list[Clause],
        output: records.Scalar | None = None,
    ) -> None:
        nonlocal detail_bytes
        counts[category] += 1
        items = findings.setdefault(category, [])
        if len(items) >= examples_per_category:
            return
        item = {
            "args": list(case.args),
            "output": output,
            "expected": sorted(case.allowed or ()),
            "failed": [{"line": c.line, "clause": c.text} for c in failures],
        }
        detail_bytes += len(json.dumps(item, ensure_ascii=True))
        if detail_bytes > MAX_DETAIL_BYTES:
            raise ValueError("finding details exceed 8 MiB, request fewer examples")
        items.append(item)

    checked = 0
    for case in sorted(record.cases, key=lambda c: c.args):
        assert case.allowed is not None
        env = contract.bind(case.args)
        blocked = contract.failures(contract.requires, env)
        if blocked:
            record_finding("blocked_calls", case, blocked)
            continue
        for v in sorted(outputs if exact else case.allowed):
            failed = contract.failures(contract.ensures, {**env, "result": outputs[v]})
            checked += 1
            if v in case.allowed and failed:
                record_finding("excluded_results", case, failed, v)
            elif v not in case.allowed and not failed:
                record_finding("extra_results", case, [], v)
    return {
        "format": "rattle-witness/audit/v1",
        "function": record.function,
        "cases": len(record.cases),
        "pairs_checked": checked,
        "exact": exact,
        "counts": counts,
        "examples": {key: items[0] for key, items in findings.items()},
        "findings": findings,
        "examples_per_category": examples_per_category,
        "postconditions": [{"line": c.line, "clause": c.text} for c in contract.ensures],
        "sha256": {
            name: hashlib.sha256(data).hexdigest()
            for name, data in (("source", source), ("requirements", requirements), ("spec", spec))
        },
        "scope": SCOPE,
    }


def render_audit(report: dict[str, Any], output_format: str) -> str:
    if output_format == "json":
        return json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2) + "\n"
    fn = report["function"]
    mode = "exact within candidates" if report["exact"] else "required results only"
    lines = [
        f"{fn}  |  {report['cases']} calls  ·  {report['pairs_checked']} results checked  ·  {mode}"
    ]
    if "test_lines" in report:
        lines.append("Literal test lines  " + ", ".join(map(str, report["test_lines"])))
    for key, items in report["findings"].items():
        count = report["counts"][key]
        lines.append(f"{count} × {LABELS[key]}")
        for item in items:
            args = ", ".join(map(str, item["args"]))
            value = "" if item["output"] is None else f" → {item['output']}"
            lines.append(f"  {fn}({args}){value}")
            if "test_line" in item:
                lines.append(f"  Required by test on line {item['test_line']}")
            if key == "extra_results":
                lines.append(f"  Expected one of {json.dumps(item['expected'])}")
            for failure in item["failed"]:
                lines.append(f"  Line {failure['line']}  {failure['clause']}")
        if key == "extra_results":
            locations = ", ".join(str(c["line"]) for c in report["postconditions"])
            if len(report["postconditions"]) == 1:
                lines.append(f"  Satisfies the postcondition on line {locations}")
            else:
                lines.append(f"  Satisfies all postconditions on lines {locations}")
        if len(items) < count:
            lines.append(f"  Showing {len(items)} of {count}. Use --examples to show more.")
    if not report["examples"]:
        lines.append("All supplied requirements matched.")
    lines.extend(["", SCOPE])
    body = "\n".join(lines)
    if output_format == "markdown":
        return "### Rattle Witness\n\n<pre>" + html.escape(body) + "</pre>\n"
    return body + "\n"
