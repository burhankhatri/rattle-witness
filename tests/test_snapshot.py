import unittest

from rattle_witness.records import loads
from rattle_witness.snapshot import snapshot


class SnapshotTests(unittest.TestCase):
    def test_excluded_never_executed(self):
        def half(args):
            # Invalid zero input would raise.
            return 2 // args[0]

        doc = loads(
            snapshot(
                "divide",
                inputs=[(0,), (1,), (2,)],
                outputs=[1, 2],
                requires=lambda args: args[0] != 0,
                permits=lambda args, out: out == half(args),
                observe=half,
            )
        )
        self.assertIsNone(doc.cases[0].allowed)
        self.assertEqual(doc.cases[1].observed, 2)
        self.assertEqual(doc.cases[2].allowed, {1})

    def test_bool_only_and_incomplete_rules(self):
        for accepts in (lambda _x, _y: 1, lambda _x, _y: False):
            with self.subTest(accepts=accepts), self.assertRaises(ValueError):
                snapshot("f", inputs=[(1,)], outputs=[1], permits=accepts)

    def test_observations_are_optional(self):
        data = snapshot("f", inputs=[("key",)], outputs=["x"], permits=lambda *_: True)
        self.assertIsNone(loads(data).cases[0].observed)
        self.assertNotIn(b"observed", data)
