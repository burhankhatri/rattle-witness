import importlib.util
import tempfile
import unittest
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "native/clients/generate.py"
spec = importlib.util.spec_from_file_location("codec_clients", FILE)
clients = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clients)


class CodecClientTests(unittest.TestCase):
    def test_identical_inputs_and_postconditions_across_both_libraries(self):
        workshop = clients.render("workshop", negative=False)["src/main.rt"]
        coilback = clients.render("coilback", negative=False)["src/main.rt"]
        self.assertEqual(coilback.replace("coilback::base64", "base64"), workshop)
        self.assertEqual(workshop.count("ensures { result"), 20)
        self.assertEqual(workshop.count("result ≡ None"), 6)
        self.assertEqual(workshop.count("let _ = case"), 20)
        self.assertIn("result ≡ [ 43, 119, 61, 61 ]", workshop)
        self.assertNotIn("specs.", workshop)

    def test_negative_changes_the_expected_word(self):
        bad = clients.render("workshop", negative=True)["src/main.rt"]
        self.assertIn("result ≡ [ 47, 119, 61, 61 ]", bad)
        self.assertIn(r'base64::encode(b"\xfb")', bad)
        self.assertEqual(bad.count("ensures { result"), 1)

    def test_existing_clients_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as work:
            clients.generate("workshop", Path(work))
            with self.assertRaises(FileExistsError):
                clients.generate("coilback", Path(work))
