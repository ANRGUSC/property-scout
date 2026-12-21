"""Compare direct invariant proofs with the unmodified tableau path."""

from itertools import product
import unittest
from unittest.mock import patch

from scout import portable
from scout.patterns import A, F, G, I, N, O, X


def graph(mode, bits, targets):
    rows = []
    for state, destinations in enumerate(targets):
        actions = [dict(name="tick", to=dst, truth=["q"] if bits[2 + i] else [])
                   for i, dst in enumerate(destinations)]
        rows.append(dict(truth=["p"] if bits[state] else [], actions=actions))
    return dict(format="scout/1", initial=list(range(len(rows))), mode=mode,
                atoms={"p": "state", "q": "step"}, rows=rows)


def reference(g, jobs, **options):
    with patch.object(portable, "_local_invariant", return_value=False):
        return portable.run(g, jobs, **options)


class LocalInvariants(unittest.TestCase):
    def test_generated_differential(self):
        shared = I("q", X("p"))
        jobs = [(G(body), ()) for body in (
            "p", "q", N("q"), X("p"), shared, I("p", X("p")),
            O("p", N(X("p"))), A(N("p"), I(X("p"), "q")),
            I(N(A("q", "p")), O(X("p"), "q")),
            I(A(shared, "q"), O(N(shared), X("p"))),
            N(A(O(shared, "p"), N(O("p", shared)))),
        )]
        for mode, bits, targets in product(
                ("Terminal", "Tlc"), product((False, True), repeat=4),
                (((), ()), ((1,), ()), ((0, 1), (0,)), ((1, 1), (0, 1)))):
            g = graph(mode, bits, targets)
            expected = reference(g, jobs)
            with self.subTest(mode=mode, bits=bits, targets=targets):
                self.assertEqual(portable.run(g, jobs), expected)
                # Every passing case in this fragment must bypass the tableau.
                passing = [job for job in jobs if expected[job]["verdict"] == "Verified"]
                with patch.object(portable, "_successors", side_effect=AssertionError):
                    self.assertEqual(portable.run(g, passing), {j: expected[j] for j in passing})

    def test_fallback(self):
        g = graph("Terminal", [True] * 4, [(0,)])
        jobs = [(f, ()) for f in (G(X("q")), G(X(X("p"))), G(X(N("p"))),
                                  G(F("p")), F("q"), G(N("p")))]
        jobs += [(G("p"), (("q", strong),)) for strong in (True, False)]
        for job in jobs:
            expected = reference(g, [job])
            with patch.object(portable, "_successors", wraps=portable._successors) as calls:
                self.assertEqual(portable.run(g, [job]), expected)
                self.assertTrue(calls.called, job)
        with self.assertRaisesRegex(ValueError, "unknown observable"):
            portable.run(g, [(G(I("p", "missing")), ())])

    def test_small_limits(self):
        body = "p"
        for _ in range(6):
            body = A(body, body)
        for degree, f, reason in [(1, G(X("p")), "node"), (6, G("q"), "edge"),
                                  (1, G(body), "expansion")]:
            g = graph("Terminal", [True] * (degree + 2), [(0,) * degree])
            job = (f, ())
            expected = reference(g, [job], limit=2)
            self.assertIn(reason, expected[job]["reason"])
            for limit in (1, 2, 3, 4, 5, 8, 10, 24, 100, 1000):
                self.assertEqual(portable.run(g, [job], limit=limit),
                                 reference(g, [job], limit=limit))

    def test_deadline_during_scan(self):
        g = graph("Tlc", [True] * 4, [(0, 0)])
        job = (G(I("q", X("p"))), ())
        with patch.object(portable, "monotonic", side_effect=[0, 0, 0, 0, 2]):
            answer = portable.run(g, [job], seconds=1)[job]
        self.assertEqual(answer, dict(verdict="Inconclusive", reason="portable checker timed out"))
