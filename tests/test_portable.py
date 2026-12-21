"""Portable checker tests independent of a native installation."""

import unittest
from itertools import product
from unittest.mock import patch

from scout.patterns import A, F, G, I, N, O, U, W, X
from scout.portable import run


def graph(rows, initial=(0,), mode="Terminal"):
    return dict(format="scout/1", mode=mode, initial=list(initial),
                atoms={"p": "state", "q": "step"},
                rows=[dict(truth=["p"] if p else [],
                           actions=[dict(name="tick", to=t, truth=["q"] if q else [])
                                    for t, q in actions])
                      for p, actions in rows])


def check(g, formula, **options):
    job = (formula, ())
    return run(g, [job], **options)[job]


class Portable(unittest.TestCase):
    def test_three_position_lassos(self):
        # All 192 three-position lassos with one state and one step bit.
        # Finite sequence tests below use one complete traversal from i,
        # sufficient for each first occurrence and each reachable value.
        for loop, bits in product(range(3), product([False, True], repeat=6)):
            p, q = bits[:3], bits[3:]
            successor = [1, 2, loop]
            g = graph([(p[i], [(successor[i], q[i])]) for i in range(3)])

            def suffix(i):
                return list(range(i, 3)) + list(range(loop, i))

            until = any(q[i] and all(p[:i]) for i in range(3))
            expected = {
                "p": p[0],
                N("q"): not q[0],
                A("p", "q"): p[0] and q[0],
                O("p", "q"): p[0] or q[0],
                G(I("q", X("p"))): all(not q[i] or p[successor[i]] for i in range(3)),
                X(X(X("q"))): q[loop],
                U("p", "q"): until,
                W("p", "q"): until or all(p),
                N(U("p", "q")): not until,
                N(W("p", "q")): not until and not all(p),
                G(F("q")): any(q[loop:]),
                F(G("p")): all(p[loop:]),
                G(I("q", F("p"))): all(not q[i] or any(p[j] for j in suffix(i))
                                        for i in range(3)),
                G(I("q", G("p"))): all(not q[i] or all(p[j] for j in suffix(i))
                                        for i in range(3)),
            }
            jobs = [(f, ()) for f in expected]
            for (f, _), result in run(g, jobs).items():
                self.assertEqual(result["verdict"], "Verified" if expected[f] else "Violated",
                                 (loop, bits, f))
                if not expected[f]:
                    self.assertTrue(result["trace"]["cycle"])

    def test_acceptance_requires_both_obligations(self):
        # A single-vertex SCC can require a closed walk longer than one edge.
        # Both parallel actions share the same label and target.
        g = graph([(False, [(0, True), (0, False)])])
        prop = N(A(G(F("q")), G(F(N("q")))))
        result = check(g, prop)
        self.assertEqual(result["verdict"], "Violated")
        self.assertEqual({h["slot"] for h in result["trace"]["cycle"]}, {0, 1})
        self.assertEqual(result, check(g, prop))
        # Removing the alternate transition leaves a permanently pending F.
        g["rows"][0]["actions"].pop()
        self.assertEqual(check(g, prop)["verdict"], "Verified")

    def test_dead_end_and_tlc(self):
        g = graph([(False, [(1, True)]), (True, [])])
        self.assertEqual(check(g, F("p"))["verdict"], "Verified")
        self.assertEqual(check(g, X(G(A("p", N("q")))))["verdict"], "Verified")
        g["mode"] = "Tlc"
        trace = check(g, F("p"))["trace"]
        self.assertEqual(trace, dict(start=0, prefix=[], cycle=[dict(to=0, action="", slot=-1)]))

    def test_recovery_branch_and_multiple_roots(self):
        g = graph([(False, [(0, False), (1, True)]), (True, [])])
        self.assertEqual(check(g, "p", kind="recover")["verdict"], "Verified")
        self.assertEqual(check(g, F("p"))["verdict"], "Violated")
        g = graph([(True, []), (True, [(2, False)]), (False, [])], initial=[0, 1])
        trace = check(g, "p", kind="recover")["trace"]
        self.assertEqual(trace, dict(start=1, prefix=[dict(slot=0, action="tick", to=2)], cycle=[]))
        g["initial"].append(2)
        self.assertEqual(check(g, "p", kind="recover")["trace"], dict(start=2, prefix=[], cycle=[]))
        self.assertEqual(check(g, "p")["trace"]["start"], 2)

    def test_fairness(self):
        jobs = [(F("p"), fair) for fair in ((), (("q", False),), (("q", True),))]

        def outcomes(g):
            return [result["verdict"] for result in run(g, jobs).values()]

        continuous = graph([(False, [(0, False), (1, True)]), (True, [])])
        self.assertEqual(outcomes(continuous), ["Violated", "Verified", "Verified"])
        intermittent = graph([(False, [(1, False), (2, True)]),
                              (False, [(0, False)]), (True, [])])
        self.assertEqual(outcomes(intermittent), ["Violated", "Violated", "Verified"])
        # With TLC stuttering the scheduler can stay where q is disabled.
        intermittent["mode"] = "Tlc"
        self.assertEqual(outcomes(intermittent), ["Violated"] * 3)
        never = graph([(False, [])])
        self.assertEqual(outcomes(never), ["Violated"] * 3)

    def test_fair_walk_must_include_multiple_step_predicates(self):
        g = graph([(False, [(0, True), (0, False)])])
        g["atoms"]["r"] = "step"
        g["rows"][0]["actions"][1]["truth"] = ["r"]
        fair = (("q", False), ("r", True))
        jobs = [(prop, fair) for prop in (F("p"), A(G(F("q")), G(F("r"))))]
        results = run(g, jobs)
        self.assertEqual(results[jobs[1]]["verdict"], "Verified")
        self.assertEqual({h["slot"] for h in results[jobs[0]]["trace"]["cycle"]}, {0, 1})

    def test_abstentions(self):
        g = graph([(False, [(1, True)]), (True, [])])
        fair = (F("p"), (("q", True),))
        with patch("scout.portable.monotonic", side_effect=[0, 10]):
            expired = check(g, F("p"), seconds=1)
        cases = [
            (expired, "timed out"),
            (check(g, F("p"), limit=1), "node limit"),
            (check(g, "p", kind="recover", limit=1), "node limit"),
            (check(graph([(False, [(0, True)] * 6)]), F("p"), limit=1), "edge limit"),
            (check(graph([(True, [(0, True)] * 65)]), F("p"), limit=1), "expansion limit"),
            (run(g, [fair], kind="recover")[fair], "fairness"),
            (check(g, ("mystery", "p")), "unsupported"),
            (check(g, "q", kind="recover"), "state atom"),
        ]
        for result, reason in cases:
            self.assertEqual(result["verdict"], "Inconclusive")
            self.assertIn(reason, result["reason"])
            self.assertNotIn("trace", result)

    def test_deep_graph(self):
        g = graph([(False, [(i+1, False)]) for i in range(2000)] + [(True, [])])
        self.assertEqual(check(g, F("p"))["verdict"], "Verified")
        trace = check(g, G(N("p")))["trace"]
        self.assertGreaterEqual(len(trace["prefix"]), 2000)
