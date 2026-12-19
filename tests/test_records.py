from __future__ import annotations

import json
import unittest

from rattle_witness import records


def encoded(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class RecordLoadsTests(unittest.TestCase):
    def test_loads_returns_typed_immutable_record(self) -> None:
        record = records.loads(
            encoded(
                {
                    "format": "rattle-witness/v1",
                    "function": "max",
                    "outputs": [0, 1, 2, 3],
                    "cases": [
                        {"args": [1, 2], "allowed": [2], "observed": 2},
                        {"args": [2, 1], "allowed": None},
                    ],
                }
            )
        )
        self.assertIsInstance(record, records.Record)
        self.assertEqual(record.outputs, (0, 1, 2, 3))
        self.assertEqual(record.cases[0], records.Case((1, 2), frozenset({2}), 2))
        self.assertIsNone(record.cases[1].observed)
        self.assertEqual(record.cases[1].allowed, None)
        with self.assertRaises((AttributeError, TypeError)):
            record.cases[0].args = (1, 1)  # type: ignore[misc]

    def test_case_and_output_order_are_retained_by_loader(self) -> None:
        record = records.loads(
            encoded(
                {
                    "format": "rattle-witness/v1",
                    "function": "f",
                    "outputs": ["z", "a"],
                    "cases": [
                        {"args": ["b", 1], "allowed": ["z", "a"]},
                        {"args": ["a", 2], "allowed": ["a"]},
                    ],
                }
            )
        )
        self.assertEqual(record.outputs, ("z", "a"))
        self.assertEqual(record.cases[0].args, ("b", 1))

    def test_uniform_output_and_position_types_are_required(self) -> None:
        common = {
            "format": "rattle-witness/v1",
            "function": "f",
            "outputs": [0, 1],
            "cases": [{"args": [1, 2], "allowed": [0]}],
        }
        for mutate in (
            {"outputs": [0, "one"]},
            {
                "cases": [
                    {"args": [1, 2], "allowed": [0]},
                    {"args": [2], "allowed": [0]},
                ]
            },
            {
                "cases": [
                    {"args": [1, 2], "allowed": [0]},
                    {"args": [2, "two"], "allowed": [0]},
                ]
            },
        ):
            value = dict(common)
            value.update(mutate)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                records.loads(encoded(value))

    def test_rejects_duplicates_at_every_semantic_level(self) -> None:
        base = {
            "format": "rattle-witness/v1",
            "function": "f",
            "outputs": [0, 1],
            "cases": [{"args": [1], "allowed": [0]}],
        }
        for mutate in (
            {"outputs": [0, 0]},
            {"cases": [{"args": [1], "allowed": [0, 0]}]},
            {
                "cases": [
                    {"args": [1], "allowed": [0]},
                    {"args": [1], "allowed": [1]},
                ]
            },
        ):
            value = dict(base)
            value.update(mutate)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                records.loads(encoded(value))

        duplicate_key = (
            b'{"format":"rattle-witness/v1","function":"f",'
            b'"outputs":[0],"outputs":[0],"cases":[{"args":[],"allowed":[0]}]}'
        )
        with self.assertRaises(ValueError):
            records.loads(duplicate_key)

    def test_rejects_bad_fields_scalars_and_excluded_observations(self) -> None:
        base = {
            "format": "rattle-witness/v1",
            "function": "f",
            "outputs": [0, 1],
            "cases": [{"args": [1], "allowed": [0]}],
        }
        invalid_values = [
            {"extra": 1},
            {"format": "wrong"},
            {"function": ""},
            {"outputs": []},
            {"outputs": [True]},
            {"outputs": [None]},
            {"outputs": [[0]]},
            {"cases": []},
            {"cases": [{"args": [True], "allowed": [0]}]},
            {"cases": [{"args": [None], "allowed": [0]}]},
            {"cases": [{"args": [[1]], "allowed": [0]}]},
            {"cases": [{"args": [1], "allowed": []}]},
            {"cases": [{"args": [1], "allowed": [None]}]},
            {"cases": [{"args": [1], "allowed": None, "observed": 0}]},
            {"cases": [{"args": [1], "allowed": [0], "observed": None}]},
            {"cases": [{"args": [1], "allowed": [0], "observed": True}]},
            {"cases": [{"args": [1], "allowed": [0], "observed": 1.0}]},
        ]
        for mutate in invalid_values:
            value = dict(base)
            value.update(mutate)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                records.loads(encoded(value))

    def test_rejects_non_object_case_and_root(self) -> None:
        base = {
            "format": "rattle-witness/v1",
            "function": "f",
            "outputs": [0],
            "cases": [{"args": [], "allowed": [0]}],
        }
        for value in ([], "text", 1, None, {**base, "cases": [1]}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                records.loads(encoded(value))

    def test_rejects_invalid_encoding_and_file_bound(self) -> None:
        with self.assertRaises(ValueError):
            records.loads(b"\xff")
        with self.assertRaises(ValueError):
            records.loads(b"{} trailing")
        with self.assertRaises(ValueError):
            records.loads(b"{}" + b" " * records.MAX_FILE_BYTES)
        with self.assertRaises(ValueError):
            records.loads("{}")  # type: ignore[arg-type]

    def test_direct_validation_turns_unhashable_values_into_value_error(self) -> None:
        malformed = records.Record(
            records.FORMAT,
            "f",
            (0,),
            (records.Case(([1],), frozenset({0})),),  # type: ignore[arg-type]
        )
        with self.assertRaises(ValueError):
            records.validate(malformed)


if __name__ == "__main__":
    unittest.main()
