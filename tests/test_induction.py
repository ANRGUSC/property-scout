"""Synthetic graphs for event guard and effect induction."""

import unittest
from copy import deepcopy
from random import Random

from scout.induction import suggest
from scout.patterns import G, I, N, X
from scout.portable import run


def latch():
    return dict(
        format="scout/1", mode="Terminal", initial=[0],
        atoms=dict(latched="state", powered="state", fault="state",
                   push="step", pull="step", idle="step", missing="step"),
        rows=[
            dict(truth=["powered"], actions=[
                dict(name="move", truth=["push", "push"], to=1),
                dict(name="move", truth=["push"], to=1),
                dict(name="move", truth=[], to=0)]),
            dict(truth=["powered", "latched", "latched"], actions=[
                dict(name="move", truth=["pull"], to=0),
                dict(name="move", truth=["idle"], to=1)]),
        ])


class Induction(unittest.TestCase):
    def test_evidence_and_diversity(self):
        graph = latch()
        original = deepcopy(graph)
        found = suggest(graph)
        self.assertEqual(graph, original)
        self.assertEqual(found[0], dict(
            formula=G(I("push", X("latched"))), trigger="push", atom="latched",
            phase="next", value=True, support=2, sources=1, changes=2,
            contrast_states=1))
        self.assertEqual([c["formula"] for c in found], [
            G(I("push", X("latched"))), G(I("pull", X(N("latched")))),
            G(I("idle", "latched")), G(I("push", N("latched"))),
            G(I("pull", "latched"))])
        self.assertEqual(suggest(graph, 2), found[:2])
        graph["rows"][0]["actions"].reverse()
        graph["atoms"] = dict(reversed(list(graph["atoms"].items())))
        self.assertEqual(suggest(graph), found)

    def test_one_disagreeing_edge(self):
        graph = latch()
        effect = G(I("push", X("latched")))
        graph["rows"][0]["actions"][0]["to"] = 0
        job = (effect, ())
        self.assertEqual(run(graph, [job])[job]["verdict"], "Violated")
        results = {c["formula"]: c for c in suggest(graph)}
        self.assertNotIn(effect, results)
        self.assertEqual(results[G(I("push", N("latched")))]["changes"], 1)

    def test_input_and_limits(self):
        graph = latch()
        for bad in (-1, True, 2.5):
            with self.assertRaises(ValueError):
                suggest(graph, bad)
        self.assertEqual(suggest(graph, 0), [])
        graph["initial"] = [0, 1]
        for row in graph["rows"]:
            row["actions"] = []
        self.assertEqual(suggest(graph), [])
        graph["initial"] = [0]
        with self.assertRaisesRegex(ValueError, "unreachable"):
            suggest(graph)

    def test_random_graphs_against_portable(self):
        rng = Random(914)
        for mode in ("Terminal", "Tlc"):
            for _ in range(30):
                graph = latch()
                graph["mode"] = mode
                graph["initial"] = list(range(5))
                states = [a for a, kind in graph["atoms"].items() if kind == "state"]
                steps = [a for a, kind in graph["atoms"].items() if kind == "step"]
                graph["rows"] = [
                    dict(truth=[a for a in states if rng.randrange(2)], actions=[
                        dict(name="move", to=rng.randrange(5),
                             truth=[e for e in steps if not rng.randrange(4)])
                        for _ in range(rng.randrange(4))])
                    for _ in range(5)]
                results = suggest(graph, 100)
                jobs = [(c["formula"], ()) for c in results]
                self.assertEqual(len(jobs), len(set(jobs)))
                for answer in run(graph, jobs).values():
                    self.assertEqual(answer["verdict"], "Verified")
