"""Focused tests for signed scalar predicates supplied by an AnTT spec."""

from __future__ import annotations

import unittest

from rattle_witness.clauses import extract

SIGNED_SPEC = """\
abbrev pub InRange : ℤ → Type 0
InRange value = (neg_ℤ (pos 2) ≤ℤ value) × (value ≤ℤ pos 2)
"""

NATURAL_SPEC = """\
abbrev pub NatRange : ℕ → Type 0
NatRange value = value ≤ 2
"""


def source(reference: str) -> str:
    return f"""\
pub fn f(value: i64) -> u8
requires {{ {reference} value }}
ensures {{ result ≡ 0 }}
{{ 0 }}
"""


class SignedPredicateTests(unittest.TestCase):
    def test_signed_predicate_accepts_bare_and_specs_references_at_boundaries(self) -> None:
        for reference in ("InRange", "specs.InRange"):
            with self.subTest(reference=reference):
                contract = extract(source(reference), "f", SIGNED_SPEC)
                for value in (-2, 2):
                    with self.subTest(value=value):
                        environment = contract.bind((value,))
                        self.assertEqual(contract.failures(contract.requires, environment), [])

                outside = contract.bind((-3,))
                self.assertTrue(contract.failures(contract.requires, outside))

    def test_unknown_prefix_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            contract = extract(source("foreign.InRange"), "f", SIGNED_SPEC)
            contract.failures(contract.requires, contract.bind((0,)))

    def test_duplicate_signed_predicate_definition_is_rejected(self) -> None:
        duplicate = SIGNED_SPEC + SIGNED_SPEC
        with self.assertRaises(ValueError):
            extract(source("InRange"), "f", duplicate)

    def test_natural_predicate_rejects_a_negative_argument(self) -> None:
        source_text = """\
pub fn f() -> u8
requires { NatRange neg_ℤ 1 }
ensures { result ≡ 0 }
{ 0 }
"""
        contract = extract(source_text, "f", NATURAL_SPEC)
        with self.assertRaises(ValueError):
            contract.failures(contract.requires, {})

    def test_unrelated_qualified_predicate_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            contract = extract(source("specs.Unrelated"), "f", SIGNED_SPEC)
            contract.failures(contract.requires, contract.bind((0,)))

    def test_omitting_the_spec_reports_the_missing_predicate(self) -> None:
        contract = extract(source("InRange"), "f")
        with self.assertRaisesRegex(ValueError, r"unknown variable or predicate 'InRange'"):
            contract.failures(contract.requires, contract.bind((0,)))


if __name__ == "__main__":
    unittest.main()
