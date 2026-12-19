"""Project simple, direct, literal assertions from Rattle test functions."""

from __future__ import annotations

import json
import re

from .clauses import NAME
from .records import FORMAT, Scalar

_LITERAL = r"(?:-?[0-9]+(?:_[0-9]+)*|true|false)"


def _value(text: str) -> Scalar:
    if not re.fullmatch(_LITERAL, text):
        raise ValueError(f"expected an integer or Boolean literal, got {text!r}")
    return text if text in ("true", "false") else int(text.replace("_", ""))


def from_tests(source: bytes, function: str) -> tuple[bytes, dict[tuple[Scalar, ...], int]]:
    """Collect direct assertions at the outer indentation of a #[test] block.

    The accepted format has a top-level test header and a closing brace in
    column one. No macros are expanded and the test bodies are never executed.
    """
    if b"/*" in source or b"*/" in source:
        raise ValueError("block comments are unsupported")
    if not re.fullmatch(NAME, function):
        raise ValueError("expected a simple function name")
    call = rf"{function}\s*\(([^()]*)\)"
    truth = re.compile(rf"assert!\(\s*(!?)\s*{call}\s*\);")
    equal = re.compile(rf"assert_eq!\(\s*{call}\s*,\s*({_LITERAL})\s*\);")
    lines: dict[tuple[Scalar, ...], int] = {}
    answers: dict[tuple[Scalar, ...], Scalar] = {}
    pending = inside = False
    for number, raw in enumerate(source.decode("utf-8").splitlines(), 1):
        line = raw.split("//", 1)[0].rstrip()
        if not line:
            continue
        if not inside:
            if pending and re.fullmatch(rf"(?:pub\s+)?fn\s+{NAME}\(\)\s*\{{", line):
                inside = True
            pending = line == "#[test]"
            continue
        if line == "}":
            inside = False
            continue
        if not re.search(rf"\b{function}\s*\(", line) or not line.lstrip().startswith("assert"):
            continue
        if not re.match(r"^(?:    |\t)assert", line):
            raise ValueError(f"line {number}: expected a direct top-level assertion")
        text = line.strip()
        value: Scalar
        if m := truth.fullmatch(text):
            params, value = m[2], "false" if m[1] else "true"
        elif m := equal.fullmatch(text):
            params, value = m[1], _value(m[2])
        else:
            raise ValueError(f"line {number}: unsupported assertion for {function}")
        args = tuple(_value(v.strip()) for v in params.split(",")) if params.strip() else ()
        if args in answers and answers[args] != value:
            raise ValueError(f"conflicting assertions on lines {lines[args]} and {number}")
        answers[args] = value
        lines.setdefault(args, number)
    if inside:
        raise ValueError("unterminated test function")
    if not answers:
        raise ValueError(f"no direct literal assertions for {function}")
    candidates = set(answers.values())
    if all(isinstance(v, str) for v in candidates):
        candidates.update(("true", "false"))
    elif not all(type(v) is int for v in candidates):
        raise ValueError("mixed output types in tests")
    record = {
        "format": FORMAT,
        "function": function,
        "outputs": sorted(candidates),
        "cases": [{"args": args, "allowed": [answer]} for args, answer in answers.items()],
    }
    return (json.dumps(record, sort_keys=True) + "\n").encode("ascii"), lines
