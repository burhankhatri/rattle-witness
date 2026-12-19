"""Compare archived results without building a target or extracting any files."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence"
CLIENT_SHA = "675f44be3c9b7e72fe1e55f869f440dffdaaf28f93e5facd86b60809e7e6d835"
CLIENTS = DATA / "clients/50537039518.zip"
spec = importlib.util.spec_from_file_location(
    "codec_generator", ROOT / "native/clients/generate.py"
)
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


class ArchivedRuns(unittest.TestCase):
    def test_client_sources_match_generator_and_expected_diagnostics(self):
        self.assertEqual(hashlib.sha256(CLIENTS.read_bytes()).hexdigest(), CLIENT_SHA)
        with ZipFile(CLIENTS) as archive:
            for adapter in ("coilback", "workshop"):
                prefix = f"clients/{adapter}/"
                for negative, target in [(False, "witness_cases"), (True, "wrong_alphabet")]:
                    files = generator.render(adapter, negative=negative)
                    for path, text in files.items():
                        actual = archive.read(prefix + target + "/" + path)
                        self.assertEqual(actual, text.encode())
                self.assertIn(
                    b"Build completed successfully", archive.read(prefix + "positive.log")
                )
                negative_log = archive.read(prefix + "negative.log")
                self.assertIn(b"known.encode.ensures.", negative_log)
                self.assertIn(b"`47` (expected) and the other has `43` (found)", negative_log)
                self.assertIn(
                    b"refused the altered expectation", archive.read(prefix + "status.txt")
                )

    def test_binary_hashes_and_observations_match_on_each_runner(self):
        pinned = json.loads((DATA / "runs.json").read_bytes())
        self.assertEqual({r["cache_restored"] for r in pinned}, {False, True})
        self.assertEqual(len({r["commit"] for r in pinned}), 1)
        results = []
        for path in [CLIENTS, *(DATA / f"{r['id']}.zip" for r in pinned)]:
            with ZipFile(path) as archive:
                manifest = json.loads(archive.read("max/evidence.json"))
                executions = [e for e in manifest["events"] if e["kind"] == "execution"]
                self.assertEqual([e["exit"] for e in executions], [2, 2, 2, 255, 2])
                results.append((executions, archive.read("base64.txt"), manifest["sources"]))
                for name in ("exact", "weak_original", "weak_constant"):
                    self.assertEqual(
                        archive.read(f"max/{name}.json"),
                        (DATA / "records" / f"{name}.json").read_bytes(),
                    )
        for result in results[1:]:
            self.assertEqual(result, results[0])
