"""Exercise multi-configuration discovery independently of any study cases."""

from copy import deepcopy
from random import Random
import unittest

from scout.generalize import responses, suggest
from scout.patterns import F, G, I, N, X
from scout.portable import run


def edge(dest, *labels):
    return dict(name="move", truth=list(labels), to=dest)


def graph():
    return dict(format="scout/1", initial=[0], mode="Terminal",
                atoms=dict(start="step", finish="step", busy="state",
                           ready="state", local="state", fixed="state"),
                rows=[
                    dict(truth=["fixed"], actions=[edge(1, "start", "start"), edge(1, "start")]),
                    dict(truth=["fixed", "busy", "busy", "local"], actions=[edge(2, "finish")]),
                    dict(truth=["fixed", "ready"], actions=[])])


def formulas(items):
    return [item["formula"] for item in items]


class Generalize(unittest.TestCase):
    def test_shared_and_exercised(self):
        a, b = graph(), graph()
        b["rows"][0]["actions"].pop()
        b["rows"][1]["truth"].remove("local")
        b["atoms"]["local"] = "step"
        original = deepcopy([a, b])
        found = suggest(iter([a, b]), 100)
        self.assertEqual(original, [a, b])
        self.assertCountEqual(formulas(found), [
            G(I("start", X("busy"))), G(I("start", N("busy"))), G(I("start", N("ready"))),
            G(I("finish", X("ready"))), G(I("finish", N("ready"))),
            G(I("finish", X(N("busy")))), G(I("finish", "busy"))])
        self.assertEqual(len(set(x["trigger"] for x in found[:2])), 2)
        item = next(x for x in found if x["formula"] == G(I("start", X("busy"))))
        self.assertEqual(item["support"], 3)
        self.assertEqual(item["sources"], 2)
        self.assertEqual(item["changes"], 3)
        self.assertEqual(item["contrast_states"], 4)
        self.assertEqual([x["support"] for x in item["per_graph"]], [2, 1])
        self.assertEqual(suggest([a, b], 3), found[:3])
        a["rows"][0]["actions"].reverse()
        self.assertEqual(formulas(suggest([b, a])), formulas(found))
        b["rows"][0]["actions"][0]["truth"].clear()
        self.assertTrue(all(x["trigger"] != "start" for x in suggest([a, b])))
        self.assertEqual(responses([a, b]), [])

    def test_every_edge_matters(self):
        a, b = graph(), graph()
        b["rows"][0]["actions"].append(edge(0, "start"))
        self.assertNotIn(G(I("start", X("busy"))), formulas(suggest([a, b])))
        b = graph()
        b["rows"][0]["truth"].append("busy")
        self.assertNotIn(G(I("start", X("busy"))), formulas(suggest([a, b])))
        b = graph()
        for row in b["rows"]:
            row["truth"] = [atom for atom in row["truth"] if atom != "ready"]
        self.assertTrue(all(x["atom"] != "ready" for x in suggest([a, b])))

    def test_no_single_graph_vocabulary_cutoff(self):
        a, b = graph(), graph()
        for g in (a, b):
            for i in range(70):
                name = "a" + str(i)
                g["atoms"][name] = "state"
                g["rows"][0]["truth"].append(name)
        self.assertIn(G(I("start", X("busy"))), formulas(suggest([a, b], 500)))

    def test_responses_require_delayed_all_path_progress(self):
        a, b = graph(), graph()
        b["rows"][1]["actions"].append(edge(2))
        found = responses([a, b])
        self.assertCountEqual(formulas(found), [G(I("start", X(F("ready")))),
                                               G(I("start", X(F(N("busy"))))),
                                               G(I("start", X(F(N("local")))))])
        self.assertTrue(all(x["delayed"] == 4 for x in found))
        for mode in ("cycle", "sink", "stutter", "immediate"):
            b = graph()
            if mode == "cycle":
                b["rows"][1]["actions"].append(edge(1))
            elif mode == "sink":
                b["rows"][1]["actions"].append(edge(3))
                b["rows"].append(dict(truth=[], actions=[]))
            elif mode == "stutter":
                b["mode"] = "Tlc"
            else:
                b["rows"][1]["truth"].append("ready")
            self.assertNotIn(G(I("start", X(F("ready")))), formulas(responses([a, b])), mode)

    def test_limits_and_validation(self):
        for discover in (suggest, responses):
            for limit in (-1, True, 1.2):
                with self.assertRaises(ValueError):
                    discover([graph(), graph()], limit)
            for inputs in ([], [graph()]):
                with self.assertRaises(ValueError):
                    discover(inputs)
            self.assertEqual(discover([graph(), graph()], 0), [])
            broken = graph()
            broken["rows"][0]["actions"].clear()
            with self.assertRaisesRegex(ValueError, "unreachable"):
                discover([graph(), broken], 0)

    def test_against_portable(self):
        rng = Random(192)
        for _ in range(40):
            graphs = [graph(), graph()]
            for g in graphs:
                g["mode"] = rng.choice(["Terminal", "Terminal", "Tlc"])
                g["initial"] = list(range(4))
                g["rows"] = [
                    dict(truth=[a for a in ["ready", "busy"] if rng.randrange(2)],
                         actions=[edge(rng.randrange(4), rng.choice(["start", "finish"]))
                                  for _ in range(rng.randrange(3))])
                    for _ in range(4)]
            items = suggest(graphs, 100) + responses(graphs, 100)
            expected = None
            for g in graphs:
                jobs = []
                for event in ("start", "finish"):
                    rows = g["rows"]
                    pairs = [(row["truth"], rows[e["to"]]["truth"])
                             for row in rows for e in row["actions"] if event in e["truth"]]
                    if not pairs:
                        continue
                    for atom in ("busy", "ready"):
                        if len({atom in row["truth"] for row in rows}) < 2:
                            continue
                        for value in (False, True):
                            literal = atom if value else N(atom)
                            jobs.append((G(I(event, literal)), ()))
                            if any((atom in pre) != (atom in post) for pre, post in pairs):
                                jobs.append((G(I(event, X(literal))), ()))
                            if any((atom in post) != value for pre, post in pairs):
                                jobs.append((G(I(event, X(F(literal)))), ()))
                verified = {f for (f, _), answer in run(g, jobs).items()
                            if answer["verdict"] == "Verified"}
                expected = verified if expected is None else expected & verified
            self.assertCountEqual(formulas(items), expected)
