"""Compare both native programs with a chronological Gregorian enumeration."""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import struct
import subprocess
from pathlib import Path

DATE = struct.Struct("<HBB")
DAY = struct.Struct("<q")
START = -(1970 * 365 + calendar.leapdays(0, 1970))
TOTAL = 25 * 146_097


def dates() -> bytes:
    rows = bytearray()
    for year in range(10_000):
        for month in range(1, 13):
            length = calendar.monthrange(year, month)[1]
            for day in range(1, length + 1):
                rows.extend(DATE.pack(year, month, day))
    if len(rows) != TOTAL * DATE.size or DATE.unpack_from(rows, -START * DATE.size) != (1970, 1, 1):
        raise ValueError("calendar size or epoch mismatch")
    return bytes(rows)


def compare(rows: bytes, output: bytes) -> dict:
    if len(rows) != TOTAL * DATE.size or len(output) != TOTAL * DAY.size:
        raise ValueError("missing or extra records")
    mismatches = []
    for index, (actual,) in enumerate(DAY.iter_unpack(output)):
        expected = START + index
        if actual != expected:
            y, m, d = DATE.unpack_from(rows, index * DATE.size)
            mismatches.append(
                {"date": f"{y:04d}-{m:02d}-{d:02d}", "expected": expected, "actual": actual}
            )
            if len(mismatches) > 60:
                raise ValueError("more mismatches than the expected year-zero interval")
    return {
        "dates": TOTAL,
        "input_sha256": hashlib.sha256(rows).hexdigest(),
        "output_sha256": hashlib.sha256(output).hexdigest(),
        "mismatches": mismatches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("variant", choices=["original", "repaired"])
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    rows = dates()
    run = subprocess.run(
        [args.program.resolve(strict=True)],
        input=rows,
        capture_output=True,
        check=True,
        timeout=120,
    )
    if run.stderr:
        raise ValueError("unexpected diagnostics from native program")
    report = compare(rows, run.stdout)
    errors = report["mismatches"]
    with args.report.open("x", encoding="utf-8") as fp:
        print(json.dumps(report, indent=2, sort_keys=True), file=fp)
    expected = 60 if args.variant == "original" else 0
    if len(errors) != expected or any(
        item["expected"] != START + i or item["actual"] != START + i + 366
        for i, item in enumerate(errors)
    ):
        raise ValueError(f"unanticipated results for {args.variant}")
    print(f"{args.variant}  {TOTAL:,} dates, {len(errors)} wrong results")
    if errors:
        print("First", errors[0], "Last", errors[-1])


if __name__ == "__main__":
    main()
