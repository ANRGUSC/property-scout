import unittest
from examples.identity import build
from scout.miner import analysis, requery
from scout.relations import infer, verify
from scout.adapters import graph, from_record
from scout.contrast import rank
from scout.compare import compare
from pathlib import Path
import json


class Helpers(unittest.TestCase):
    def test_identity(self):
        g, p = build()
        r = analysis(g, p)
        cards = {c["formula"]: c["trials"]["none"]["verdict"] for c in r["cards"]}
        self.assertEqual(cards["G (issueAny → F ackAny)"], "Verified")
        self.assertEqual(cards["G (issueA → F ackA)"], "Violated")
        self.assertNotIn("G (issueA → F ackB)", cards)
        self.assertEqual(rank(g, r), rank(g, r))
        with self.assertRaises(ValueError):
            requery(dict(g, mode="Tlc"), r)

    def test_diamond(self):
        def model(omit):
            return graph(
                [0],
                lambda i: [
                    (k, i | m)
                    for k, m in [("a", 1), ("b", 2)]
                    if not i & m and not (omit and i == 0 and m == 1)
                ],
                {"seenA": lambda i: bool(i & 1), "seenB": lambda i: bool(i & 2)},
                {"a": lambda s, a, t: a == "a", "b": lambda s, a, t: a == "b"},
            )

        g = model(False)
        h = model(True)
        cards = infer(g)
        self.assertEqual(len(cards), 1)
        self.assertEqual(verify(g, cards)[cards[0]["id"]]["verdict"], "Verified")
        self.assertEqual(verify(h, cards)[cards[0]["id"]]["verdict"], "Violated")

    def test_dependency(self):
        g = graph(
            [0, 1, 2, 3],
            lambda _: [],
            {
                "x": lambda s: bool(s & 1),
                "y": lambda s: bool(s & 2),
                "combined": lambda s: s == 3,
            },
            {},
        )
        cards = infer(g)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["support"], [1] * 4)
        g["rows"][1]["truth"].append("combined")
        self.assertEqual(verify(g, cards)[cards[0]["id"]]["verdict"], "Violated")

    def test_incomplete(self):
        src = Path(__file__).resolve().parents[1] / "results/records/rolling.json"
        obj = json.loads(src.read_text())
        obj["rows"].pop()
        with self.assertRaises(ValueError):
            from_record(obj)
