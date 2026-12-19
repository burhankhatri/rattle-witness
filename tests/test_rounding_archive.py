"""Check archived rounding evidence without extracting or executing it."""

from __future__ import annotations

import hashlib
import json
import unittest
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

from native.rounding import kernel
from native.rounding.sweep import FUNCTIONS, LIMIT, ROW

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/rounding/50545514213.zip"
KERNEL = ROOT / "native/rounding/kernel.py"
ARCHIVE_SHA = "a624bf793321218bdfd7dc4e4e3ca64c919c743860d835999ca09e88bba52c7d"
KERNEL_SHA = "0ca46da0dc5cfc2a187a2e78f5f13361ef1bc8c55ca1348c22e5c84474aa0db2"
REVISION = "8848ef59dcb02ea04e4e2f64e2b7c172910a0c96"
PINS = {
    "BUILD.bazel": "84289314f6fed783f965b8f7dedf18dcebc35fbbcf7ef340367ae7d233efdafe",
    "proofs/Lib.antt": "2424b0c1ff7beb7598c10cd1ad5c12ba502e3e56764f34bdae0fcb9377bf81a4",
    "specs/Lib.antt": "c2f2b401c63006b7d85cb49b43cad5e95cd48376e780c0fb3005d8bddfbbcd27",
    "src/lib.rt": "9458b4153185891de2416121d2f27c76ae45a47d6a07695ebbaab151aa1ee6e2",
}


def read_archive() -> dict[str, bytes]:
    actual = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    if actual != ARCHIVE_SHA:
        raise AssertionError(f"{ARCHIVE.name}: unexpected archive digest {actual}")
    with ZipFile(ARCHIVE) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def rounded(value: int, divisor: int, *, tie_to_odd: bool) -> int:
    exact = round(Fraction(value, divisor))
    if tie_to_odd and value % divisor == divisor // 2:
        return (2 * value // divisor) - exact
    return exact


def stream_sha256(*, tie_to_odd: bool) -> str:
    digest = hashlib.sha256()
    for value in range(LIMIT + 1):
        digest.update(
            ROW.pack(
                value,
                *(rounded(value, divisor, tie_to_odd=tie_to_odd) for divisor in FUNCTIONS.values()),
            )
        )
    return digest.hexdigest()


class RoundingArchiveTests(unittest.TestCase):
    def test_rounding_archive_is_pinned_and_matches_exact_streams(self) -> None:
        self.assertEqual(kernel.REV, REVISION)
        self.assertEqual(kernel.PINS, PINS)
        self.assertEqual(hashlib.sha256(KERNEL.read_bytes()).hexdigest(), KERNEL_SHA)

        members = read_archive()
        manifest = json.loads(members["sources.json"])
        self.assertEqual(manifest, {"files": PINS, "revision": REVISION})
        self.assertEqual(members["generator.sha256"], f"{KERNEL_SHA}  -\n".encode("ascii"))
        self.assertEqual(
            members["original/source.sha256"], f"{PINS['src/lib.rt']}  -\n".encode("ascii")
        )

        for variant in ("original", "odd", "even_rule"):
            with self.subTest(variant=variant):
                self.assertIn(b"Build completed successfully", members[f"{variant}/build.log"])
                self.assertIn(f"{variant}/binary.sha256", members)

                report = json.loads(members[f"{variant}/sweep.json"])
                tie_to_odd = variant == "odd"
                self.assertEqual(report["inputs_per_function"], LIMIT + 1)
                self.assertEqual(report["stream_sha256"], stream_sha256(tie_to_odd=tie_to_odd))
                counts = {
                    name: item["count"]
                    for name, item in report["disagreements_with_ties_to_even"].items()
                }
                expected = 1500 if variant == "odd" else 0
                self.assertEqual(counts["label_tenths"], expected)
                expected = 300 if variant == "odd" else 0
                self.assertEqual(counts["bar_width"], expected)

        negative = members["odd_with_rule/build.log"].decode("utf-8")
        self.assertIn("goal returns-clause-unnamed-2, line 34", negative)
        self.assertIn("`known.args.s` = `3`", negative)
        self.assertIn("goal returns-clause-unnamed-2, line 46", negative)
        self.assertIn("`known.args.s` = `15`", negative)
        self.assertEqual(
            members["odd_with_rule/result.txt"],
            b"Rejected the alternative at its return obligation.\n",
        )
        self.assertNotIn("odd_with_rule/binary.sha256", members)


if __name__ == "__main__":
    unittest.main()
