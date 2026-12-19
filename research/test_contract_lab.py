"""Independent standard-library tests for :mod:`contract_lab`."""

from __future__ import annotations

import itertools
import unittest

from contract_lab import Model, Result, compare, model_results, word


class ContractLabTests(unittest.TestCase):
    def test_all_seven_controls_match_semantic_expectations(self) -> None:
        cases = model_results()
        self.assertEqual(
            set(cases),
            {
                "max_weakened",
                "max_alternate_body",
                "b64_equivalent",
                "b64_weakened",
                "b64_body_only",
                "b64_joint_change",
                "b64_restricted_input",
            },
        )

        expected = {
            "max_weakened": dict(
                input_count=256 * 256,
                output_count=256,
                shared_inputs=256 * 256,
                lost_inputs=0,
                gained_inputs=0,
                newly_forbidden_pairs=0,
                different_results_on_shared_inputs=0,
                base_body_violations=0,
                head_body_violations=0,
                first_lost_input=None,
            ),
            "max_alternate_body": dict(
                shared_inputs=256 * 256,
                newly_forbidden_pairs=0,
                base_body_violations=0,
                head_body_violations=0,
            ),
            "b64_equivalent": dict(
                input_count=256,
                shared_inputs=256,
                lost_inputs=0,
                gained_inputs=0,
                newly_allowed_pairs=0,
                newly_forbidden_pairs=0,
                different_results_on_shared_inputs=0,
                base_body_violations=0,
                head_body_violations=0,
                example_new_pair=None,
            ),
            "b64_weakened": dict(
                shared_inputs=256,
                lost_inputs=0,
                gained_inputs=0,
                newly_forbidden_pairs=0,
                different_results_on_shared_inputs=0,
                base_body_violations=0,
                head_body_violations=0,
                example_new_pair=(251, "/w=="),
            ),
            "b64_body_only": dict(
                shared_inputs=256,
                lost_inputs=0,
                gained_inputs=0,
                newly_allowed_pairs=0,
                newly_forbidden_pairs=0,
                base_body_violations=0,
                head_body_violations=8,
                example_new_pair=None,
            ),
            "b64_joint_change": dict(
                shared_inputs=256,
                lost_inputs=0,
                gained_inputs=0,
                different_results_on_shared_inputs=8,
                base_body_violations=0,
                head_body_violations=0,
                example_new_pair=(4, "CA=="),
            ),
            "b64_restricted_input": dict(
                input_count=256,
                output_count=256,
                shared_inputs=128,
                lost_inputs=128,
                gained_inputs=0,
                newly_allowed_pairs=0,
                newly_forbidden_pairs=0,
                different_results_on_shared_inputs=0,
                base_body_violations=0,
                head_body_violations=0,
                first_lost_input=128,
                example_new_pair=None,
            ),
        }
        for name, fields in expected.items():
            result = cases[name]
            for field, value in fields.items():
                with self.subTest(case=name, field=field):
                    self.assertEqual(getattr(result, field), value)

    def test_closed_form_counts_match_reported_counts(self) -> None:
        cases = model_results()
        n = 256

        # For an ordered pair, the weakened maximum allows n-1-max(x, y)
        # additional values.  Grouping by max gives sum(k**2), k=1..n-1.
        weakened_max_pairs = (n - 1) * n * (2 * n - 1) // 6
        self.assertEqual(cases["max_weakened"].newly_allowed_pairs, weakened_max_pairs)
        self.assertEqual(cases["max_weakened"].newly_allowed_pairs, 5_559_680)

        # The alternate body (255) agrees with max exactly on pairs whose
        # maximum is 255: n**2 - (2*n - 1) = (n - 1)**2 differing results.
        self.assertEqual(
            cases["max_alternate_body"].different_results_on_shared_inputs,
            (n - 1) ** 2,
        )
        self.assertEqual(
            cases["b64_weakened"].newly_allowed_pairs,
            n * (n - 1),
        )

        # Swapping B and C changes the first alphabet symbol for exactly the
        # eight one-byte values 0x04..0x0b.
        swapped_values = 2 * 4
        self.assertEqual(cases["b64_body_only"].different_results_on_shared_inputs,
                         swapped_values)
        self.assertEqual(cases["b64_body_only"].head_body_violations, swapped_values)
        self.assertEqual(cases["b64_joint_change"].newly_allowed_pairs, swapped_values)
        self.assertEqual(cases["b64_joint_change"].newly_forbidden_pairs, swapped_values)
        self.assertEqual(cases["b64_joint_change"].different_results_on_shared_inputs,
                         swapped_values)
        self.assertEqual(cases["b64_restricted_input"].lost_inputs, n // 2)

    def test_one_byte_domain_is_canonical_and_complete(self) -> None:
        words = tuple(word(value) for value in range(256))
        self.assertEqual(len(words), 256)
        self.assertEqual(len(set(words)), 256)
        self.assertTrue(all(text[2:] == "==" for text in words))
        self.assertEqual(words[0x04], "BA==")
        self.assertEqual(words[0x08], "CA==")
        self.assertEqual(words[0xFB], "+w==")
        self.assertEqual(words[0xFF], "/w==")

    def test_compare_rejects_invalid_universe_inputs_and_allowed_sets(self) -> None:
        valid = Model(lambda _: frozenset({"a"}), lambda _: "a")

        for outputs in [(), ("a", "a"), ("a", None)]:
            with self.subTest(outputs=outputs):
                with self.assertRaises(ValueError):
                    compare([0], outputs, valid, valid)

        for inputs in [[], [None], [0, 0]]:
            with self.subTest(inputs=inputs):
                with self.assertRaises(ValueError):
                    compare(inputs, ("a",), valid, valid)

        invalid_models = [
            Model(lambda _: frozenset(), lambda _: "a"),
            Model(lambda _: {"a"}, lambda _: "a"),
            Model(lambda _: frozenset({"b"}), lambda _: "a"),
        ]
        for invalid in invalid_models:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    compare([0], ("a",), invalid, valid)

    def test_compare_counts_lost_gained_preconditions_and_body_violations(self) -> None:
        inputs = (0, 1, 2)
        outputs = ("a", "b")
        base_allowed = {0: frozenset({"a"}), 1: None, 2: frozenset({"a"})}
        head_allowed = {0: None, 1: frozenset({"b"}), 2: frozenset({"a"})}
        base = Model(base_allowed.__getitem__, lambda x: "b" if x == 0 else "a")
        head = Model(head_allowed.__getitem__, lambda x: "a")

        result = compare(inputs, outputs, base, head)
        self.assertEqual(result.shared_inputs, 1)
        self.assertEqual(result.lost_inputs, 1)
        self.assertEqual(result.gained_inputs, 1)
        self.assertEqual(result.first_lost_input, 0)
        self.assertEqual(result.base_body_violations, 1)
        self.assertEqual(result.head_body_violations, 1)
        self.assertEqual(result.different_results_on_shared_inputs, 0)

    def test_compare_rejects_bogus_requested_witnesses(self) -> None:
        base = Model(lambda _: frozenset({"a"}), lambda _: "a")
        head = Model(lambda _: frozenset({"a", "b"}), lambda _: "a")

        self.assertEqual(
            compare([0], ("a", "b"), base, head, example=(0, "b")).example_new_pair,
            (0, "b"),
        )
        for bogus in [(0, "a"), (1, "b"), (0, "c")]:
            with self.subTest(bogus=bogus):
                with self.assertRaises(ValueError):
                    compare([0], ("a", "b"), base, head, example=bogus)

    def test_compare_matches_independent_enumeration_exhaustively(self) -> None:
        inputs = (0, 1, 2)
        outputs = ("a", "b")
        allowed_options = (
            None,
            frozenset({"a"}),
            frozenset({"b"}),
            frozenset({"a", "b"}),
        )
        specs = tuple(
            itertools.product(allowed_options, outputs)
            for _ in inputs
        )

        def make_model(spec: tuple[tuple[frozenset[str] | None, str], ...]) -> Model:
            by_input = dict(zip(inputs, spec))
            return Model(
                lambda x, table=by_input: table[x][0],
                lambda x, table=by_input: table[x][1],
            )

        def direct(base: Model, head: Model) -> Result:
            base_callable = {
                x for x in inputs if base.allowed(x) is not None
            }
            head_callable = {
                x for x in inputs if head.allowed(x) is not None
            }
            shared = base_callable & head_callable
            base_pairs = {
                (x, y)
                for x in inputs
                if x in shared and base.allowed(x) is not None
                for y in base.allowed(x)
            }
            head_pairs = {
                (x, y)
                for x in inputs
                if x in shared and head.allowed(x) is not None
                for y in head.allowed(x)
            }
            witness = next(
                (
                    (x, y)
                    for x in inputs
                    if x in shared
                    for y in outputs
                    if (x, y) in head_pairs - base_pairs
                ),
                None,
            )
            first_lost = next(
                (x for x in inputs if x in base_callable - head_callable),
                None,
            )
            return Result(
                len(inputs),
                len(outputs),
                len(shared),
                len(base_callable - head_callable),
                len(head_callable - base_callable),
                len(head_pairs - base_pairs),
                len(base_pairs - head_pairs),
                sum(base.body(x) != head.body(x) for x in shared),
                sum(base.body(x) not in base.allowed(x) for x in base_callable),
                sum(head.body(x) not in head.allowed(x) for x in head_callable),
                first_lost,
                witness,
            )

        model_specs = tuple(itertools.product(*specs))
        self.assertEqual(len(model_specs), 8**3)
        checked = 0
        for base_spec in model_specs:
            base = make_model(base_spec)
            if not any(allowed is not None for allowed, _ in base_spec):
                continue
            for head_spec in model_specs:
                head = make_model(head_spec)
                actual = compare(inputs, outputs, base, head)
                expected = direct(base, head)
                if actual != expected:
                    self.fail(
                        "direct enumeration mismatch for "
                        f"base={base_spec!r}, head={head_spec!r}: "
                        f"actual={actual!r}, expected={expected!r}"
                    )
                checked += 1
        # Eight baseline models have no callable precondition (one body choice
        # per input), so compare intentionally rejects those and they are not
        # part of the valid exhaustive comparison set.
        self.assertEqual(checked, (8**3 - 8) * 8**3)


if __name__ == "__main__":
    unittest.main()
