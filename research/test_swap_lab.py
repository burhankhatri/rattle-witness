"""Tests for the synthetic Base64 alphabet-transposition experiment."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import swap_lab


HERE = Path(__file__).resolve().parent
CORPUS = HERE / "base64-22.jsonl"


class SwapLabTests(unittest.TestCase):
    def test_canonical_decode_accepts_and_rejects_padding(self) -> None:
        self.assertEqual(swap_lab.decode_strict(b"Zg=="), b"f")
        self.assertEqual(swap_lab.decode_strict(b"Zm8="), b"fo")
        self.assertEqual(swap_lab.decode_strict(b"Zm9v"), b"foo")

        # Nonzero pad bits, missing padding, and padding in the wrong place
        # must all fail strict canonical round-trip validation.
        for encoded in (b"Zh==", b"Zg", b"Z=g=", b"Zg=\n"):
            with self.subTest(encoded=encoded):
                with self.assertRaises(ValueError):
                    swap_lab.decode_strict(encoded)

    def test_mutated_corpus_is_rejected_by_digest(self) -> None:
        mutated = CORPUS.read_bytes().replace(b'"enc-empty"', b'"enc-mutated"', 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "base64-22.jsonl"
            path.write_bytes(mutated)
            with self.assertRaisesRegex(ValueError, "SHA-256 digest"):
                swap_lab.run(path)

    def test_malformed_corpus_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "base64-22.jsonl"
            path.write_bytes(b"not-json\n" * (swap_lab.EXPECTED_CASES - 1))
            with self.assertRaisesRegex(ValueError, "22 JSONL records"):
                swap_lab.run(path)

    def test_experiment_findings(self) -> None:
        result = swap_lab.run(CORPUS)

        self.assertEqual(result["experiment"], "synthetic Python only")
        self.assertEqual(result["input"]["first_20_cases"], 20)
        self.assertEqual(result["input"]["full_22_cases"], 22)
        self.assertEqual(
            result["input"]["first_20_sha256"], swap_lab.EXPECTED_FIRST_20_SHA256
        )
        self.assertEqual(
            result["input"]["full_22_sha256"], swap_lab.EXPECTED_FULL_SHA256
        )
        self.assertEqual(result["baseline"], {"alphabet": "standard", "cases": 22, "passed": True})
        self.assertEqual(result["total_pairs"], 2016)
        self.assertEqual(
            result["suites"]["original_20"],
            {"cases": 20, "detected": 586, "missed": 1430},
        )
        self.assertEqual(
            result["suites"]["expanded_22"],
            {"cases": 22, "detected": 2016, "missed": 0},
        )
        self.assertEqual(result["bc_swap"]["pair"], "B/C")
        self.assertTrue(result["bc_swap"]["passes_original"])
        self.assertEqual(
            result["bc_swap"]["one_byte"],
            {"input_hex": "04", "standard": "BA==", "swapped": "CA=="},
        )
        self.assertEqual(
            result["round_trips"],
            {
                "total": 256,
                "standard_self": 256,
                "swapped_self": 256,
                "standard_encode_swapped_decode": 248,
                "swapped_encode_standard_decode": 248,
            },
        )

    def test_cli_emits_one_sorted_json_object(self) -> None:
        completed = subprocess.run(
            [sys.executable, "swap_lab.py"],
            cwd=HERE,
            check=True,
            capture_output=True,
            text=True,
        )
        output = completed.stdout
        self.assertTrue(output.endswith("\n"))
        payload = output[:-1]
        self.assertEqual(payload, json.dumps(json.loads(payload), sort_keys=True, separators=(",", ":")))
        self.assertEqual(completed.stderr, "")


if __name__ == "__main__":
    unittest.main()
