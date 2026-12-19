"""Cross-check paired observations and the two independent alphabet vectors."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reproduce
import swap_lab

HERE = Path(__file__).resolve().parent


class ReproductionTests(unittest.TestCase):
    def test_each_direction_has_full_alphabet_coverage(self):
        # Pack groups of four sequential six-bit digits without a Base64 codec.
        raw = b"".join(
            sum((start + k) << (18 - k * 6) for k in range(4)).to_bytes(3, "big")
            for start in range(0, 64, 4)
        )
        rows = [json.loads(s) for s in (HERE / "base64-22.jsonl").read_bytes().splitlines()]
        enc, dec = rows[-2:]
        self.assertEqual((enc["op"], enc["input_hex"], enc["stdout_hex"]),
                         ("encode", raw.hex(), swap_lab.ALPHABET.hex()))
        self.assertEqual((dec["op"], dec["input_hex"], dec["stdout_hex"]),
                         ("decode", swap_lab.ALPHABET.hex(), raw.hex()))
        for row in (enc, dec):
            self.assertEqual(swap_lab._suite_counts([row])["missed"], 0)

    def test_report_mismatch_fails_without_updating_snapshot(self):
        with tempfile.TemporaryDirectory() as root, contextlib.redirect_stdout(io.StringIO()):
            tmp = Path(root)
            (tmp / "expected").mkdir()
            (tmp / "base64-22.jsonl").write_bytes((HERE / "base64-22.jsonl").read_bytes())
            for name in ("contracts.json", "swaps.json"):
                (tmp / "expected" / name).write_bytes((HERE / "expected" / name).read_bytes())
            with patch.object(reproduce, "HERE", tmp):
                self.assertEqual(reproduce.main(), 0)
                target = tmp / "expected" / "contracts.json"
                target.write_text("{}\n", encoding="utf-8")
                self.assertEqual(reproduce.main(), 1)
                self.assertEqual(target.read_text(encoding="utf-8"), "{}\n")


if __name__ == "__main__":
    unittest.main()
