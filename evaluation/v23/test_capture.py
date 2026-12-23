import unittest

from .capture import capture


def replay(path):
    return ["empty"], [([name], ["active"]) for name in path]


class CaptureTest(unittest.TestCase):
    def test_tree(self):
        graph = capture(iter(("a", "b")), 2, replay)
        self.assertEqual(len(graph["rows"]), 7)
        self.assertEqual(graph["rows"][1]["actions"][0]["to"], 3)
        self.assertEqual(graph["rows"][2]["actions"][0]["to"], 5)

    def test_refuse_incomplete(self):
        with self.assertRaisesRegex(ValueError, "cap"):
            capture(["a"], 2, replay, cap=2)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            capture(["a"], 2, lambda path: replay(()))
        with self.assertRaisesRegex(ValueError, "unstable"):
            capture(["a"], 2, lambda p: (["new"] if p else [], replay(p)[1]))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            capture(["active"], 1, replay)
