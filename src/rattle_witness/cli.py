"""Command line interface for deterministic finite comparisons."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, records
from .assertions import from_tests
from .audit import audit, render_audit
from .caller import generate
from .finite import compare
from .review import render_review, review, should_fail
from .snapshot import snapshot

Report = dict[str, Any]
MAX_REPORT_BYTES = 32 * records.MAX_FILE_BYTES
COMPATIBILITY = ("lost_calls", "newly_allowed", "base_violations", "head_violations")
CATEGORIES = (*COMPATIBILITY, "newly_forbidden", "gained_calls", "changed_results")
SCOPE = "Finite records only. No Rattle proof or program execution."


def _read(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise ValueError(f"expected a regular file at {path!s}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path} exceeds {limit} bytes")
    return data


def _demo() -> tuple[bytes, bytes]:
    def example(exact: bool) -> bytes:
        return snapshot(
            "max",
            inputs=[(1, 2), (255, 1)],
            outputs=[2, 255],
            permits=lambda pair, y: y == max(pair) if exact else int(y) >= int(max(pair)),
            observe=max,
        )

    return example(True), example(False)


def _report(base: bytes, head: bytes) -> Report:
    report = compare(records.loads(base), records.loads(head))
    report["scope"] = SCOPE
    report["sha256"] = {
        "base": hashlib.sha256(base).hexdigest(),
        "head": hashlib.sha256(head).hexdigest(),
    }
    return report


def _json(report: Report) -> str:
    return json.dumps(report, sort_keys=True, ensure_ascii=True, indent=2, allow_nan=False) + "\n"


def _literal(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True)


def _example(function: str, category: str, item: Report) -> str:
    call = f"{function}({', '.join(map(_literal, item['args']))})"
    if category == "newly_allowed":
        return f"{call} may now return {_literal(item['output'])}"
    if category == "newly_forbidden":
        return f"{call} can no longer return {_literal(item['output'])}"
    if category == "lost_calls":
        return f"{call} is no longer an eligible call"
    if category == "gained_calls":
        return f"{call} is now an eligible call"
    if category == "changed_results":
        return f"{call} returned {_literal(item['base'])} before and {_literal(item['head'])} after"
    return f"{call} returned {_literal(item['observed'])} outside {_literal(item['allowed'])}"


def render(report: Report, output_format: str) -> str:
    """Render the exact same evidence in each view. Escape record-controlled text."""
    if output_format == "json":
        return _json(report)
    fn = _literal(report["function"])[1:-1]
    counts, observations = report["counts"], report["observations"]
    lines = [
        f"{fn}  |  {report['case_count']} inputs, {report['output_count']} candidate outputs",
        (
            f"Shared calls {counts['shared_calls']}  ·  paired observations {observations['comparable']}"
            f"  ·  changed results {counts['changed_results']}"
        ),
        f"Missing observations  base {observations['base']['missing']}, head {observations['head']['missing']}",
        "",
    ]
    for key in CATEGORIES:
        if counts[key]:
            detail = _example(fn, key, report["examples"][key])
            lines.append(f"{key.replace('_', ' '):<18} {counts[key]:>5}   {detail}")
    if not any(counts[k] for k in CATEGORIES):
        lines.append("No differences in the supplied relations or paired observations.")
    lines.extend(["", SCOPE])
    body = "\n".join(lines)
    if output_format == "markdown":
        return "### Rattle Witness\n\n<pre>" + html.escape(body) + "</pre>\n"
    return body + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rattle-witness", description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser(
        "audit", help="check literal requirements against scalar .rt clauses", allow_abbrev=False
    )
    inspect.add_argument("source", type=Path, help="Rattle file containing the declaration")
    inspect.add_argument(
        "--exact", action="store_true", help="also flag other permitted candidates"
    )
    revisions = sub.add_parser(
        "review", help="find regressions between two scalar source contracts", allow_abbrev=False
    )
    revisions.add_argument("base", type=Path, help="previous Rattle source and default test source")
    revisions.add_argument("head", type=Path, help="candidate Rattle source")
    revisions.add_argument("--base-spec", type=Path, help="specification for the previous source")
    revisions.add_argument("--head-spec", type=Path, help="specification for the candidate")
    revisions.add_argument(
        "--fail-on",
        choices=("new", "any", "never"),
        default="new",
        help="exit 1 for new issues, all head issues, or neither",
    )
    for check in (inspect, revisions):
        check.add_argument(
            "--spec", type=Path, help="shared AnTT file defining unary ℕ or ℤ predicates"
        )
        mode = check.add_mutually_exclusive_group(required=True)
        mode.add_argument(
            "requirements", nargs="?", type=Path, help="reviewed v1 record of required answers"
        )
        mode.add_argument(
            "--tests",
            metavar="FUNCTION",
            help="derive examples from literal tests (the base source for review)",
        )
        check.add_argument(
            "--test-source",
            type=Path,
            help="read --tests assertions from a separate, reviewed Rattle file",
        )
        check.add_argument(
            "--examples",
            type=int,
            default=1,
            metavar="N",
            help="show up to N examples per category (default 1, maximum 2000)",
        )
        check.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    caller = sub.add_parser(
        "caller", help="generate or check a literal Rattle client", allow_abbrev=False
    )
    caller.add_argument("base", type=Path, help="independently reviewed v1 file")
    caller.add_argument("--crate", required=True, help="local library target //NAME:NAME")
    caller.add_argument(
        "--args", type=int, nargs="+", required=True, help="one to three byte literals"
    )
    caller.add_argument(
        "--out", type=Path, required=True, help="new client directory inside your Bazel module"
    )
    caller.add_argument(
        "--check", action="store_true", help="compare existing source files without writing"
    )
    for name, help_text in (
        ("demo", "show a weaker maximum contract with unchanged results"),
        ("compare", "compare two v1 JSON records"),
        ("replay", "recompute a saved report and require a byte-for-byte match"),
    ):
        cmd = sub.add_parser(name, help=help_text, allow_abbrev=False)
        if name == "replay":
            cmd.add_argument("saved", type=Path, help="report previously written by --report")
        if name != "demo":
            cmd.add_argument("base", type=Path)
            cmd.add_argument("head", type=Path)
        if name == "compare":
            cmd.add_argument(
                "--report", type=Path, help="create a new JSON report (never overwrite)"
            )
        cmd.add_argument("--format", choices=("text", "json", "markdown"), default="text")
        if name != "demo":
            cmd.add_argument(
                "--require-observed",
                action="store_true",
                help="exit 2 if either side omits an eligible observation",
            )
            cmd.add_argument(
                "--fail-on",
                choices=("regression", "change", "never"),
                default="regression",
                help="findings that trigger exit 1",
            )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command in ("audit", "review"):
            reviewing = args.command == "review"
            source = _read(args.base if reviewing else args.source, records.MAX_FILE_BYTES)
            test_lines: dict[tuple[records.Scalar, ...], int] = {}
            test_source = source
            if args.tests is not None:
                if args.test_source is not None:
                    test_source = _read(args.test_source, records.MAX_FILE_BYTES)
                requirements, test_lines = from_tests(test_source, args.tests)
            else:
                if args.test_source is not None:
                    raise ValueError("--test-source requires --tests FUNCTION")
                requirements = _read(args.requirements, records.MAX_FILE_BYTES)
            spec = _read(args.spec, records.MAX_FILE_BYTES) if args.spec else b""
            if reviewing:
                if args.spec and (args.base_spec or args.head_spec):
                    raise ValueError("use --spec alone or separate --base-spec and --head-spec")
                audited = review(
                    source,
                    _read(args.head, records.MAX_FILE_BYTES),
                    requirements,
                    base_spec=_read(args.base_spec, records.MAX_FILE_BYTES)
                    if args.base_spec
                    else spec,
                    head_spec=_read(args.head_spec, records.MAX_FILE_BYTES)
                    if args.head_spec
                    else spec,
                    examples_per_category=args.examples,
                )
                groups = list(audited["findings"].values())
            else:
                audited = audit(
                    source,
                    requirements,
                    spec,
                    exact=args.exact,
                    examples_per_category=args.examples,
                )
                groups = [audited["findings"]]
            if test_lines:
                audited["sha256"]["tests"] = hashlib.sha256(test_source).hexdigest()
                audited["test_lines"] = sorted(test_lines.values())
                for group in groups:
                    for items in group.values():
                        for item in items:
                            item["test_line"] = test_lines[tuple(item["args"])]
            if reviewing:
                sys.stdout.write(render_review(audited, args.format))
                return int(should_fail(audited, args.fail_on))
            sys.stdout.write(render_audit(audited, args.format))
            return int(any(audited["counts"].values()))
        if args.command == "caller":
            record = records.loads(_read(args.base, records.MAX_FILE_BYTES))
            generate(
                record, tuple(args.args), crate=args.crate, directory=args.out, check=args.check
            )
            print(
                ("Matched" if args.check else "Generated")
                + " client source. Native verification is separate."
            )
            return 0
        if args.command == "demo":
            base, head = _demo()
        else:
            base = _read(args.base, records.MAX_FILE_BYTES)
            head = _read(args.head, records.MAX_FILE_BYTES)
        report = _report(base, head)
        encoded = _json(report).encode("ascii")
        if len(encoded) > MAX_REPORT_BYTES:
            raise ValueError("report exceeds the replay size limit")
        if args.command == "replay":
            if _read(args.saved, MAX_REPORT_BYTES) != encoded:
                raise ValueError("replay mismatch: saved report or inputs changed")
            print("Replay matched the saved report.", file=sys.stderr)
        elif args.command == "compare" and args.report is not None:
            with args.report.open("xb") as stream:
                stream.write(encoded)
        sys.stdout.write(render(report, args.format))
        if args.command == "demo":
            return 0
        if args.require_observed and any(
            report["observations"][side]["missing"] for side in ("base", "head")
        ):
            print("An eligible observation is missing.", file=sys.stderr)
            return 2
        categories = CATEGORIES if args.fail_on == "change" else COMPATIBILITY
        return int(args.fail_on != "never" and any(report["counts"][k] for k in categories))
    except (OSError, ValueError) as exc:
        print(f"rattle-witness: {ascii(str(exc))[1:-1]}", file=sys.stderr)
        return 2
