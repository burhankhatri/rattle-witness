"""End-to-end checks for source-contract review and its exit policy."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "third_party/rattle-seeds/civil_time"
SOURCE = SEED / "src/lib.rt"
SPEC = SEED / "specs/Lib.antt"
CALENDAR = ROOT / "examples/calendar"
PATCH = CALENDAR / "year-zero.patch"


def invoke(*args: object) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, "-B", "-m", "rattle_witness", *(str(arg) for arg in args)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


def source(postcondition: str, *, parameter_type: str = "u8") -> bytes:
    return (
        f"pub fn f(x: {parameter_type}) -> u8\nensures {{ {postcondition} }}\n{{ x }}\n"
    ).encode()


def requirements() -> bytes:
    return json.dumps(
        {
            "format": "rattle-witness/v1",
            "function": "f",
            "outputs": [1, 2],
            "cases": [{"args": [1], "allowed": [1]}],
        },
        separators=(",", ":"),
    ).encode()


class ReviewCLITests(unittest.TestCase):
    def write_pair(
        self, folder: Path, base: bytes, head: bytes, record: bytes | None = None
    ) -> tuple[Path, Path, Path]:
        base_path = folder / "base.rt"
        head_path = folder / "head.rt"
        requirements_path = folder / "requirements.json"
        base_path.write_bytes(base)
        head_path.write_bytes(head)
        requirements_path.write_bytes(requirements() if record is None else record)
        return base_path, head_path, requirements_path

    def review_json(self, *args: object, status: int = 0) -> dict:
        result = invoke(*args, "--format", "json")
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return json.loads(result.stdout)

    def test_identity_reverse_and_no_change_cover_exit_policy(self) -> None:
        exact = source("result ≡ 1")
        weak = source("result ≤ 2")
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            base, head, record = self.write_pair(folder, exact, weak)
            introduced = self.review_json("review", base, head, record, status=1)
            self.assertEqual(introduced["format"], "rattle-witness/review/v1")
            self.assertEqual(introduced["counts"]["introduced"]["extra_results"], 1)
            self.assertEqual(introduced["findings"]["introduced"]["extra_results"][0]["args"], [1])
            self.assertEqual(introduced["findings"]["introduced"]["extra_results"][0]["output"], 2)

            resolved = self.review_json("review", head, base, record)
            self.assertEqual(resolved["counts"]["resolved"]["extra_results"], 1)
            self.assertEqual(resolved["findings"]["resolved"]["extra_results"][0]["output"], 2)
            self.review_json("review", head, base, record, "--fail-on", "any", status=0)

            persistent_base, persistent_head, _ = self.write_pair(folder, weak, weak)
            persistent = self.review_json("review", persistent_base, persistent_head, record)
            self.assertEqual(persistent["counts"]["persistent"]["extra_results"], 1)
            self.review_json(
                "review", persistent_base, persistent_head, record, "--fail-on", "any", status=1
            )
            unchanged_base, unchanged_head, _ = self.write_pair(folder, exact, exact)
            unchanged = self.review_json("review", unchanged_base, unchanged_head, record)
            self.assertEqual(
                sum(sum(counts.values()) for counts in unchanged["counts"].values()), 0
            )

    def test_changed_head_tests_are_not_used_as_baseline_requirements(self) -> None:
        base = """\
pub fn f(x: u8) -> u8
ensures { result ≡ 1 }
{ x }
#[test]
fn examples() {
    assert_eq!(f(1), 1);
}
""".encode()
        head = """\
pub fn f(x: u8) -> u8
ensures { result ≡ 2 }
{ x }
#[test]
fn examples() {
    assert_eq!(f(1), 2);
}
""".encode()
        with tempfile.TemporaryDirectory() as td:
            base_path, head_path, _ = self.write_pair(Path(td), base, head)
            report = self.review_json("review", base_path, head_path, "--tests", "f", status=1)
        self.assertEqual(report["cases"], 1)
        self.assertEqual(report["counts"]["introduced"]["excluded_results"], 1)
        finding = report["findings"]["introduced"]["excluded_results"][0]
        self.assertEqual(finding["args"], [1])
        self.assertEqual(finding["output"], 1)
        self.assertEqual(finding["test_line"], 6)

    def test_invalid_cli_and_incompatible_scalar_signature_exit_two(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            base, head, record = self.write_pair(folder, source("result ≡ 1"), source("result ≡ 1"))
            invalid = invoke("review", base, head)
            self.assertEqual(invalid.returncode, 2)
            self.assertNotIn("Traceback", invalid.stderr)

            incompatible = source("result ≡ 1", parameter_type="u16")
            head.write_bytes(incompatible)
            result = invoke("review", base, head, record)
            self.assertEqual(result.returncode, 2)
            self.assertIn("incompatible scalar signatures", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_calendar_patch_resolves_one_exclusion_and_one_extra(self) -> None:
        with tempfile.TemporaryDirectory(prefix="calendar-review-") as td:
            folder = Path(td)
            shutil.copytree(SEED, folder / "civil_time")
            applied = subprocess.run(
                ["git", "apply", str(PATCH.resolve())],
                cwd=folder,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)

            patched = folder / "civil_time/src/lib.rt"
            report = self.review_json(
                "review",
                SOURCE.relative_to(ROOT),
                patched,
                CALENDAR / "first-day.json",
                "--spec",
                SPEC.relative_to(ROOT),
            )

        self.assertEqual(report["function"], "days_from_civil")
        self.assertEqual(report["counts"]["resolved"]["excluded_results"], 1)
        self.assertEqual(report["counts"]["resolved"]["extra_results"], 1)
        self.assertEqual(report["findings"]["resolved"]["excluded_results"][0]["output"], -719528)
        self.assertEqual(report["findings"]["resolved"]["extra_results"][0]["output"], -719162)
        for status in ("introduced", "persistent", "masked", "newly_checked"):
            self.assertEqual(sum(report["counts"][status].values()), 0)


if __name__ == "__main__":
    unittest.main()
