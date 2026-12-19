"""Independent fixtures for a proleptic Gregorian calendar with year zero."""

from __future__ import annotations

import argparse
import calendar
import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent


def unix_day(year: int, month: int, day: int) -> int:
    # datetime.date starts at year 1. Shift BOTH dates by one Gregorian cycle
    # for comparisons involving year 0. Never adjust an invalid date into range.
    shift = 400 if year == 0 else 0
    return (date(year + shift, month, day) - date(1970 + shift, 1, 1)).days


def requirements(name, rows, extra=()):
    cases = [{"args": list(args), "allowed": [expected]} for args, expected in rows]
    values = sorted({c["allowed"][0] for c in cases} | set(extra))
    lines = [
        "{",
        '  "format": "rattle-witness/v1",',
        f'  "function": "{name}",',
        f'  "outputs": {json.dumps(values)},',
        '  "cases": [',
    ]
    lines.append(",\n".join("    " + json.dumps(c) for c in cases))
    return "\n".join([*lines, "  ]", "}", ""]).encode("ascii")


def fixtures():
    start = [(0, m, d) for m in (1, 2) for d in range(1, calendar.monthrange(0, m)[1] + 1)]
    controls = [
        (0, 3, 1),
        (0, 12, 31),
        (1, 1, 1),
        (1900, 3, 1),
        (1970, 1, 1),
        (2000, 2, 29),
        (2024, 2, 29),
        (9999, 12, 31),
    ]
    for filename, dates in [
        ("january-february", start),
        ("controls", controls),
        ("first-day", [start[0]]),
    ]:
        # A second, unambiguously different Gregorian date is a candidate foil.
        yield (
            filename,
            requirements(
                "days_from_civil", [(t, unix_day(*t)) for t in dates], [unix_day(1, 1, 1)]
            ),
        )
    # These four years appear in the upstream test itself.
    yield (
        "leap-years",
        requirements(
            "is_leap_year",
            [((y,), str(calendar.isleap(y)).lower()) for y in (1900, 2000, 2024, 2026)],
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the example records")
    args = parser.parse_args()
    for stem, data in fixtures():
        path = HERE / f"{stem}.json"
        if args.write:
            path.write_bytes(data)
        if path.read_bytes() != data:
            raise SystemExit(f"{path.name} differs from the calendar oracle")
        print(f"Matched {path.name}")


if __name__ == "__main__":
    main()
