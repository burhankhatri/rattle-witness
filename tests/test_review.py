"""A change of coverage must not be mistaken for a corrected result."""

from __future__ import annotations

import json
import unittest
from itertools import product

from rattle_witness.review import render_review, review, should_fail

REQUIREMENTS = json.dumps(
    {
        "format": "rattle-witness/v1",
        "function": "flag",
        "outputs": ["false", "true"],
        "cases": [{"args": [1], "allowed": ["true"]}],
    }
).encode()


def program(allowed: str) -> bytes:
    condition = {
        "blocked": "x < 1",
        "both": "x ≤ 1",
        "right": "x ≤ 1",
        "wrong": "x ≤ 1",
        "none": "x ≤ 1",
    }[allowed]
    rule = {
        "blocked": "result ≡ false",
        "both": "x ≡ 1",
        "right": "result ≡ true",
        "wrong": "result ≡ false",
        "none": "x ≡ 2",
    }[allowed]
    return f"pub fn flag(x: u8) -> bool\nrequires {{ {condition} }}\nensures {{ {rule} }}\n{{ true }}".encode()


class ReviewTests(unittest.TestCase):
    def test_every_transition_among_four_output_sets_and_a_blocked_call(self):
        # These are sample formulas, not verified function implementations.
        table = {
            "right": set(),
            "wrong": {"excluded_results", "extra_results"},
            "none": {"excluded_results"},
            "both": {"extra_results"},
            "blocked": {"blocked_calls"},
        }
        for old, new in product(table, repeat=2):
            with self.subTest(base=old, head=new):
                result = review(program(old), program(new), REQUIREMENTS)
                left, right = table[old], table[new]
                expected = {
                    "persistent": left & right,
                    "introduced": right - left if old != "blocked" else set(),
                    "resolved": left - right if new != "blocked" else set(),
                    "masked": left - right if new == "blocked" else set(),
                    "newly_checked": right - left if old == "blocked" else set(),
                }
                for state, issues in expected.items():
                    counts = result["counts"][state]
                    self.assertEqual({k for k, n in counts.items() if n}, issues)
                    self.assertEqual(sum(counts.values()), len(issues))
                self.assertEqual(should_fail(result, "new"), bool(right - left))
                self.assertEqual(should_fail(result, "any"), bool(right))
                self.assertFalse(should_fail(result, "never"))
                self.assertEqual(
                    result["pairs_checked"]["shared"], 0 if "blocked" in (old, new) else 2
                )

    def test_unreported_examples_still_count_even_if_the_first_was_already_wrong(self):
        source = b"pub fn f(x: u8) -> u8\nensures { result < 3 }\n{ x }"
        record = json.dumps(
            {
                "format": "rattle-witness/v1",
                "function": "f",
                "outputs": [0, 1, 2, 3],
                "cases": [{"args": [0], "allowed": [0]}],
            }
        ).encode()
        result = review(source, source.replace(b"< 3", b"< 4"), record)
        self.assertEqual(result["counts"]["persistent"]["extra_results"], 2)
        self.assertEqual(len(result["findings"]["persistent"]["extra_results"]), 1)
        self.assertEqual(result["findings"]["introduced"]["extra_results"][0]["output"], 3)
        self.assertTrue(should_fail(result, "new"))
        self.assertIn("Showing 1 of 2", render_review(result, "markdown"))
        self.assertEqual(json.loads(render_review(result, "json")), result)

    def test_each_revision_uses_its_own_predicate(self):
        src = "pub fn flag(x: u8) -> bool\nrequires { specs.Ok x }\nensures { result ≡ true }\n{ true }".encode()
        spec = "abbrev pub Ok : ℕ → Type 0\nOk x = x ≤ 1\n".encode()
        tight = spec.replace(b"1", b"0")
        report = review(src, src, REQUIREMENTS, base_spec=spec, head_spec=tight)
        self.assertEqual(report["counts"]["introduced"]["blocked_calls"], 1)
        self.assertNotEqual(report["sha256"]["base_spec"], report["sha256"]["head_spec"])
        self.assertEqual(report["sha256"]["base"], report["sha256"]["head"])
        with self.assertRaisesRegex(ValueError, "unknown variable or predicate"):
            review(src, src, REQUIREMENTS, base_spec=spec)
