"""Focused tests for the scalar source audit and its command-line wrapper."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rattle_witness.audit import audit
from rattle_witness.clauses import extract, literal, tokens

ROOT = Path(__file__).resolve().parents[1]
CIVIL_SOURCE = ROOT / "third_party/rattle-seeds/civil_time/src/lib.rt"
CIVIL_SPEC = ROOT / "third_party/rattle-seeds/civil_time/specs/Lib.antt"


def record(
    function: str, outputs: list[int], cases: list[tuple[list[int], list[int] | None]]
) -> bytes:
    return json.dumps(
        {
            "format": "rattle-witness/v1",
            "function": function,
            "outputs": outputs,
            "cases": [{"args": args, "allowed": allowed} for args, allowed in cases],
        },
        separators=(",", ":"),
    ).encode("utf-8")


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


class ClauseTests(unittest.TestCase):
    def test_real_civil_contract_evaluates_negative_boundary_and_epoch(self) -> None:
        source = CIVIL_SOURCE.read_text(encoding="utf-8")
        spec = CIVIL_SPEC.read_text(encoding="utf-8")
        contract = extract(source, "days_from_civil", spec)

        self.assertEqual(
            contract.parameters,
            (("year", "u32"), ("month", "u8"), ("day", "u8")),
        )
        for args in ((0, 1, 1), (1970, 1, 1)):
            with self.subTest(args=args):
                self.assertEqual(contract.failures(contract.requires, contract.bind(args)), [])

        year_zero = {**contract.bind((0, 1, 1)), "result": -719528}
        self.assertEqual(
            [clause.line for clause in contract.failures(contract.ensures, year_zero)],
            [96],
        )
        epoch = {**contract.bind((1970, 1, 1)), "result": 0}
        self.assertEqual(contract.failures(contract.ensures, epoch), [])

    def test_leap_year_clauses_cover_exact_gregorian_boundaries(self) -> None:
        source = CIVIL_SOURCE.read_text(encoding="utf-8")
        contract = extract(source, "is_leap_year")
        expected = {
            0: True,
            1: False,
            4: True,
            100: False,
            400: True,
            1900: False,
            2000: True,
            2004: True,
            2100: False,
            2400: True,
        }
        for year, result in expected.items():
            with self.subTest(year=year):
                self.assertEqual(
                    contract.failures(
                        contract.ensures, {**contract.bind((year,)), "result": result}
                    ),
                    [],
                )

        # The two checked implications are not a complete Gregorian definition:
        # they permit a non-leap century to return true and a divisible-by-four
        # year to return false.  Keep these controls explicit so the audit does
        # not silently claim a stronger contract than the source supplies.
        self.assertEqual(
            contract.failures(contract.ensures, {**contract.bind((1900,)), "result": True}), []
        )
        self.assertEqual(
            contract.failures(contract.ensures, {**contract.bind((2024,)), "result": False}), []
        )
        self.assertTrue(
            contract.failures(contract.ensures, {**contract.bind((2000,)), "result": False})
        )

    def test_literal_tokens_and_extract_reject_invalid_or_unsupported_input(self) -> None:
        with self.assertRaises(ValueError):
            literal(256, "u8")
        with self.assertRaises(ValueError):
            literal(-1, "u8")
        with self.assertRaises(ValueError):
            tokens("result ^ 1")
        self.assertEqual(tokens("result  1"), ("result", "1"))
        adjacent = extract("pub fn f(x: u8) -> u8\nensures { result 1 }\n{ x }", "f")
        with self.assertRaisesRegex(ValueError, "unsupported tokens"):
            adjacent.failures(adjacent.ensures, {**adjacent.bind((1,)), "result": 1})

        with self.assertRaisesRegex(ValueError, "block comments"):
            extract("/* no */\npub fn f(x: u8) -> u8\nensures { result ≡ x }\n{ x }", "f")
        with self.assertRaisesRegex(ValueError, "no postcondition"):
            extract("pub fn f(x: u8) -> u8\nrequires { x < 2 }\n{ x }", "f")
        with self.assertRaisesRegex(ValueError, "unsupported parameter"):
            extract("pub fn f(x: usize) -> u8\nensures { result ≡ x }\n{ x }", "f")

    def test_missing_predicate_is_reported_at_the_clause_line(self) -> None:
        source = "pub fn f(x: u8) -> u8\nrequires { Missing x }\nensures { result ≡ x }\n{ x }"
        contract = extract(source, "f")
        with self.assertRaisesRegex(ValueError, r"line 2: unknown variable or predicate 'Missing'"):
            contract.failures(contract.requires, contract.bind((1,)))

    def test_natural_arithmetic_precedence_associativity_parentheses_and_floor(self) -> None:
        cases = (
            ("1 + 20 / 3 * 2 % 5", 3),
            ("20 / 3 / 2", 3),
            ("((1 + 2) * 5) / 2", 7),
            ("17 / 5", 3),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                source = f"pub fn f() -> u8\nensures {{ result ≡ {expression} }}\n{{ 0 }}"
                contract = extract(source, "f")
                self.assertEqual(contract.failures(contract.ensures, {"result": expected}), [])

    def test_natural_arithmetic_rejects_negative_operands_and_zero_divisors(self) -> None:
        for expression in (
            "neg_ℤ 1 + 2",
            "2 + neg_ℤ 1",
            "neg_ℤ 1 * 2",
            "2 * neg_ℤ 1",
            "neg_ℤ 1 / 2",
            "2 / neg_ℤ 1",
            "neg_ℤ 1 % 2",
            "2 % neg_ℤ 1",
        ):
            with self.subTest(expression=expression):
                source = f"pub fn f() -> u8\nensures {{ result ≡ {expression} }}\n{{ 0 }}"
                contract = extract(source, "f")
                with self.assertRaises(ValueError):
                    contract.failures(contract.ensures, {"result": 0})

        for expression in ("1 / 0", "1 % 0"):
            with self.subTest(expression=expression):
                source = f"pub fn f() -> u8\nensures {{ result ≡ {expression} }}\n{{ 0 }}"
                contract = extract(source, "f")
                with self.assertRaises(ValueError):
                    contract.failures(contract.ensures, {"result": 0})

    def test_tie_clause_permits_two_outputs_only_at_the_halfway_point(self) -> None:
        source = (
            "pub fn round(s: u8) -> u8\n"
            "ensures { (s ≤ result * 6 + 3) × (result * 6 ≤ s + 3) }\n"
            "{ s / 6 }\n"
        )
        contract = extract(source, "round")
        for sample, expected in ((8, {1}), (9, {1, 2})):
            with self.subTest(sample=sample):
                env = contract.bind((sample,))
                permitted = {
                    result
                    for result in range(4)
                    if not contract.failures(contract.ensures, {**env, "result": result})
                }
                self.assertEqual(permitted, expected)


class AuditTests(unittest.TestCase):
    def test_real_civil_audit_reports_boundary_failure_and_epoch_pass(self) -> None:
        report = audit(
            CIVIL_SOURCE.read_bytes(),
            record(
                "days_from_civil",
                [-719528, 0],
                [([0, 1, 1], [-719528]), ([1970, 1, 1], [0])],
            ),
            CIVIL_SPEC.read_bytes(),
        )
        self.assertEqual(report["cases"], 2)
        self.assertEqual(report["pairs_checked"], 2)
        self.assertEqual(report["counts"]["excluded_results"], 1)
        self.assertEqual(report["counts"]["blocked_calls"], 0)
        self.assertEqual(report["counts"]["extra_results"], 0)
        self.assertEqual(report["examples"]["excluded_results"]["args"], [0, 1, 1])
        self.assertEqual(report["examples"]["excluded_results"]["failed"][0]["line"], 96)
        self.assertEqual(
            report["scope"], "Finite scalar clauses only. No program execution or proof checking."
        )

    def test_audit_exact_mode_finds_an_unwanted_permitted_result(self) -> None:
        source = "pub fn cap(x: u8) -> u8\nensures { result ≤ 2 }\n{ x }"
        report = audit(
            source.encode(),
            record("cap", [0, 1], [([1], [1])]),
            exact=True,
        )
        self.assertEqual(report["pairs_checked"], 2)
        self.assertEqual(report["counts"]["extra_results"], 1)
        self.assertEqual(report["examples"]["extra_results"]["output"], 0)

    def test_all_blocked_requirements_are_a_real_finding(self) -> None:
        source = "pub fn f(x: u8) -> u8\nrequires { x < 0 }\nensures { result ≡ 0 }\n{ 0 }"
        report = audit(source.encode(), record("f", [0], [([0], [0])]))
        self.assertEqual(report["pairs_checked"], 0)
        self.assertEqual(report["counts"]["blocked_calls"], 1)
        self.assertEqual(report["counts"]["excluded_results"], 0)

    def test_audit_rejects_observations_and_unsupported_clause_evaluation(self) -> None:
        observed = json.loads(record("f", [0], [([0], [0])]))
        observed["cases"][0]["observed"] = 0
        with self.assertRaisesRegex(ValueError, "callable examples"):
            audit(
                "pub fn f(x: u8) -> u8\nensures { result ≡ x }\n{ x }".encode(),
                json.dumps(observed).encode(),
            )

        unsupported = "pub fn f(x: u8) -> u8\nensures { result ^ 1 ≤ 2 }\n{ x }".encode()
        with self.assertRaises(ValueError):
            audit(unsupported, record("f", [0], [([0], [0])]))


class AuditCLITests(unittest.TestCase):
    def test_audit_json_exit_status_and_text_rendering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            source = folder / "civil.rt"
            spec = folder / "civil.antt"
            requirements = folder / "requirements.json"
            source.write_bytes(CIVIL_SOURCE.read_bytes())
            spec.write_bytes(CIVIL_SPEC.read_bytes())
            requirements.write_bytes(
                record(
                    "days_from_civil",
                    [-719528, 0],
                    [([0, 1, 1], [-719528]), ([1970, 1, 1], [0])],
                )
            )

            result = cli("audit", source, requirements, "--spec", spec, "--format", "json")
            self.assertEqual(result.returncode, 1, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["counts"]["excluded_results"], 1)
            self.assertEqual(payload["examples"]["excluded_results"]["failed"][0]["line"], 96)
            self.assertNotIn("Traceback", result.stderr)

            text = cli("audit", source, requirements, "--spec", spec)
            self.assertEqual(text.returncode, 1, text.stderr)
            self.assertIn("Line 96", text.stdout)
            self.assertIn("days_from_civil(0, 1, 1)", text.stdout)

    def test_audit_cli_clean_case_returns_zero_and_invalid_input_returns_two(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            source = folder / "sample.rt"
            requirements = folder / "requirements.json"
            source.write_text(
                "pub fn f(x: u8) -> u8\nensures { result ≡ x }\n{ x }\n",
                encoding="utf-8",
            )
            requirements.write_bytes(record("f", [0], [([0], [0])]))
            clean = cli("audit", source, requirements, "--format", "json")
            self.assertEqual(clean.returncode, 0, clean.stderr)
            self.assertEqual(
                json.loads(clean.stdout)["counts"],
                {
                    "blocked_calls": 0,
                    "excluded_results": 0,
                    "extra_results": 0,
                },
            )

            requirements.write_bytes(b"{")
            invalid = cli("audit", source, requirements)
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("rattle-witness:", invalid.stderr)
            self.assertNotIn("Traceback", invalid.stderr)

    def test_audit_cli_controls_report_blocked_and_exact_findings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            blocked_source = folder / "blocked.rt"
            blocked_requirements = folder / "blocked.json"
            blocked_source.write_text(
                "pub fn f(x: u8) -> u8\nrequires { x < 0 }\nensures { result ≡ 0 }\n{ 0 }\n",
                encoding="utf-8",
            )
            blocked_requirements.write_bytes(record("f", [0], [([0], [0])]))
            blocked = cli("audit", blocked_source, blocked_requirements, "--format", "json")
            self.assertEqual(blocked.returncode, 1, blocked.stderr)
            self.assertEqual(json.loads(blocked.stdout)["counts"]["blocked_calls"], 1)

            exact_source = folder / "exact.rt"
            exact_requirements = folder / "exact.json"
            exact_source.write_text(
                "pub fn cap(x: u8) -> u8\nensures { result ≤ 2 }\n{ x }\n",
                encoding="utf-8",
            )
            exact_requirements.write_bytes(record("cap", [0, 1], [([1], [1])]))
            exact = cli("audit", exact_source, exact_requirements, "--exact", "--format", "json")
            self.assertEqual(exact.returncode, 1, exact.stderr)
            self.assertEqual(json.loads(exact.stdout)["counts"]["extra_results"], 1)


if __name__ == "__main__":
    unittest.main()
