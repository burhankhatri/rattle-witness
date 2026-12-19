"""Evaluate a deliberately small fragment of literal scalar Rattle contracts.

Input is text, never executable Python. There is no fallback that skips an
unrecognized clause. This is a source projection, not a Rattle type checker.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .records import Scalar
from .source_text import code_only

NAME = r"[A-Za-z_][A-Za-z_0-9]*"
TYPE = r"(?:[ui](?:8|16|32|64|128)|bool)"
TOKEN = re.compile(rf"neg_ℤ|≤ℤ|-ℤ|(?:specs\.)?{NAME}|[0-9]+|[≡≤<→×¬%()+*/]")
MAX_TOKENS = 128
Value = int | bool
Environment = dict[str, Value]


def literal(value: Scalar, kind: str) -> Value:
    if kind == "bool" and value in ("true", "false"):
        return value == "true"
    if kind != "bool" and type(value) is int:
        bits = int(kind[1:])
        low = 0 if kind[0] == "u" else -(1 << (bits - 1))
        if low <= value < low + (1 << bits):
            return value
    raise ValueError(f"{value!r} is not a {kind} literal")


def _integer(value: Value) -> int:
    if type(value) is not int:
        raise ValueError("expected an integer expression")
    return value


def _truth(value: Value) -> bool:
    if type(value) is not bool:
        raise ValueError("expected a proposition")
    return value


def tokens(text: str) -> tuple[str, ...]:
    words = tuple(TOKEN.findall(text))
    if not words or len(words) > MAX_TOKENS or "".join(words) != "".join(text.split()):
        raise ValueError(f"unsupported expression {text!r}")
    return words


@dataclass(frozen=True)
class Predicate:
    parameter: str
    domain: str
    body: tuple[str, ...]


class Expression:
    """Recursive descent. Evaluate both operands even for a false antecedent."""

    def __init__(
        self,
        words: tuple[str, ...],
        env: Environment,
        aliases: dict[str, Predicate],
    ):
        self.words = words
        self.env = env
        self.aliases = aliases
        self.i = 0

    def take(self, word: str) -> bool:
        if self.i < len(self.words) and self.words[self.i] == word:
            self.i += 1
            return True
        return False

    def check(self) -> bool:
        value = self.implication()
        if self.i != len(self.words):
            raise ValueError(f"unsupported tokens {self.words[self.i :]!r}")
        return _truth(value)

    def implication(self) -> Value:
        left = self.product()
        if self.take("→"):
            a, b = _truth(left), _truth(self.implication())
            return not a or b
        return left

    def product(self) -> Value:
        left = self.comparison()
        while self.take("×"):
            a, b = _truth(left), _truth(self.comparison())
            left = a and b
        return left

    def comparison(self) -> Value:
        left = self.additive()
        if self.take("≡"):
            right = self.additive()
            if type(left) is not type(right):
                raise ValueError("incompatible equality operands")
            return left == right
        if self.take("≤") or self.take("≤ℤ"):
            return _integer(left) <= _integer(self.additive())
        if self.take("<"):
            return _integer(left) < _integer(self.additive())
        return left

    def additive(self) -> Value:
        left = self.multiplicative()
        if self.take("-ℤ"):
            return _integer(left) - _integer(self.multiplicative())
        while self.take("+"):
            first, second = _integer(left), _integer(self.multiplicative())
            if first < 0 or second < 0:
                raise ValueError("natural addition requires nonnegative operands")
            left = first + second
        return left

    def multiplicative(self) -> Value:
        left = self.atom()
        while self.i < len(self.words) and self.words[self.i] in ("*", "/", "%"):
            op = self.words[self.i]
            self.i += 1
            first, second = _integer(left), _integer(self.atom())
            if first < 0 or second < 0:
                raise ValueError("natural arithmetic requires nonnegative operands")
            if op == "*":
                left = first * second
            elif second == 0:
                raise ValueError("division and remainder require a positive divisor")
            else:
                left = first // second if op == "/" else first % second
        return left

    def atom(self) -> Value:
        if self.take("("):
            group = self.implication()
            if not self.take(")"):
                raise ValueError("expected a closing parenthesis")
            return group
        if self.take("¬"):
            return not _truth(self.atom())
        if self.take("pos"):
            natural = _integer(self.atom())
            if natural < 0:
                raise ValueError("pos requires a natural number")
            return natural
        if self.take("neg_ℤ"):
            return -_integer(self.atom())
        if self.i >= len(self.words):
            raise ValueError("missing operand")
        word = self.words[self.i]
        self.i += 1
        if word in ("true", "false"):
            return word == "true"
        if word.isdigit():
            return int(word)
        if word in self.env:
            return self.env[word]
        name = word.removeprefix("specs.")
        if name in self.aliases:
            predicate = self.aliases[name]
            arg = _integer(self.atom())
            if predicate.domain == "ℕ" and arg < 0:
                raise ValueError(f"{word} requires a natural number")
            return Expression(predicate.body, {predicate.parameter: arg}, {}).check()
        raise ValueError(f"unknown variable or predicate {word!r}")


@dataclass(frozen=True)
class Clause:
    line: int
    text: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class Contract:
    parameters: tuple[tuple[str, str], ...]
    result_type: str
    requires: tuple[Clause, ...]
    ensures: tuple[Clause, ...]
    aliases: dict[str, Predicate]

    def bind(self, args: tuple[Scalar, ...]) -> Environment:
        if len(self.parameters) != len(args):
            raise ValueError("case arity does not match the function")
        return {name: literal(x, kind) for (name, kind), x in zip(self.parameters, args)}

    def failures(self, clauses: tuple[Clause, ...], env: Environment) -> list[Clause]:
        failed = []
        for clause in clauses:
            try:
                if not Expression(clause.words, env, self.aliases).check():
                    failed.append(clause)
            except ValueError as exc:
                raise ValueError(f"line {clause.line}: {exc}") from exc
        return failed


def _aliases(spec: str, words: set[str]) -> dict[str, Predicate]:
    """Only resolve explicitly supplied, single-line unary integer predicates."""
    result = {}
    used = {word.removeprefix("specs.") for word in words}
    lines = [x.split("--", 1)[0].strip() for x in spec.splitlines()]
    for i, line in enumerate(lines):
        match = re.fullmatch(rf"abbrev pub ({NAME})\s*:\s*(ℕ|ℤ)\s*→\s*Type 0", line)
        if not match or match[1] not in used:
            continue
        name = match[1]
        body = re.fullmatch(
            rf"{name}\s+({NAME})\s*=\s*(.+)", lines[i + 1] if i + 1 < len(lines) else ""
        )
        if (
            not body
            or name in result
            or (i + 2 < len(lines) and lines[i + 2] and not lines[i + 2].startswith("abbrev "))
        ):
            raise ValueError(f"ambiguous or unsupported definition of {name}")
        result[name] = Predicate(body[1], match[2], tokens(body[2]))
    return result


def extract(source: str, function: str, spec: str = "") -> Contract:
    """Read one single-line signature followed by one clause per line."""
    if not re.fullmatch(NAME, function):
        raise ValueError("expected a simple function name")
    lines = [line.strip() for line in code_only(source).split("\n")]
    mentions = [i for i, s in enumerate(lines) if re.search(rf"\bfn\s+{function}\b", s)]
    if len(mentions) != 1:
        raise ValueError(f"expected one declaration of {function}")
    start = mentions[0]
    sig = re.fullmatch(rf"(?:pub\s+)?fn\s+{function}\s*\(([^()]*)\)\s*->\s*({TYPE})", lines[start])
    if not sig:
        raise ValueError("unsupported signature")
    params: list[tuple[str, str]] = []
    for param in sig[1].split(",") if sig[1].strip() else []:
        m = re.fullmatch(rf"\s*({NAME})\s*:\s*({TYPE})\s*", param)
        if not m or m[1] in ("result", "pos", "true", "false") or m[1] in dict(params):
            raise ValueError(f"unsupported parameter {param!r}")
        params.append((m[1], m[2]))
    groups: dict[str, list[Clause]] = {"requires": [], "ensures": []}
    for i in range(start + 1, len(lines)):
        s = lines[i]
        if not s:
            continue
        if s.startswith("{"):
            break
        clause = re.fullmatch(rf"(requires|ensures)(?:\s+{NAME})?\s*\{{\s*([^{{}}]+?)\s*\}}", s)
        if not clause:
            raise ValueError(f"line {i + 1}: unsupported contract syntax")
        groups[clause[1]].append(Clause(i + 1, clause[2], tokens(clause[2])))
    else:
        raise ValueError("missing function body")
    if not groups["ensures"]:
        raise ValueError("no postcondition found")
    names = {w for group in groups.values() for c in group for w in c.words}
    return Contract(
        tuple(params),
        sig[2],
        tuple(groups["requires"]),
        tuple(groups["ensures"]),
        _aliases(spec, names),
    )
