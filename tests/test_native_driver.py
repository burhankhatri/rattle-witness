"""Check the offline evidence guards without pretending a native build ran."""

import contextlib
import importlib.util
import io
import unittest
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / "native/max/check.py"
spec = importlib.util.spec_from_file_location("maximum_study", DRIVER)
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class NativeGuardTests(unittest.TestCase):
    def test_clients_match_the_reviewed_example(self):
        with contextlib.redirect_stdout(io.StringIO()):
            driver.check_sources()

    def test_arbitrary_failure_cannot_satisfy_a_control(self):
        header = "Checking the theorem of //weak_caller:weak_caller failed"
        for log in (
            "Bazel failed",
            "type mismatch",
            header,
            header + " permission denied",
            "Checking the theorem of //other:other failed\ntype mismatch",
        ):
            self.assertFalse(driver.check_diagnostic("weak_caller", log))

    def test_expected_diagnostic_requires_the_right_target(self):
        output = "Checking the theorem of //exact_bad:exact_bad failed\ngoal returns"
        self.assertFalse(driver.check_diagnostic("exact_bad", output))
        output += " specs.exact_max x y result, result = 255, the goal does not follow"
        self.assertTrue(driver.check_diagnostic("exact_bad", output))
        self.assertFalse(driver.check_diagnostic("weak_caller", output))
