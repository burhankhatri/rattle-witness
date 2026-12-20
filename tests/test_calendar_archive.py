"""Check archived calendar evidence without extracting or executing it."""

from __future__ import annotations

import csv
import hashlib
import json
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence/calendar"
FIXTURE = ROOT / "examples/calendar/january-february.json"
ARCHIVE = DATA / "50543453163.zip"
EARLIER = DATA / "50543054433.zip"
ARCHIVE_SHA = "8b7a47524d0953b575c6ebb6a5cd5c0c8b93345ce3c3168ffc65e8f80ec522ef"
EARLIER_SHA = "ca389fd675f81504e790787b2bfdc81b6c0797dc63fc4d71f5c8860598a25251"
RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56\n"
COMPILER = "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  -\n"
INPUT_SHA = "bd36e71f934370f56dba1a6af1220b42cd947d050b2ffa458de27f541e557b6c"
ORIGINAL_SOURCES = (
    "2f2fcb2ff4c084d292f3e86316cf5e2331fe88f7b43464cb9628a95a11aa280f  civil_time/src/lib.rt\n"
    "ccc9e8a933dfe8daaa25d6686f1cf7c9dd84ada645a3632150fc63b3c3eabf49  probe/src/main.rt\n"
    "e5ea1b44f35c0c9c08874858f19fe1c8dc25dddaa26c51a6a818597e9405af6d  checked/src/lib.rt\n"
    "52fb2f7a10a4cce3c4bdc3eff7664a83f6444365fc597bd29c9ed524b97e7597  stream/src/main.rs\n"
)
REPAIRED_SOURCES = (
    "939b28ac669ed6937bc3fba2a6085d971a8f2d61d4b879167b6a351ced53e011  civil_time/src/lib.rt\n"
    "95cc00de36e45f90b273e3c035a68d6b1f896f698b47e864d90a03bb70f6df3d  probe/src/main.rt\n"
    "e5ea1b44f35c0c9c08874858f19fe1c8dc25dddaa26c51a6a818597e9405af6d  checked/src/lib.rt\n"
    "52fb2f7a10a4cce3c4bdc3eff7664a83f6444365fc597bd29c9ed524b97e7597  stream/src/main.rs\n"
)
FIVE_PROBE_SOURCES = ORIGINAL_SOURCES.splitlines(keepends=True)[:2]
FIVE_PROBE_REPAIRED_SOURCES = (
    "939b28ac669ed6937bc3fba2a6085d971a8f2d61d4b879167b6a351ced53e011  civil_time/src/lib.rt\n"
    "95cc00de36e45f90b273e3c035a68d6b1f896f698b47e864d90a03bb70f6df3d  probe/src/main.rt\n"
)


def read_archive(path: Path, digest: str) -> dict[str, bytes]:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise AssertionError(f"{path.name}: unexpected archive digest {actual}")
    with ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


class CalendarArchiveTests(unittest.TestCase):
    def test_full_sweep_archive(self) -> None:
        members = read_archive(ARCHIVE, ARCHIVE_SHA)
        self.assertEqual(members["rattle.txt"].decode(), RATTLE)
        self.assertEqual(members["compiler.sha256"].decode(), COMPILER)
        self.assertEqual(members["original/sources.sha256"].decode(), ORIGINAL_SOURCES)
        self.assertEqual(members["repaired/sources.sha256"].decode(), REPAIRED_SOURCES)
        self.assertEqual(
            members["SHA256SUMS"], (ROOT / "third_party/rattle-seeds/SHA256SUMS").read_bytes()
        )

        for variant in ("original", "repaired"):
            self.assertIn(b"Build completed successfully", members[f"{variant}/build.log"])
            self.assertEqual(members[f"{variant}/result.txt"], b"Probe exit 0\n")

        original = json.loads(members["original/sweep.json"])
        repaired = json.loads(members["repaired/sweep.json"])
        self.assertEqual(original["dates"], repaired["dates"])
        self.assertEqual(original["dates"], 3_652_425)
        self.assertEqual(original["input_sha256"], INPUT_SHA)
        self.assertEqual(repaired["input_sha256"], INPUT_SHA)

        fixture = json.loads(FIXTURE.read_bytes())
        cases = fixture["cases"]
        expected = [case["allowed"][0] for case in cases]
        mismatches = original["mismatches"]
        self.assertEqual(len(cases), 60)
        self.assertEqual(len(mismatches), len(cases))
        self.assertEqual([row["expected"] for row in mismatches], expected)
        self.assertEqual([row["actual"] for row in mismatches], [value + 366 for value in expected])
        self.assertEqual(len({row["actual"] for row in mismatches}), 60)
        self.assertEqual(
            [row["date"] for row in mismatches],
            [f"{y:04d}-{m:02d}-{d:02d}" for y, m, d in (case["args"] for case in cases)],
        )
        self.assertEqual(repaired["mismatches"], [])
        with (DATA / "mismatches.csv").open(newline="", encoding="ascii") as stream:
            table = list(csv.reader(stream))
        self.assertEqual(
            table[1:],
            [[r["date"], str(r["expected"]), str(r["actual"]), "366"] for r in mismatches],
        )

    def test_rebuild_without_restoration_matches_cached_results(self) -> None:
        historical = read_archive(ARCHIVE, ARCHIVE_SHA)
        for run, digest, cache in [
            (
                "50548310588",
                "f36958821aa17e089ff4df09f09c6e8771bf6fe6b854ca124542a557f0b6090f",
                "restore skipped",
            ),
            (
                "50548310891",
                "e6bb947e16b901e1a09b45f3ac71cbab53361807da06a7a1b897913c53069300",
                "cache hit",
            ),
        ]:
            with self.subTest(run=run):
                archive = read_archive(DATA / f"{run}.zip", digest)
                self.assertEqual(archive["cache.txt"].decode().strip(), cache)
                self.assertEqual(set(archive), set(historical) | {"cache.txt"})
                for filename, contents in historical.items():
                    if filename.endswith(".log"):
                        self.assertIn(b"Build completed successfully", archive[filename])
                    else:
                        self.assertEqual(archive[filename], contents, filename)

    def test_earlier_five_probe_archive(self) -> None:
        members = read_archive(EARLIER, EARLIER_SHA)
        self.assertEqual(members["rattle.txt"].decode(), RATTLE)
        self.assertEqual(members["compiler.sha256"].decode(), COMPILER)
        self.assertEqual(members["original/sources.sha256"].decode(), "".join(FIVE_PROBE_SOURCES))
        self.assertEqual(members["repaired/sources.sha256"].decode(), FIVE_PROBE_REPAIRED_SOURCES)
        for variant in ("original", "repaired"):
            self.assertIn(b"Build completed successfully", members[f"{variant}/build.log"])
            self.assertEqual(members[f"{variant}/result.txt"], b"Probe exit 0\n")
