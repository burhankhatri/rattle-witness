"""Build two local Rattle client packages inside a trusted temporary checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "research/base64-22.jsonl"
SMOKE_HASH = "0636a6a320512ccc1277b01733539cf35a662572a026555098efccf3452b6bad"
# The clients differ only in public module path, dependency and clause label.
ADAPTERS = {
    "workshop": ("base64", "//:base64", "exact"),
    "coilback": ("coilback::base64", "//coilback:coilback", "value"),
}


def vector(data: bytes) -> str:
    if not data:
        return "[]"
    return "[ " + ", ".join(str(n) for n in data) + " ]"


def fixtures() -> list[dict]:
    original = b"".join(FIXTURES.read_bytes().splitlines(keepends=True)[:20])
    if hashlib.sha256(original).hexdigest() != SMOKE_HASH:
        raise ValueError("baseline fixture digest changed")
    return [json.loads(row) for row in original.splitlines()]


def render(adapter: str, *, negative: bool) -> dict[str, str]:
    module, dep, clause = ADAPTERS[adapter]
    target = "wrong_alphabet" if negative else "witness_cases"
    rows = fixtures()
    if negative:
        # Keep the actual function call. Change only the requirement on 0xfb.
        rows = [dict(next(r for r in rows if r["id"] == "enc-fb"), stdout_hex=b"/w==".hex())]
    build = f'''load("@rattle//bazel:rules.bzl", "rattle_binary")
rattle_binary(
    name = "{target}",
    deps = ["{dep}", "@rattle//library/std"],
    tags = ["manual"],
)
'''
    source = ['#![targets("x86_64-linux")]', "#![total]", ""]
    proof = [
        "from RattleGenerated.Prelude use ThisTarget",
        "mod proofs ⦃this_target : ThisTarget⦄ where",
        f"use Rattle.{target}.crate.needs as needs",
        "pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic",
        "",
    ]
    calls = []
    for i, row in enumerate(rows):
        op = row["op"]
        result = vector(bytes.fromhex(row["stdout_hex"]))
        if op == "decode":
            result = "None" if row["exit"] == 1 else f"Some {result}"
        signature = "Vec<u8>" if op == "encode" else "Option<Vec<u8>>"
        name = f"case{i}"
        literal = "".join(f"\\x{b:02x}" for b in bytes.fromhex(row["input_hex"]))
        source.extend(
            [
                f"// {row['id']}",
                f"fn {name}() -> {signature}",
                f"    ensures {{ result ≡ {result} }}",
                "{",
                f'    {module}::{op}(b"{literal}")',
                "}",
                "",
            ]
        )
        proof.extend(
            [
                f"pub {name} {{𝓁}} : needs.{name}-needs {{𝓁}}",
                f"{name} = record {{ returns = λ known. known.{op}.ensures.{clause} }}",
                "",
            ]
        )
        calls.append(f"    let _ = {name}();")
    source.extend(["fn main() {", *calls, "}", ""])
    return {
        "BUILD.bazel": build,
        "src/main.rt": "\n".join(source),
        "proofs/Lib.antt": "\n".join(proof),
    }


def generate(adapter: str, project: Path) -> None:
    for negative in (False, True):
        target = project / ("wrong_alphabet" if negative else "witness_cases")
        target.mkdir()
        for name, text in render(adapter, negative=negative).items():
            path = target / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adapter", choices=ADAPTERS)
    parser.add_argument("project", type=Path)
    opts = parser.parse_args()
    generate(opts.adapter, opts.project)
