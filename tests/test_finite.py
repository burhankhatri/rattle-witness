from __future__ import annotations

import itertools
import json
import unittest

from rattle_witness import finite, records


def make_record(
    args: tuple[tuple[records.Scalar, ...], ...],
    allowed: tuple[frozenset[records.Scalar] | None, ...],
    observed: tuple[records.Scalar | None, ...],
    *,
    outputs: tuple[records.Scalar, ...] = ("a", "b"),
    function: str = "f",
) -> records.Record:
    return records.Record(
        records.FORMAT,
        function,
        outputs,
        tuple(
            records.Case(call, permitted, result)
            for call, permitted, result in zip(args, allowed, observed)
        ),
    )


def loaded(value: object) -> records.Record:
    return records.loads(json.dumps(value, separators=(",", ":")).encode())


class CompareTests(unittest.TestCase):
    def test_report_counts_independent_relations_and_body_violations(self) -> None:
        base = loaded(
            {
                "format": "rattle-witness/v1",
                "function": "max",
                "outputs": ["a", "b", "c"],
                "cases": [
                    {"args": [0], "allowed": ["a"], "observed": "b"},
                    {"args": [1], "allowed": None},
                    {"args": [2], "allowed": ["a", "b"], "observed": "a"},
                    {"args": [3], "allowed": ["a"], "observed": "a"},
                ],
            }
        )
        # Deliberately reorder both arrays.  This must not alter the report or
        # its first canonical witnesses.
        head = loaded(
            {
                "format": "rattle-witness/v1",
                "function": "max",
                "outputs": ["c", "b", "a"],
                "cases": [
                    {"args": [3], "allowed": ["a", "b"], "observed": "b"},
                    {"args": [2], "allowed": None},
                    {"args": [1], "allowed": ["a", "c"], "observed": "c"},
                    {"args": [0], "allowed": ["a"], "observed": "a"},
                ],
            }
        )
        report = finite.compare(base, head)
        self.assertEqual(report["format"], finite.REPORT_FORMAT)
        self.assertEqual(report["function"], "max")
        self.assertEqual(report["case_count"], 4)
        self.assertEqual(report["output_count"], 3)
        self.assertEqual(
            report["counts"],
            {
                "lost_calls": 1,
                "gained_calls": 1,
                "newly_allowed": 1,
                "newly_forbidden": 0,
                "changed_results": 2,
                "base_violations": 1,
                "head_violations": 0,
                "baseline_callable": 3,
                "head_callable": 3,
                "shared_calls": 2,
            },
        )
        self.assertEqual(
            report["examples"],
            {
                "lost_calls": {"args": [2]},
                "gained_calls": {"args": [1]},
                "newly_allowed": {"args": [3], "output": "b"},
                "changed_results": {"args": [0], "base": "b", "head": "a"},
                "base_violations": {"args": [0], "allowed": ["a"], "observed": "b"},
                "newly_forbidden": None,
                "head_violations": None,
            },
        )
        self.assertEqual(
            report["observations"],
            {
                "base": {"present": 3, "missing": 0},
                "head": {"present": 3, "missing": 0},
                "comparable": 2,
                "incomparable": 0,
            },
        )

    def test_missing_observations_are_explicit_and_not_changes_or_violations(self) -> None:
        args = ((0,), (1,), (2,))
        base = make_record(
            args,
            (frozenset({"a"}), frozenset({"a"}), None),
            (None, "a", None),
        )
        head = make_record(
            args,
            (frozenset({"a"}), frozenset({"a"}), frozenset({"a"})),
            ("b", None, None),
        )
        report = finite.compare(base, head)
        self.assertEqual(
            report["counts"],
            {
                "lost_calls": 0,
                "gained_calls": 1,
                "newly_allowed": 0,
                "newly_forbidden": 0,
                "changed_results": 0,
                "base_violations": 0,
                "head_violations": 1,
                "baseline_callable": 2,
                "head_callable": 3,
                "shared_calls": 2,
            },
        )
        self.assertEqual(
            report["observations"],
            {
                "base": {"present": 1, "missing": 1},
                "head": {"present": 1, "missing": 2},
                "comparable": 0,
                "incomparable": 2,
            },
        )
        self.assertEqual(report["missing_observations"], "count")
        with self.assertRaises(ValueError):
            finite.compare(base, head, missing_observations="error")
        with self.assertRaises(ValueError):
            finite.compare(base, head, missing_observations="typo")

    def test_first_witnesses_are_stable_under_case_and_output_reordering(self) -> None:
        args = ((2,), (1,), (0,))
        base = make_record(
            args,
            (frozenset({"b"}), frozenset({"a"}), frozenset({"a"})),
            ("b", "a", "a"),
        )
        head = make_record(
            tuple(reversed(args)),
            (frozenset({"a", "b"}), frozenset({"b"}), frozenset({"a"})),
            ("b", "b", "a"),
        )
        reordered_base = make_record(
            tuple(reversed(args)),
            (frozenset({"a"}), frozenset({"a"}), frozenset({"b"})),
            ("a", "a", "b"),
        )
        reordered_head = make_record(
            args,
            (frozenset({"a"}), frozenset({"b"}), frozenset({"a", "b"})),
            ("a", "b", "b"),
        )
        self.assertEqual(finite.compare(base, head), finite.compare(reordered_base, reordered_head))

    def test_rejects_unmatched_function_or_universe_and_no_baseline_call(self) -> None:
        args = ((0,),)
        base = make_record(args, (frozenset({"a"}),), ("a",))
        for head in (
            make_record(args, (frozenset({"a"}),), ("a",), function="other"),
            make_record(args, (frozenset({"a"}),), ("a",), outputs=("a", "c")),
            make_record(((1,),), (frozenset({"a"}),), ("a",)),
        ):
            with self.subTest(head=head), self.assertRaises(ValueError):
                finite.compare(base, head)
        no_base = make_record(((0,),), (None,), (None,))
        with self.assertRaises(ValueError):
            finite.compare(no_base, base)

    def test_observations_on_excluded_cases_are_rejected_by_compare_validation(self) -> None:
        malformed = make_record(((0,),), (None,), ("a",))
        valid = make_record(((0,),), (frozenset({"a"}),), ("a",))
        with self.assertRaises(ValueError):
            finite.compare(malformed, valid)

    def test_small_exhaustive_independent_relation_cross_check(self) -> None:
        inputs = ((0,), (1,), (2,))
        outputs = ("a", "b")
        allowed_options: tuple[frozenset[str] | None, ...] = (
            None,
            frozenset({"a"}),
            frozenset({"b"}),
            frozenset({"a", "b"}),
        )

        specs = tuple(itertools.product(allowed_options, repeat=len(inputs)))
        checked = 0
        for left_spec in specs:
            # Skip a baseline whose precondition excludes every input.
            if not any(value is not None for value in left_spec):
                continue
            for right_spec in specs:
                left = make_record(
                    inputs,
                    left_spec,
                    tuple(
                        result if allowed is not None else None
                        for allowed, result in zip(
                            left_spec,
                            ("a", "b", "a"),
                        )
                    ),
                    outputs=outputs,
                )
                right = make_record(
                    inputs,
                    right_spec,
                    tuple(
                        result if allowed is not None else None
                        for allowed, result in zip(
                            right_spec,
                            ("b", "a", "b"),
                        )
                    ),
                    outputs=outputs,
                )
                report = finite.compare(left, right)

                left_callable = {x for x, allowed in zip(inputs, left_spec) if allowed is not None}
                right_callable = {
                    x for x, allowed in zip(inputs, right_spec) if allowed is not None
                }
                shared = left_callable & right_callable
                expected = {
                    "lost_calls": len(left_callable - right_callable),
                    "gained_calls": len(right_callable - left_callable),
                    "newly_allowed": sum(
                        len(right_spec[index] - left_spec[index])
                        for index, x in enumerate(inputs)
                        if x in shared
                    ),
                    "newly_forbidden": sum(
                        len(left_spec[index] - right_spec[index])
                        for index, x in enumerate(inputs)
                        if x in shared
                    ),
                    "changed_results": len(shared),
                    "base_violations": sum(
                        allowed is not None and result not in allowed
                        for allowed, result in zip(left_spec, ("a", "b", "a"))
                    ),
                    "head_violations": sum(
                        allowed is not None and result not in allowed
                        for allowed, result in zip(right_spec, ("b", "a", "b"))
                    ),
                }
                counts = report["counts"]
                self.assertIsInstance(counts, dict)
                for name, value in expected.items():
                    with self.subTest(left=left_spec, right=right_spec, name=name):
                        self.assertEqual(counts[name], value)
                checked += 1
        self.assertEqual(checked, (4**3 - 1) * 4**3)


if __name__ == "__main__":
    unittest.main()
