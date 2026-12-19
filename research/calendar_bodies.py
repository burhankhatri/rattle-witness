#!/usr/bin/env python3
"""Cross-check pinned calendar bodies with an independent Gregorian sweep."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CIVIL = ROOT / "third_party/rattle-seeds/civil_time"
PATCH = ROOT / "examples/calendar/year-zero.patch"
ORIGINAL_SHA = "2f2fcb2ff4c084d292f3e86316cf5e2331fe88f7b43464cb9628a95a11aa280f"
REPAIRED_SHA = "939b28ac669ed6937bc3fba2a6085d971a8f2d61d4b879167b6a351ced53e011"
DATE = struct.Struct("<HBB")
DAY = struct.Struct("<q")
TOTAL = 3_652_425


def main() -> int:
    def checked(data, expected, label):
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            raise RuntimeError(f"{label} hash mismatch: expected {expected}, got {actual}")
        return data.decode()

    original = checked((CIVIL / "src/lib.rt").read_bytes(), ORIGINAL_SHA, "original")
    with tempfile.TemporaryDirectory(prefix="calendar-source-") as td:
        folder = Path(td)
        shutil.copytree(CIVIL, folder / "civil_time")
        commands = (
            ("git", "apply", "--check", str(PATCH)),
            ("git", "apply", str(PATCH)),
        )
        for command in commands:
            result = subprocess.run(
                command, cwd=folder, capture_output=True, text=True, check=False
            )
            if result.returncode:
                raise RuntimeError(f"git apply failed: {result.stderr.strip()}")
        repaired = checked(
            (folder / "civil_time/src/lib.rt").read_bytes(), REPAIRED_SHA, "repaired"
        )

    def body(source, name):
        pattern = re.compile(
            rf"(?ms)^(pub fn {re.escape(name)}\([^\n]+\) -> \w+)\n"
            rf"(?:    (?:requires|ensures) \{{[^\n]*\}}\n)+(?P<body>^\{{\n.*?^\}})$"
        )
        matches = list(pattern.finditer(source))
        if len(matches) != 1:
            raise RuntimeError(f"expected one exact declaration for {name}, got {len(matches)}")
        match = matches[0]
        return match.group(1) + "\n" + match.group("body")

    driver = r"""
use std::io::{Read, Write};

fn main() {
    assert_eq!(days_from_civil(1970, 1, 1), 0);

    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    assert_eq!(input.len() % 4, 0);

    let mut output = Vec::with_capacity(input.len() * 2);
    for row in input.chunks_exact(4) {
        let year = u16::from_le_bytes([row[0], row[1]]) as u32;
        let days = days_from_civil(year, row[2], row[3]);
        output.extend_from_slice(&days.to_le_bytes());
    }
    std::io::stdout().write_all(&output).unwrap();
}
"""

    def harness(source):
        names = ("days_since_0000_03_01", "days_from_civil")
        return "\n\n".join(body(source, name) for name in names) + driver

    def month_days(year, month):
        if month == 2:
            return 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28
        return 30 if month in (4, 6, 9, 11) else 31

    def rows():
        unix = 0
        for year in range(1970):
            for month in range(1, 13):
                unix -= month_days(year, month)
        for year in range(10_000):
            for month in range(1, 13):
                for day in range(1, month_days(year, month) + 1):
                    yield year, month, day, unix
                    unix += 1

    input_data = bytearray()
    for year, month, day, _ in rows():
        input_data.extend(DATE.pack(year, month, day))
    if len(input_data) // DATE.size != TOTAL:
        raise RuntimeError("calendar count is not 3,652,425")

    def run(source):
        with tempfile.TemporaryDirectory(prefix="calendar-rust-") as td:
            folder, rust = Path(td), Path(td) / "harness.rs"
            binary = folder / "harness"
            rust.write_text(harness(source))
            result = subprocess.run(
                ["rustc", str(rust), "-O", "-C", "overflow-checks=yes", "-o", str(binary)],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            if result.returncode:
                raise RuntimeError(f"rustc failed:\n{result.stdout}{result.stderr}")
            result = subprocess.run(
                [str(binary)], input=input_data, capture_output=True, check=False, timeout=120
            )
            if result.returncode:
                raise RuntimeError(f"Rust harness failed ({result.returncode}): {result.stderr!r}")
            return result.stdout

    print(f"dates_checked={TOTAL}")
    for label, source in (("original", original), ("repaired", repaired)):
        output = run(source)
        if len(output) != TOTAL * DAY.size:
            raise RuntimeError("output size mismatch")
        with ZipFile(ROOT / "evidence/calendar/50543453163.zip") as archive:
            native = json.loads(archive.read(f"{label}/sweep.json"))
        if (
            hashlib.sha256(input_data).hexdigest() != native["input_sha256"]
            or hashlib.sha256(output).hexdigest() != native["output_sha256"]
        ):
            raise RuntimeError(f"{label} differs from the archived native stream")
        print(f"{label} matched the archived Rattle input and output hashes")
        failures = []
        for (observed,), (year, month, day, expected) in zip(DAY.iter_unpack(output), rows()):
            if observed != expected:
                failures.append((year, month, day, expected, observed, observed - expected))
        if label == "original":
            valid = len(failures) == 60 and all(
                y == 0 and m in (1, 2) and d == 366 for y, m, _, _, _, d in failures
            )
            if not valid:
                raise RuntimeError(
                    "original did not have exactly +366 deltas for year-zero Jan/Feb"
                )
        elif failures:
            raise RuntimeError(f"repaired body still has {len(failures)} mismatches")
        print(f"{label}: mismatches={len(failures)}")
        items = (("first", failures[0]), ("last", failures[-1])) if failures else ()
        for title, item in items:
            print(
                f"{label}: {title}={item[0]:04d}-{item[1]:02d}-{item[2]:02d} expected={item[3]} observed={item[4]} delta={item[5]}"
            )
        if not failures:
            print(f"{label}: first=none last=none")
    print(f"original_sha256={ORIGINAL_SHA}\nrepaired_sha256={REPAIRED_SHA}")
    print("rustc=PASS (-O -C overflow-checks=yes, extracted bodies only)")
    print("verification=PASS")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        raise SystemExit(f"calendar_bodies: ERROR: {exc}")
