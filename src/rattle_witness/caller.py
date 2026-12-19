"""Generate a reviewable, literal Rattle client from an independent record."""

from __future__ import annotations

import re
from pathlib import Path

from .records import Record, validate

_RESERVED = frozenset(
    "as async await break const continue crate dyn else enum extern false fn for if impl "
    "in let loop main match mod move mut pub ref return self static struct super trait "
    "true type unsafe use where while yield ghost spec requires ensures".split()
)


def _name(value: str) -> str:
    if not re.fullmatch("[a-z][a-z0-9_]{0,62}", value) or value in _RESERVED:
        raise ValueError("expected a short lowercase Rattle identifier")
    return value


def _byte(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 255:
        raise ValueError("the native template supports only u8 literals")
    return value


def render(record: Record, args: tuple[int, ...], *, crate: str, target: str) -> dict[str, bytes]:
    """Emit a fixed caller for a total function with an anonymous equality clause.

    The named library lives at //crate:crate. The checked result comes from
    allowed, never from an observation or the proposed implementation.
    """
    record = validate(record)
    function = _name(record.function)
    crate, target = _name(crate), _name(target)
    if crate == target:
        raise ValueError("client and library names must be different")
    if not 1 <= len(args) <= 3:
        raise ValueError("the native template takes one to three arguments")
    literals = ", ".join(str(_byte(x)) for x in args)
    row = next((row for row in record.cases if row.args == args), None)
    if row is None or row.allowed is None or len(row.allowed) != 1:
        raise ValueError("the selected call must allow exactly one result")
    expected = _byte(next(iter(row.allowed)))
    if row.observed is not None and row.observed != expected:
        raise ValueError("baseline observation contradicts the selected requirement")

    build = f'''load("@rattle//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name = "{target}",
    deps = [
        "//{crate}",
        "@rattle//library/std",
    ],
    tags = ["manual"],
)
'''
    program = f"""// Generated from the reviewed baseline. Check the call and literal together.
use {crate}::{function};

#[total]
fn main() -> u8
    ensures {{ result ≡ {expected} }}
{{
    {function}({literals})
}}
"""
    proof = f"""from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.{target}.crate.needs as needs

pub main {{𝓁}} : needs.main-needs {{𝓁}}
main = record {{ returns = λ known. known.{function}.ensures.value }}
"""
    return {
        "BUILD.bazel": build.encode(),
        "src/main.rt": program.encode(),
        "proofs/Lib.antt": proof.encode(),
    }


def generate(
    record: Record, args: tuple[int, ...], *, crate: str, directory: Path, check: bool
) -> None:
    """Create a new directory or check all files of an existing one."""
    files = render(record, args, crate=crate, target=directory.name)
    if check:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("the client must be a real directory")
        actual = set()
        for path in directory.rglob("*"):
            if path.is_symlink():
                raise ValueError("symlinks are not accepted in a generated client")
            if not path.is_dir():
                actual.add(path.relative_to(directory).as_posix())
        if actual != set(files):
            raise ValueError("generated client file list differs")
        for name, expected in files.items():
            path = directory / name
            if (
                not path.is_file()
                or path.stat().st_size != len(expected)
                or path.read_bytes() != expected
            ):
                raise ValueError(f"generated client differs in {name}")
    else:
        directory.mkdir()
        for name, data in files.items():
            path = directory / name
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
