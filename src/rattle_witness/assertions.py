"""Project simple, direct, literal assertions from Rattle test functions."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator

from .clauses import NAME
from .records import FORMAT, Scalar
from .source_text import code_only

_LITERAL = r"(?:-?[0-9]+(?:_[0-9]+)*|true|false)"


def _value(text: str) -> Scalar:
    if not re.fullmatch(_LITERAL, text):
        raise ValueError(f"expected an integer or Boolean literal, got {text!r}")
    return text if text in ("true", "false") else int(text.replace("_", ""))


def _assertions(text: str, function: str) -> Iterator[tuple[int, str]]:
    """Walk test bodies by brace depth, retaining each macro's first line."""
    header = re.compile(rf"\s*(?:pub\s+)?fn\s+{NAME}\s*\(\s*\)\s*\{{")
    target = re.compile(rf"\b{function}\s*\(")
    event = re.compile(r"#\[test\]|[{}]|\bassert\w*\s*!\s*[^;]*(?:;|$)")
    pos = 0
    line = 1
    depth = 0
    active = False
    while match := event.search(text, pos):
        line += text.count("\n", pos, match.start())
        pos = match.end()
        token = match[0]
        if token == "#[test]":
            start = header.match(text, pos)
            if active or depth != 0 or not start:
                raise ValueError(f"line {line}: unsupported test function header")
            pos = start.end()
            active = True
            depth = 1
        elif token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
            if depth == 0:
                active = False
            if depth < 0:
                raise ValueError(f"line {line}: unmatched closing brace")
        elif active and target.search(token):
            prefix = text[text.rfind("\n", 0, match.start()) + 1 : match.start()]
            if depth != 1 or prefix.strip():
                raise ValueError(f"line {line}: expected a direct top-level assertion")
            yield line, token
        line += text.count("\n", match.start(), pos)
    if active:
        raise ValueError("unterminated test function")


def from_tests(source: bytes, function: str) -> tuple[bytes, dict[tuple[Scalar, ...], int]]:
    """Collect direct literal assertions from test functions, without executing them."""
    if not re.fullmatch(NAME, function):
        raise ValueError("expected a simple function name")
    call = rf"{function}\s*\(([^()]*)\)"
    truth = re.compile(rf"assert!\s*\(\s*(!?)\s*{call}\s*,?\s*\)\s*;")
    equal = re.compile(rf"assert_eq!\s*\(\s*{call}\s*,\s*({_LITERAL})\s*,?\s*\)\s*;")
    lines: dict[tuple[Scalar, ...], int] = {}
    answers: dict[tuple[Scalar, ...], Scalar] = {}
    for number, text in _assertions(code_only(source.decode("utf-8")), function):
        value: Scalar
        if m := truth.fullmatch(text):
            params, value = m[2], "false" if m[1] else "true"
        elif m := equal.fullmatch(text):
            params, value = m[1], _value(m[2])
        else:
            raise ValueError(f"line {number}: unsupported assertion for {function}")
        params = params.strip().removesuffix(",").strip()
        args = tuple(_value(v.strip()) for v in params.split(",")) if params else ()
        if args in answers and answers[args] != value:
            raise ValueError(f"conflicting assertions on lines {lines[args]} and {number}")
        answers[args] = value
        lines.setdefault(args, number)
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
