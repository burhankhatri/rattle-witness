from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rattle_witness.audit import audit

ROOT = Path(__file__).resolve().parents[1]
SEEDS = ROOT / "third_party/rattle-seeds"
CIVIL = SEEDS / "civil_time"
SOURCE = CIVIL / "src/lib.rt"
SPEC = CIVIL / "specs/Lib.antt"
CHECKSUMS = SEEDS / "SHA256SUMS"
CALENDAR = ROOT / "examples/calendar"
PATCH = CALENDAR / "year-zero.patch"


def manifest() -> dict[Path, str]:
    entries: dict[Path, str] = {}
    for line in CHECKSUMS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, relative = line.split(maxsplit=1)
        path = Path(relative)
        if len(digest) != hashlib.sha256().digest_size * 2:
            raise AssertionError(f"invalid SHA-256 entry for {relative}")
        if path in entries:
            raise AssertionError(f"duplicate checksum entry for {relative}")
        entries[path] = digest
    return entries


def report(requirements: str, *, source: bytes | None = None, exact: bool = False) -> dict:
    return audit(
        SOURCE.read_bytes() if source is None else source,
        (CALENDAR / requirements).read_bytes(),
        SPEC.read_bytes(),
        exact=exact,
    )


class CalendarTests(unittest.TestCase):
    def test_vendored_hashes_and_calendar_fixture_generator(self) -> None:
        entries = manifest()
        self.assertEqual(
            set(entries),
            {
                Path("civil_time/src/lib.rt"),
                Path("civil_time/specs/Lib.antt"),
                Path("civil_time/proofs/Lib.antt"),
                Path("civil_time/Seed.toml"),
                Path("civil_time/LICENSE"),
            },
        )
        for relative, expected in entries.items():
            path = SEEDS / relative
            self.assertTrue(path.is_file(), relative)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, relative)

        generated = subprocess.run(
            [sys.executable, "-B", "generate.py"],
            cwd=CALENDAR,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(generated.returncode, 0, generated.stderr)
        self.assertEqual(generated.stderr, "")
        self.assertEqual(
            generated.stdout.splitlines(),
            [
                "Matched january-february.json",
                "Matched controls.json",
                "Matched first-day.json",
                "Matched leap-years.json",
            ],
        )

    def test_original_boundary_and_january_february_audit(self) -> None:
        first_day = report("first-day.json", exact=True)
        self.assertEqual(first_day["pairs_checked"], 2)
        self.assertEqual(
            first_day["counts"],
            {"blocked_calls": 0, "excluded_results": 1, "extra_results": 1},
        )
        rejected = first_day["examples"]["excluded_results"]
        self.assertEqual(rejected["args"], [0, 1, 1])
        self.assertEqual(rejected["output"], -719528)
        self.assertEqual(rejected["failed"][0]["line"], 96)
        admitted = first_day["examples"]["extra_results"]
        self.assertEqual(admitted["args"], [0, 1, 1])
        self.assertEqual(admitted["output"], -719162)

        january_february = report("january-february.json")
        self.assertEqual(january_february["cases"], 60)
        self.assertEqual(january_february["pairs_checked"], 60)
        self.assertEqual(
            january_february["counts"],
            {"blocked_calls": 0, "excluded_results": 60, "extra_results": 0},
        )

    def test_controls_and_negative_contract_controls(self) -> None:
        controls = report("controls.json")
        self.assertEqual(controls["cases"], 8)
        self.assertEqual(controls["pairs_checked"], 8)
        self.assertEqual(
            controls["counts"],
            {"blocked_calls": 0, "excluded_results": 0, "extra_results": 0},
        )

        original = SOURCE.read_text(encoding="utf-8")
        lowered_bound = original.replace(
            "ensures { neg_ℤ (pos 719468) ≤ℤ result }",
            "ensures { neg_ℤ (pos 719528) ≤ℤ result }",
            1,
        )
        self.assertNotEqual(lowered_bound, original)
        lower_only = report("first-day.json", source=lowered_bound.encode(), exact=True)
        self.assertEqual(lower_only["counts"]["blocked_calls"], 0)
        self.assertEqual(lower_only["counts"]["excluded_results"], 0)
        self.assertEqual(lower_only["counts"]["extra_results"], 1)
        self.assertEqual(lower_only["examples"]["extra_results"]["output"], -719162)

        ban_year_zero = original.replace(
            """pub fn days_from_civil(year: u32, month: u8, day: u8) -> i64
    requires { year ≤ 9999 }
    requires { ValidMonth month }
    requires { ValidDay day }
    ensures { neg_ℤ (pos 719468) ≤ℤ result }""",
            """pub fn days_from_civil(year: u32, month: u8, day: u8) -> i64
    requires { year ≤ 9999 }
    requires { 0 < year }
    requires { ValidMonth month }
    requires { ValidDay day }
    ensures { neg_ℤ (pos 719468) ≤ℤ result }""",
            1,
        )
        self.assertNotEqual(ban_year_zero, original)
        banned = report("january-february.json", source=ban_year_zero.encode())
        self.assertEqual(banned["pairs_checked"], 0)
        self.assertEqual(
            banned["counts"],
            {"blocked_calls": 60, "excluded_results": 0, "extra_results": 0},
        )

    def test_year_zero_patch_exactly_covers_january_february(self) -> None:
        with tempfile.TemporaryDirectory(prefix="calendar-audit-") as temporary:
            folder = Path(temporary)
            shutil.copytree(CIVIL, folder / "civil_time")
            patch = PATCH.resolve()

            checked = subprocess.run(
                ["git", "apply", "--check", str(patch)],
                cwd=folder,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr)
            applied = subprocess.run(
                ["git", "apply", str(patch)],
                cwd=folder,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)

            patched_source = (folder / "civil_time/src/lib.rt").read_bytes()
            exact = audit(
                patched_source,
                (CALENDAR / "january-february.json").read_bytes(),
                (folder / "civil_time/specs/Lib.antt").read_bytes(),
                exact=True,
            )
            self.assertEqual(exact["pairs_checked"], 3660)
            self.assertEqual(
                exact["counts"],
                {"blocked_calls": 0, "excluded_results": 0, "extra_results": 0},
            )

            controls = audit(
                patched_source,
                (CALENDAR / "controls.json").read_bytes(),
                (folder / "civil_time/specs/Lib.antt").read_bytes(),
            )
            self.assertEqual(controls["cases"], 8)
            self.assertEqual(controls["pairs_checked"], 8)
            self.assertEqual(
                controls["counts"],
                {"blocked_calls": 0, "excluded_results": 0, "extra_results": 0},
            )
