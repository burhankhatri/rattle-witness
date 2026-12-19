"""Every retained witness should carry its own test location."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from rattle_witness.audit import audit, render_audit

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "third_party/rattle-seeds/civil_time"
SOURCE = SEED / "src/lib.rt"
SPEC = SEED / "specs/Lib.antt"
DATES = ROOT / "examples/calendar/january-february.json"


class AuditDetailTests(unittest.TestCase):
    def test_every_failure_in_order_and_all_preconditions_met(self):
        report = audit(
            SOURCE.read_bytes(),
            DATES.read_bytes(),
            SPEC.read_bytes(),
            exact=True,
            examples_per_category=60,
        )
        left = report["findings"]["excluded_results"]
        right = report["findings"]["extra_results"]
        self.assertEqual([len(left), len(right)], [60, 60])
        self.assertEqual(left[0], report["examples"]["excluded_results"])
        self.assertEqual([item["output"] for item in left], list(range(-719528, -719468)))
        self.assertEqual(right[-1]["args"], [0, 2, 29])
        self.assertEqual({item["output"] for item in right}, {-719162})
        self.assertEqual([item["line"] for item in report["postconditions"]], [96, 97, 98])
        self.assertNotIn("Showing", render_audit(report, "text"))

    def test_truncation_is_explicit_and_counts_survive(self):
        report = audit(
            SOURCE.read_bytes(), DATES.read_bytes(), SPEC.read_bytes(), examples_per_category=3
        )
        self.assertEqual(report["counts"]["excluded_results"], 60)
        self.assertEqual(len(report["findings"]["excluded_results"]), 3)
        self.assertIn("Showing 3 of 60", render_audit(report, "markdown"))
        for value in (0, -1, 2001, True):
            with self.assertRaisesRegex(ValueError, "examples per category"):
                audit(
                    SOURCE.read_bytes(),
                    DATES.read_bytes(),
                    SPEC.read_bytes(),
                    examples_per_category=value,
                )

    def test_multiple_same_file_test_locations(self):
        command = [
            sys.executable,
            "-B",
            "-m",
            "rattle_witness",
            "audit",
            SOURCE,
            "--tests",
            "is_leap_year",
            "--exact",
            "--examples",
            "2",
            "--format",
            "json",
        ]
        result = subprocess.run(command, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        rows = report["findings"]["extra_results"]
        self.assertEqual(report["examples"]["extra_results"], rows[0])
        self.assertEqual(
            [(r["args"], r["output"], r["test_line"]) for r in rows],
            [([1900], "true", 312), ([2024], "false", 313)],
        )
