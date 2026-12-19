from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import cast

import verify_native

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence" / "50535870989.zip"


class NativeEvidenceVerifierTests(unittest.TestCase):
    def test_checked_in_archive_passes_with_and_without_source_check(self) -> None:
        result = verify_native.verify(ROOT)
        self.assertEqual(result["format"], "rattle-witness/native-evidence-verification/v1")
        self.assertEqual(len(cast(list[object], result["archives"])), 2)
        self.assertEqual(verify_native.verify(ROOT, check_sources=True)["source_check"], True)

    def _copy_fixture(self, directory: Path) -> tuple[Path, dict[str, bytes]]:
        (directory / "evidence").mkdir()
        (directory / "research").mkdir()
        (directory / "examples" / "max").mkdir(parents=True)
        runs = json.loads((ROOT / "evidence" / "runs.json").read_text())
        (directory / "evidence" / "runs.json").write_text(json.dumps(runs[:1], indent=2) + "\n")
        shutil.copy2(
            ROOT / "research" / "base64-22.jsonl", directory / "research" / "base64-22.jsonl"
        )
        shutil.copy2(
            ROOT / "examples" / "max" / "base.json", directory / "examples" / "max" / "base.json"
        )
        with zipfile.ZipFile(ARCHIVE) as source:
            members = {info.filename: source.read(info) for info in source.infolist()}
        (directory / "evidence" / "50535870989.zip").write_bytes(ARCHIVE.read_bytes())
        return directory, members

    @staticmethod
    def _write_archive(path: Path, members: dict[str, bytes]) -> None:
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in members.items():
                archive.writestr(name, data)

    @staticmethod
    def _update_archive_digest(root: Path) -> None:
        archive = root / "evidence" / "50535870989.zip"
        runs_path = root / "evidence" / "runs.json"
        runs = json.loads(runs_path.read_text())
        runs[0]["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        runs_path.write_text(json.dumps(runs, indent=2) + "\n")

    def test_manifest_completion_is_required_even_when_archive_digest_is_updated(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _, members = self._copy_fixture(root)
            manifest = json.loads(members["max/evidence.json"])
            manifest["complete"] = False
            members["max/evidence.json"] = json.dumps(manifest).encode()
            self._write_archive(root / "evidence" / "50535870989.zip", members)
            self._update_archive_digest(root)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                verify_native.verify(root)

    def test_negative_diagnostic_is_checked_not_just_build_status(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _, members = self._copy_fixture(root)
            members["max/weak-caller.log"] = members["max/weak-caller.log"].replace(
                b"known.max.result", b"known.max.missing"
            )
            manifest = json.loads(members["max/evidence.json"])
            for event in manifest["events"]:
                if (
                    event.get("kind") == "build"
                    and event["negative"]
                    and event["targets"] == ["weak_caller"]
                ):
                    event["log_sha256"] = hashlib.sha256(members["max/weak-caller.log"]).hexdigest()
            members["max/evidence.json"] = json.dumps(manifest).encode()
            self._write_archive(root / "evidence" / "50535870989.zip", members)
            self._update_archive_digest(root)
            with self.assertRaisesRegex(ValueError, "diagnostic fragment"):
                verify_native.verify(root)

    def test_base64_observation_digest_is_independently_recomputed(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _, members = self._copy_fixture(root)
            members["base64.txt"] = members["base64.txt"].replace(
                b"observations_sha256=52f3f0738b7f60704961d0ff0de84e630bcae0c603aa657038c77b5c1a7fcc6c",
                b"observations_sha256=0000000000000000000000000000000000000000000000000000000000000000",
            )
            self._write_archive(root / "evidence" / "50535870989.zip", members)
            self._update_archive_digest(root)
            with self.assertRaisesRegex(ValueError, "observations digest"):
                verify_native.verify(root)

    def test_source_check_detects_a_changed_native_file(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self._copy_fixture(root)
            shutil.copytree(ROOT / "native" / "max", root / "native" / "max", symlinks=True)
            source = root / "native" / "max" / "exact" / "src" / "lib.rt"
            source.write_bytes(source.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                verify_native.verify(root, check_sources=True)

    def test_misordered_events_and_inexact_scalar_types_are_rejected(self) -> None:
        for edit in ("order", "boolean", "float", "missing_source"):
            with self.subTest(edit=edit), tempfile.TemporaryDirectory() as raw:
                root, members = self._copy_fixture(Path(raw))
                if edit in ("boolean", "float"):
                    record = json.loads(members["max/exact.json"])
                    if edit == "boolean":
                        record["cases"][0]["args"][0] = True
                    else:
                        record["cases"][0]["observed"] = 2.0
                    members["max/exact.json"] = json.dumps(record).encode()
                else:
                    manifest = json.loads(members["max/evidence.json"])
                    if edit == "order":
                        events = manifest["events"]
                        events[0], events[1] = events[1], events[0]
                    else:
                        shutil.copytree(ROOT / "native/max", root / "native/max", symlinks=True)
                        manifest["sources"].pop("exact/src/lib.rt")
                    members["max/evidence.json"] = json.dumps(manifest).encode()
                self._write_archive(root / "evidence" / "50535870989.zip", members)
                self._update_archive_digest(root)
                with self.assertRaises(ValueError):
                    verify_native.verify(root, check_sources=edit == "missing_source")

    def test_unlisted_archive_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self._copy_fixture(root)
            (root / "evidence" / "other.zip").write_bytes(ARCHIVE.read_bytes())
            with self.assertRaisesRegex(ValueError, "archive names"):
                verify_native.verify(root)


if __name__ == "__main__":
    unittest.main()
