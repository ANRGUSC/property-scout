"""Synthetic observation tests. No benchmark executable or expected verdict required."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.real import capture as c
from scout.campaign import plan


def sample():
    # Synthetic two-state machine. Any offer sets B, take emits C if set.
    return [[["B"] if word.endswith(("A", "B", "C")) else [],
             "C" if word.endswith(("AT", "BT", "CT")) else None] for word in c.WORDS]


class RealCaptureTests(unittest.TestCase):
    def test_observed_edges(self):
        graph = c.graph(sample(), 1)
        self.assertEqual(len(c.WORDS), 781)
        self.assertEqual(c.WORDS[:7], ["", "A", "B", "C", "T", "X", "AA"])
        initial, occupied = graph["rows"]
        self.assertEqual(initial["truth"], ["empty"])
        self.assertEqual(occupied["truth"], ["hasB", "minB", "nonempty", "pos1B"])
        self.assertEqual([e["name"] for e in occupied["actions"]], ["A", "B", "C", "take", "clear"])
        self.assertEqual([e["to"] for e in occupied["actions"]], [1, 1, 1, 0, 0])
        self.assertEqual(occupied["actions"][3]["truth"], ["removedC", "take", "takeNonempty"])
        self.assertEqual(initial["actions"][3]["truth"], ["take"])
        self.assertEqual(c.state_truth(("B", "A", "B")),
                         ["hasA", "hasB", "minA", "nonempty", "pos1B", "pos2A", "pos3B"])

    def test_bad_data_and_hidden_history(self):
        for word, value in [("", [["B"], None]), ("A", [["A", "B"], None]),
                            ("A", [["Z"], None]), ("A", [[], "B"]), ("X", [[], False]),
                            ("A", ["B", None]), ("T", [[], None, None])]:
            with self.subTest(word=word, value=value), self.assertRaises(ValueError):
                c.observation(value, 1, word)
        for value in [[[], "A"], [["B"], "C"]]:
            history = sample()
            history[c.WORDS.index("BT")] = value
            with self.assertRaisesRegex(ValueError, "history-dependent"):
                c.graph(history, 1)
        with self.assertRaises(ValueError):
            c.graph(sample()[:-1], 1)

    def test_unexplored_target(self):
        chain = {0: [], 1: ["A"], 2: ["B"], 3: ["C"], 4: ["C", "A"]}
        with self.assertRaisesRegex(ValueError, "closure"):
            c.graph([[chain[len(word)], None] for word in c.WORDS], 2)

    def test_batch_fails_closed(self):
        with patch.object(c, "CASES", [("synthetic", 1)]):
            for program, message in [
                ("print('[]')", "replies"),
                ("import sys\nfor i, line in enumerate(sys.stdin): print(i)", "inconsistent"),
            ]:
                with self.assertRaisesRegex(ValueError, message):
                    c.batch([sys.executable, "-c", program])

    def test_synthetic_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out"
            with patch.object(c, "prepare", return_value=([], {"sha256": "a" * 64})), \
                    patch.object(c, "batch", return_value=sample() * len(c.CASES)):
                c.capture(dest)
            manifest = dest / "campaign.json"
            names = [m["id"] for m in json.loads(manifest.read_bytes())["models"]]
            _, planned = plan(manifest, names)
            self.assertEqual(len(planned), 180)
            self.assertEqual(sum(len(model[-1]) for model in planned), 900)
            self.assertEqual(json.loads((dest / "histories" / (names[-1] + ".json")).read_bytes()),
                             sample())
            with self.assertRaises(FileExistsError):
                c.capture(dest)
