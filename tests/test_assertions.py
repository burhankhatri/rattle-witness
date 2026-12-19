"""Focused tests for literal Rattle test assertions and the audit CLI bridge."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rattle_witness.assertions import from_tests

ROOT = Path(__file__).resolve().parents[1]
CIVIL_SOURCE = ROOT / "third_party/rattle-seeds/civil_time/src/lib.rt"
CIVIL_SPEC = ROOT / "third_party/rattle-seeds/civil_time/specs/Lib.antt"


def cli(*args: object) -> subprocess.CompletedProcess[str]:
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


class AssertionExtractionTests(unittest.TestCase):
    def test_collects_both_boolean_choices_and_signed_integer_literals(self) -> None:
        boolean_source = b"""\
#[test]
fn leap_examples() {
    assert!(is_leap_year(2000));
    assert!(!is_leap_year(1900));
}
"""
        requirements, lines = from_tests(boolean_source, "is_leap_year")
        record = json.loads(requirements)
        self.assertEqual(record["outputs"], ["false", "true"])
        self.assertEqual(
            record["cases"],
            [
                {"args": [2000], "allowed": ["true"]},
                {"args": [1900], "allowed": ["false"]},
            ],
        )
        self.assertEqual(lines, {(2000,): 3, (1900,): 4})

        signed_source = b"""\
#[test]
fn signed_examples() {
    assert_eq!(offset(-1_000), -2_000);
}
"""
        requirements, lines = from_tests(signed_source, "offset")
        record = json.loads(requirements)
        self.assertEqual(record["outputs"], [-2000])
        self.assertEqual(record["cases"], [{"args": [-1000], "allowed": [-2000]}])
        self.assertEqual(lines, {(-1000,): 3})

    def test_duplicate_assertions_dedupe_and_conflicts_are_rejected(self) -> None:
        duplicate = b"""\
#[test]
fn examples() {
    assert_eq!(f(1), 2);
    assert_eq!(f(1), 2);
}
"""
        requirements, lines = from_tests(duplicate, "f")
        self.assertEqual(json.loads(requirements)["cases"], [{"args": [1], "allowed": [2]}])
        self.assertEqual(lines, {(1,): 3})

        conflict = b"""\
#[test]
fn examples() {
    assert!(f(1));
    assert!(!f(1));
}
"""
        with self.assertRaisesRegex(ValueError, r"conflicting assertions on lines 3 and 4"):
            from_tests(conflict, "f")

    def test_unsupported_and_missing_selection_fail_without_execution(self) -> None:
        unsupported = b"""\
#[test]
fn examples() {
    assert_eq!(f(1), other());
}
"""
        with self.assertRaisesRegex(ValueError, "unsupported assertion"):
            from_tests(unsupported, "f")

        no_selection = b"""\
#[test]
fn examples() {
    assert_eq!(other(1), 2);
}
"""
        with self.assertRaisesRegex(ValueError, "no direct literal assertions for f"):
            from_tests(no_selection, "f")

        not_executed = b"""\
#[test]
fn examples() {
    assert_eq!(f(1), 1);
    std::process::exit(91);
}
"""
        requirements, _ = from_tests(not_executed, "f")
        self.assertEqual(json.loads(requirements)["cases"], [{"args": [1], "allowed": [1]}])


class RealCivilAuditTests(unittest.TestCase):
    def test_is_leap_year_tests_exact_json_exposes_wrong_1900_true_at_line_312(self) -> None:
        result = cli(
            "audit",
            CIVIL_SOURCE,
            "--tests",
            "is_leap_year",
            "--exact",
            "--format",
            "json",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["function"], "is_leap_year")
        self.assertEqual(report["pairs_checked"], 8)
        self.assertEqual(report["counts"]["extra_results"], 2)
        self.assertEqual(report["test_lines"], [311, 312, 313, 314])
        example = report["examples"]["extra_results"]
        self.assertEqual(example["args"], [1900])
        self.assertEqual(example["output"], "true")
        self.assertEqual(example["test_line"], 312)
        self.assertNotIn("Traceback", result.stderr)

        required_only = cli("audit", CIVIL_SOURCE, "--tests", "is_leap_year", "--format", "json")
        self.assertEqual(required_only.returncode, 0, required_only.stderr)
        self.assertEqual(json.loads(required_only.stdout)["counts"]["extra_results"], 0)

    def test_days_in_month_tests_use_spec_and_report_exact_controls(self) -> None:
        result = cli(
            "audit",
            CIVIL_SOURCE,
            "--tests",
            "days_in_month",
            "--spec",
            CIVIL_SPEC,
            "--exact",
            "--format",
            "json",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["function"], "days_in_month")
        self.assertEqual(report["pairs_checked"], 4)
        self.assertEqual(report["counts"]["extra_results"], 2)
        self.assertEqual(report["test_lines"], [315, 316])
        self.assertEqual(report["examples"]["extra_results"]["test_line"], 315)

        missing_spec = cli(
            "audit", CIVIL_SOURCE, "--tests", "days_in_month", "--exact", "--format", "json"
        )
        self.assertEqual(missing_spec.returncode, 2)
        self.assertIn("unknown variable or predicate 'ValidMonth'", missing_spec.stderr)


class AuditCLISelectionTests(unittest.TestCase):
    def test_separate_baseline_detects_a_joint_test_and_contract_change(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            old = folder / "reviewed.rt"
            head = folder / "candidate.rt"
            old.write_text("#[test]\nfn review() {\n    assert!(flag(1));\n}\n")
            head.write_text(
                "pub fn flag(x: u8) -> bool\n    ensures { result ≡ false }\n"
                "{ false }\n#[test]\nfn review() {\n    assert!(!flag(1));\n}\n"
            )
            command = ("audit", head, "--tests", "flag", "--exact", "--format", "json")
            self.assertEqual(cli(*command).returncode, 0)
            result = cli(*command, "--test-source", old)
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["test_lines"], [3])
            self.assertEqual(
                report["sha256"]["tests"], hashlib.sha256(old.read_bytes()).hexdigest()
            )
            self.assertEqual(
                report["sha256"]["source"], hashlib.sha256(head.read_bytes()).hexdigest()
            )
            self.assertEqual(report["counts"]["excluded_results"], 1)
            self.assertEqual(report["counts"]["extra_results"], 1)
            result = cli("audit", head, old, "--test-source", old)
            self.assertEqual(result.returncode, 2)
            self.assertIn("requires --tests", result.stderr)

    def test_cli_selection_errors_and_audit_never_executes_test_body(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "sample.rt"
            source.write_text(
                """pub fn f(x: u8) -> u8
ensures { result ≡ x }
{ x }

#[test]
fn examples() {
    assert_eq!(f(1), 1);
    std::process::exit(91);
}
""",
                encoding="utf-8",
            )

            result = cli("audit", source, "--tests", "f", "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["test_lines"], [7])
            self.assertNotIn("Traceback", result.stderr)

            missing_mode = cli("audit", source)
            self.assertEqual(missing_mode.returncode, 2)
            self.assertIn(
                "one of the arguments requirements --tests is required", missing_mode.stderr
            )

            missing_function = cli("audit", source, "--tests", "missing")
            self.assertEqual(missing_function.returncode, 2)
            self.assertIn("no direct literal assertions for missing", missing_function.stderr)

            both_modes = cli("audit", source, source, "--tests", "f")
            self.assertEqual(both_modes.returncode, 2)
            self.assertIn(
                "argument --tests: not allowed with argument requirements", both_modes.stderr
            )


if __name__ == "__main__":
    unittest.main()
