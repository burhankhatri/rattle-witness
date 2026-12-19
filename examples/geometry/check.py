"""Check a small, pinned projection of four C caller expectations. Never run C."""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

from rattle_witness.audit import audit, render_audit
from rattle_witness.records import loads

PINS = {
    "src/lib.rt": "edf4ceddbcbe48b9b840dab89a7f70e62d80e6d47bc10adf6b823c2814fb6212",
    "specs/Lib.antt": "df9c01ae19ef7f56ed0044d56cf6ab24ec9e94c60ed37341e6320ec8e27abb72",
    "tests/test_c11.c": "0c5e0c53d898f473373d194a276e5db350da11249ad0722f4689159f26e37765",
}
FIXTURE = Path(__file__).with_name("abs-difference.json")
CALL = re.compile(r"    assert\(fixed_geo_abs_diff_bounded\((-?\d+)LL, (-?\d+)LL\) == (\d+)ULL\);")


def check(root: Path) -> dict:
    inputs = {}
    for filename, expected in PINS.items():
        data = (root / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"unexpected revision of {filename}")
        inputs[filename] = data
    examples = FIXTURE.read_bytes()
    cases = loads(examples).cases
    lines = inputs["tests/test_c11.c"].decode("utf-8").splitlines()[32:36]
    for text, case in zip(lines, cases, strict=True):
        match = CALL.fullmatch(text)
        if not match:
            raise ValueError("unrecognized caller assertion")
        a, b, result = map(int, match.groups())
        if (a, b) != case.args or {result} != case.allowed or result != abs(a - b):
            raise ValueError("caller, record and integer arithmetic must agree")
    report = audit(
        inputs["src/lib.rt"],
        examples,
        inputs["specs/Lib.antt"],
        exact=True,
        examples_per_category=4,
    )
    if report["counts"] != {"blocked_calls": 0, "excluded_results": 0, "extra_results": 4}:
        raise ValueError("expected precisely four extra permissions")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="path to the pinned examples/fixed_geo directory")
    print(render_audit(check(parser.parse_args().root), "text"), end="")
