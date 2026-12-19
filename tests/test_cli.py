"""End-to-end checks of exit status, report replay and proof scope."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BASE = EXAMPLES / "max/base.json"
HEAD = EXAMPLES / "max/upper-bound.json"


class CLITests(unittest.TestCase):
    def invoke(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "rattle_witness", *args],
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_demo_is_explicitly_finite(self):
        result = self.invoke("demo")
        self.assertIn("max(1, 2) may now return 255", result.stdout)
        self.assertIn("changed results 0", result.stdout)
        self.assertIn("No Rattle proof", result.stdout)

    def test_policy_stronger_weaker_and_unchanged(self):
        self.invoke("compare", BASE, HEAD, status=1)
        self.invoke("compare", BASE, HEAD, "--fail-on", "never")
        self.invoke("compare", HEAD, BASE)
        self.invoke("compare", HEAD, BASE, "--fail-on", "change", status=1)
        self.invoke("compare", BASE, BASE, "--fail-on", "change")
        out = self.invoke("compare", BASE, EXAMPLES / "max/restricted.json", status=1)
        self.assertIn("max(255, 1) is no longer an eligible call", out.stdout)

    def test_base64_body_and_joint_swap(self):
        for change, violation, allowed in (("body", 2, 0), ("joint", 0, 2)):
            with self.subTest(change=change):
                directory = EXAMPLES / "base64"
                out = self.invoke(
                    "compare",
                    directory / "base.json",
                    directory / f"{change}-swap.json",
                    "--format",
                    "json",
                    status=1,
                )
                counts = json.loads(out.stdout)["counts"]
                self.assertEqual(counts["head_violations"], violation)
                self.assertEqual(counts["newly_allowed"], allowed)
                self.assertEqual(counts["changed_results"], 2)

    def test_exact_replay_refuses_edits_and_preserves_report(self):
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "run.json"
            altered = Path(td) / "input.json"
            first = self.invoke(
                "compare", BASE, HEAD, "--format", "json", "--report", report, status=1
            )
            self.assertEqual(first.stdout, report.read_text())
            self.invoke("compare", BASE, HEAD, "--report", report, status=2)
            self.assertEqual(first.stdout, report.read_text())
            replay = self.invoke("replay", report, BASE, HEAD, "--format", "json", status=1)
            self.assertEqual(first.stdout, replay.stdout)
            self.assertIn("Replay matched", replay.stderr)
            altered.write_bytes(HEAD.read_bytes() + b" ")
            self.invoke("replay", report, BASE, altered, "--fail-on", "never", status=2)
            report.write_bytes(b"{}")
            self.invoke("replay", report, BASE, HEAD, status=2)

    def test_missing_and_invalid_records(self):
        with tempfile.TemporaryDirectory() as td:
            altered = Path(td) / "sample.json"
            self.invoke("compare", BASE, altered, status=2)
            payload = json.loads(BASE.read_bytes())
            del payload["cases"][0]["observed"]
            altered.write_text(json.dumps(payload))
            self.invoke(
                "compare", altered, BASE, "--require-observed", "--fail-on", "never", status=2
            )
            self.assertIn("paired observations 2", self.invoke("compare", altered, BASE).stdout)
            for raw in (b"{", b" " * (1048576 + 1), b"[]", b"\xff"):
                altered.write_bytes(raw)
                self.invoke("compare", BASE, altered, status=2)

    def test_output_does_not_embed_markup_or_terminal_controls(self):
        with tempfile.TemporaryDirectory() as td:
            record = Path(td) / "test.json"
            data = json.loads(BASE.read_bytes())
            data["function"] = "</pre><b>attack</b>\n\x1b[31m"
            record.write_text(json.dumps(data))
            out = self.invoke("compare", record, record, "--format", "markdown").stdout
            self.assertEqual(out.count("</pre>"), 1)
            self.assertNotIn("<b>", out)
            self.assertNotIn("\x1b", out)
