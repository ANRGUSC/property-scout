"""Counterexample replay tests, independent of Frontends and both checkers."""

import copy
import itertools
import json
import unittest

from scout.witness import explain


def graph(rows, mode="Terminal"):
    return dict(format="scout/1", mode=mode, initial=[0],
                atoms={"ready": "state", "send": "step"}, rows=rows)


def edge(name, target, *truth):
    return dict(name=name, to=target, truth=list(truth))


def row(*actions, ready=False):
    return dict(truth=["ready"] if ready else [], actions=list(actions))


def hop(action, target, slot=0):
    return dict(slot=slot, action=action, to=target)


def violation(prefix, cycle, start=0):
    return dict(verdict="Violated", trace=dict(start=start, prefix=prefix, cycle=cycle))


class Witness(unittest.TestCase):
    def setUp(self):
        self.g = graph([row(edge("emit", 1, "send"), ready=True),
                        row(edge("poll", 1))])
        self.result = violation([hop("emit", 1)], [hop("poll", 1)])
        self.job = (("always", ("implies", "send", ("next", "ready"))), ())

    def test_reconstruct_truth_and_localize_missed_obligation(self):
        original = copy.deepcopy((self.g, self.result))
        path = explain(self.g, self.job, self.result)
        self.assertEqual(json.loads(json.dumps(path)), path)
        self.assertEqual(path["prefix"], [{"from": 0, "slot": 0, "action": "emit",
                                           "to": 1, "state_truth": ["ready"],
                                           "step_truth": ["send"], "formula_holds": False,
                                           "obligation_holds": False}])
        self.assertTrue(path["cycle"][0]["obligation_holds"])
        self.assertTrue(path["cycle"][0]["formula_holds"])
        self.assertEqual(path["end"], 1)
        self.assertEqual((self.g, self.result), original)

    def test_same_position_includes_outgoing_step(self):
        formula = ("always", ("implies", "send", ("eventually", "ready")))
        with self.assertRaisesRegex(ValueError, "satisfies"):
            explain(self.g, (formula, ()), self.result)
        self.g["rows"][0]["truth"] = []
        path = explain(self.g, (formula, ()), self.result)
        self.assertFalse(path["prefix"][0]["obligation_holds"])

    def test_distinguish_parallel_actions_by_slot(self):
        g = graph([row(edge("tick", 0), edge("tick", 0, "send"))])
        job = (("eventually", "send"), ())
        explain(g, job, violation([], [hop("tick", 0)]))
        with self.assertRaisesRegex(ValueError, "satisfies"):
            explain(g, job, violation([], [hop("tick", 0, 1)]))

    def test_reject_malformed_or_disconnected_paths(self):
        for bad in (
            {"verdict": "Verified"},
            {"verdict": "Violated"},
            violation([], []),
            violation([], [hop("poll", 1)], start=1),
            violation([], [hop("emit", 1)], start=False),
            violation([], [hop("emit", 1)]),  # loop does not close
            violation([], [hop("emit", True)]),
            violation([], [hop("emit", 1, 0.0)]),
            violation([], [hop("emit", 1, False)]),
            violation([hop("emit", 1)], [hop("poll", 1, -2)]),
            violation([hop("emit", 1)], [hop("poll", 1, 1)]),
            violation([hop("emit", 1)], [hop("poll", 0)]),
            violation([hop("emit", 1)], [hop("other", 1)]),
            violation([hop("emit", 1)], [{"to": 1}]),
            violation(None, []),
        ):
            with self.subTest(result=bad), self.assertRaises(ValueError):
                explain(self.g, self.job, bad)

    def test_terminal_and_tlc_stuttering(self):
        stutter = violation([], [hop("", 0, -1)])
        job = (("eventually", "send"), ())
        with self.assertRaisesRegex(ValueError, "stutter"):
            explain(self.g, job, stutter)
        self.g["mode"] = "Tlc"
        cycle = explain(self.g, job, stutter)["cycle"]
        self.assertEqual(cycle[0]["step_truth"], [])
        self.assertEqual(cycle[0]["state_truth"], ["ready"])
        explain(graph([row()]), job, stutter)
        with self.assertRaises(ValueError):
            explain(graph([row()]), job, violation([], [hop("made-up", 0, -1)]))

    def test_fairness_uses_only_loop_and_all_available_actions(self):
        g = graph([row(edge("go", 1), edge("emit", 1, "send")),
                   row(edge("back", 0))])
        path = violation([], [hop("go", 1), hop("back", 0)])
        weak = ("ready", (("send", False),))
        strong = ("ready", (("send", True),))
        summary = explain(g, weak, path)["fairness"]
        self.assertEqual(summary, [dict(step="send", strong=False, enabled_all=False,
                                        enabled_any=True, taken=False)])
        with self.assertRaisesRegex(ValueError, "unfair"):
            explain(g, strong, path)
        path["trace"]["prefix"] = [hop("emit", 1, 1), hop("back", 0)]
        g["rows"][1]["actions"].append(edge("emit", 0, "send"))
        with self.assertRaisesRegex(ValueError, "unfair"):
            explain(g, weak, path)  # prefix occurrence cannot satisfy fairness
        path["trace"]["cycle"][0] = hop("emit", 1, 1)
        self.assertTrue(explain(g, strong, path)["fairness"][0]["taken"])

    def test_recover_including_empty_path_and_alternate_branches(self):
        g = graph([row(edge("advance", 1)), row(edge("back", 0))])
        job = ("ready", ())
        trap = violation([], [])
        proof = explain(g, job, trap, kind="recover")
        self.assertEqual(proof["trap_reachable_states"], 2)
        self.assertEqual(proof["end_truth"], [])
        g["rows"][1]["actions"].append(edge("finish", 2))
        g["rows"].append(row(ready=True))
        with self.assertRaisesRegex(ValueError, "reachable"):
            explain(g, job, trap, kind="recover")
        with self.assertRaisesRegex(ValueError, "reachable"):
            explain(g, job, violation([hop("advance", 1), hop("finish", 2, 1)], []),
                    kind="recover")
        with self.assertRaisesRegex(ValueError, "finite path"):
            explain(self.g, job, self.result, kind="recover")
        for bad in (("send", ()), ("ready", (("send", True),))):
            with self.assertRaises(ValueError):
                explain(self.g, bad, trap, kind="recover")

    def test_nested_temporal_operators_and_wraparound(self):
        g = graph([row(edge("go", 1, "send")), row(edge("back", 0), ready=True)])
        path = violation([], [hop("go", 1), hop("back", 0)])
        recurring = ("always", ("eventually", ("and", "ready", ("next", "send"))))
        stable = ("eventually", ("always", ("or", "ready", ("not", "send"))))
        explain(g, (("not", recurring), ()), path)
        explain(g, (stable, ()), path)
        with self.assertRaisesRegex(ValueError, "satisfies"):
            explain(g, (recurring, ()), path)

    def test_exhaustive_short_lassos_against_direct_suffix_search(self):
        """All 1,252 nonempty lassos up to four positions over two predicates."""
        checked = 0
        for n in range(1, 5):
            for loop in range(n):
                targets = [*range(1, n), loop]
                hops = [hop("tick", t) for t in targets]
                path = violation(hops[:loop], hops[loop:])
                for bits in itertools.product((0, 1, 2, 3), repeat=n):
                    left = [bool(v & 1) for v in bits]
                    right = [bool(v & 2) for v in bits]
                    g = graph([row(edge("tick", t, *(["send"] if right[i] else [])),
                                   ready=left[i]) for i, t in enumerate(targets)])
                    # From a given position, scan until the first repeated position.
                    suffixes = [list(range(i, n)) + list(range(loop, i)) for i in range(n)]
                    for op in ("until", "weak_until"):
                        expected = []
                        for suffix in suffixes:
                            decisive = next((j for j in suffix if right[j] or not left[j]), None)
                            expected.append(op == "weak_until" if decisive is None else right[decisive])
                        formula = (op, "ready", "send")
                        if expected[0]:
                            formula = ("not", formula)
                            expected = [not value for value in expected]
                        replay = explain(g, (formula, ()), path)
                        actual = [h["formula_holds"] for h in replay["prefix"] + replay["cycle"]]
                        self.assertEqual(actual, expected, (op, loop, bits))
                    checked += 1
        self.assertEqual(checked, 1252)
