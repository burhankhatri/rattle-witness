"""Recompute both experiments and compare with the frozen JSON snapshots."""
from __future__ import annotations

import difflib
import json
from pathlib import Path
import platform
import sys

import contract_lab
import swap_lab

HERE = Path(__file__).resolve().parent


def main() -> int:
    print(f"Python {platform.python_version()} | {platform.system()} {platform.machine()}")
    results = {
        "contracts": contract_lab.run(),
        "swaps": swap_lab.run(HERE / "base64-22.jsonl"),
    }
    failed = False
    for name, result in results.items():
        expected = (HERE / "expected" / f"{name}.json").read_text(encoding="utf-8")
        actual = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if expected != actual:
            failed = True
            print("".join(difflib.unified_diff(
                expected.splitlines(True), actual.splitlines(True),
                fromfile=f"expected/{name}.json", tofile=f"observed/{name}.json",
            )))
        else:
            print(f"PASS {name} matched its frozen snapshot")
    print("Scope: finite Python models and synthetic codecs only. No Rattle verdict.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
