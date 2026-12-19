"""Mask literals and line comments before looking for declarations or test calls."""

from __future__ import annotations

import re

_OPEN = re.compile(r"""//[^\n]*|/\*|\*/|\b(?:br|cr|r)(\#*)"|"|'(?:\\.|[^'\\\n])'""")
_STRING = re.compile(r'(?:[^"\\]|\\[\s\S])*"')


def code_only(source: str) -> str:
    """Preserve line numbers. A string argument must never turn into a zero-arg call."""
    text = source.replace("\r\n", "\n")
    pieces = []
    offset = 0
    while match := _OPEN.search(text, offset):
        pieces.append(text[offset : match.start()])
        token = match[0]
        offset = match.end()
        if token.startswith("//"):
            continue
        if token in ("/*", "*/"):
            raise ValueError("block comments are unsupported")
        if match[1] is not None:
            end = '"' + match[1]
            close = text.find(end, offset)
            if close < 0:
                raise ValueError("unterminated raw string")
            offset = close + len(end)
        elif token == '"':
            body = _STRING.match(text, offset)
            if not body:
                raise ValueError("unterminated string")
            offset = body.end()
        pieces.append("?" + "\n" * text.count("\n", match.start(), offset))
    pieces.append(text[offset:])
    return "".join(pieces)
