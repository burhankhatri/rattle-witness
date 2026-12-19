from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from rattle_witness import caller, records

ROOT = Path(__file__).resolve().parents[1]
BASE = records.loads((ROOT / "examples/max/base.json").read_bytes())


class CallerTests(unittest.TestCase):
    def test_literal_with_no_observation(self):
        record = replace(BASE, cases=(replace(BASE.cases[0], observed=None),))
        files = caller.render(record, (1, 2), crate="exact", target="client")
        src = files["src/main.rt"].decode()
        self.assertIn("ensures { result ≡ 2 }", src)
        self.assertIn("max(1, 2)", src)
        self.assertIn("known.max.ensures.value", files["proofs/Lib.antt"].decode())
        self.assertNotIn("specs.", src)

    def test_rejects_injection_in_names_and_unsupported_values(self):
        for name in ["std; use evil", "bad\nname", "a/b", "a.b", "main", "A", "../outside", "type"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                caller.render(replace(BASE, function=name), (1, 2), crate="exact", target="client")
            with self.assertRaises(ValueError):
                caller.render(BASE, (1, 2), crate=name, target="client")
        for args in [(True, 2), (-1, 2), (0, 256), (1,), (), (1, 2, 3, 4)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                caller.render(BASE, args, crate="exact", target="client")

    def test_rejects_non_unique_or_excluded_or_contradictory_claim(self):
        for permitted, observed in ((None, None), (frozenset({2, 255}), 2), (frozenset({2}), 3)):
            row = records.Case((1, 2), permitted, observed)
            with self.assertRaises(ValueError):
                caller.render(replace(BASE, cases=(row,)), (1, 2), crate="exact", target="client")

    def test_decoy_caller_fails_exact_check_and_generation_never_overwrites(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "caller"

            def run(check):
                caller.generate(BASE, (1, 2), crate="exact", directory=path, check=check)

            run(False)
            run(True)
            with self.assertRaises(FileExistsError):
                run(False)
            source = path / "src/main.rt"
            source.write_bytes(source.read_bytes().replace(b"max(1, 2)", b"2"))
            with self.assertRaisesRegex(ValueError, "differs"):
                run(True)
