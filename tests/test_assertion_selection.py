"""Regression tests for literal assertion selection boundaries."""

from __future__ import annotations

import json
import unittest

from rattle_witness.assertions import from_tests


class AssertionSelectionPrecisionTests(unittest.TestCase):
    def test_multiline_assert_eq_keeps_trailing_and_optional_commas(self) -> None:
        source = b"""\
#[test]
fn examples() {
    assert_eq!(
        f(1),
        2,
    );
    assert_eq!(
        f(2),
        3
    );
}
"""

        requirements, lines = from_tests(source, "f")

        self.assertEqual(
            json.loads(requirements),
            {
                "format": "rattle-witness/v1",
                "function": "f",
                "outputs": [2, 3],
                "cases": [
                    {"args": [1], "allowed": [2]},
                    {"args": [2], "allowed": [3]},
                ],
            },
        )
        self.assertEqual(lines, {(1,): 3, (2,): 7})

    def test_multiline_assert_keeps_trailing_and_optional_commas(self) -> None:
        source = b"""\
#[test]
fn examples() {
    assert!(
        flag(1),
    );
    assert!(
        !flag(2)
    );
}
"""

        requirements, lines = from_tests(source, "flag")

        self.assertEqual(
            json.loads(requirements),
            {
                "format": "rattle-witness/v1",
                "function": "flag",
                "outputs": ["false", "true"],
                "cases": [
                    {"args": [1], "allowed": ["true"]},
                    {"args": [2], "allowed": ["false"]},
                ],
            },
        )
        self.assertEqual(lines, {(1,): 3, (2,): 6})

    def test_multiline_assertion_is_not_dropped_when_mixed_with_single_line(self) -> None:
        source = b"""\
#[test]
fn examples() {
    assert_eq!(f(1), 1);
    assert_eq!(
        f(2),
        0,
    );
}
"""

        requirements, lines = from_tests(source, "f")

        self.assertEqual(
            json.loads(requirements)["cases"],
            [
                {"args": [1], "allowed": [1]},
                {"args": [2], "allowed": [0]},
            ],
        )
        self.assertEqual(lines, {(1,): 3, (2,): 4})

    def test_comments_are_ignored_around_genuine_assertions(self) -> None:
        source = b"""\
#[test]
fn examples() {
    // assert_eq!(f(2), 20);
    assert_eq!(f(1), 1); // assert_eq!(f(2), 20);
}
"""

        requirements, lines = from_tests(source, "f")

        self.assertEqual(json.loads(requirements)["cases"], [{"args": [1], "allowed": [1]}])
        self.assertEqual(lines, {(1,): 4})

    def test_string_only_fake_assertions_are_not_selected(self) -> None:
        source = b"""\
#[test]
fn examples() {
    let raw = r#"
    assert_eq!(f(9), 9);
"#;
    let ordinary = "assert_eq!(f(8), 8);";
}
"""

        with self.assertRaises(ValueError):
            from_tests(source, "f")

    def test_mixed_genuine_and_string_fake_assertions_keep_only_genuine(self) -> None:
        source = b"""\
#[test]
fn examples() {
    let raw = r#"
    assert_eq!(f(9), 9);
"#;
    let ordinary = "assert_eq!(f(8), 8);";
    assert_eq!(f(1), 1);
}
"""

        requirements, lines = from_tests(source, "f")

        self.assertEqual(json.loads(requirements)["cases"], [{"args": [1], "allowed": [1]}])
        self.assertEqual(lines, {(1,): 7})

    def test_nested_conditional_assertion_is_rejected(self) -> None:
        source = b"""\
#[test]
fn examples() {
    if enabled {
        assert_eq!(f(1), 1);
    }
}
"""

        with self.assertRaises(ValueError):
            from_tests(source, "f")

    def test_computed_or_unknown_assertion_expressions_are_rejected(self) -> None:
        snippets = (
            b"""\
#[test]
fn examples() {
    assert_eq!(f(1 + 1), 2);
}
""",
            b"""\
#[test]
fn examples() {
    assert_eq!(f(value), 2);
}
""",
            b"""\
#[test]
fn examples() {
    assert_eq!(f(1), expected);
}
""",
        )

        for source in snippets:
            with self.subTest(source=source), self.assertRaises(ValueError):
                from_tests(source, "f")


if __name__ == "__main__":
    unittest.main()
