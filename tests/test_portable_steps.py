"""Compare bounded tableau step reuse with independently enumerated branches."""
from unittest import TestCase
from unittest.mock import patch

from scout import portable
from scout.patterns import A, F, G, I, X, N


class TableauSteps(TestCase):
    def test_all_limits_fairness_and_shared_truth(self):
        g = dict(format="scout/1", initial=[0], mode="Terminal",
                 atoms=dict(p="state", q="step", r="step", unrelated="state"), rows=[])
        for i in range(7):
            g["rows"].append(dict(truth=(["p"] if i == 5 else []) + (["unrelated"] if i % 2 else []),
                                  actions=[dict(name="step", to=j, truth=facts)
                                           for j, facts in [(i, []), ((i+1)%7, ["q"]),
                                                            (0, ["r"] if i in (2, 4) else [])]]))
        jobs = [(f, fair) for f in (G(I("q", F("p"))), F("p"), G(X(N("p"))), A(F("p"), F("q")))
                for fair in ((), (("r", True),), (("q", False), ("r", True)))]
        for mode in ("Terminal", "Tlc"):
            g["mode"] = mode
            for limit in (1, 3, 7, 15, 40, 80, 512, 100000):
                with self.subTest(mode=mode, limit=limit):
                    with patch.object(portable, "_CACHE_SIZE", 0):
                        raw = portable.run(g, jobs, limit=limit)
                    self.assertEqual(portable.run(g, jobs, limit=limit), raw)

    def test_reused_step_charged_and_deadline_checked(self):
        budget = portable._Budget(100, float("inf"))
        advance = portable._steps([None, ("atom", "p")], budget)
        def step():
            return list(advance(frozenset([1]), {"p"}, set(), 0))
        with patch.object(portable, "_successors", wraps=portable._successors) as calls:
            first = step()
            before = budget.expansions
            self.assertEqual(step(), first)
            self.assertEqual(calls.call_count, 1)
            self.assertEqual(6400 - before, before - budget.expansions)
            budget.deadline = -1
            with self.assertRaisesRegex(portable._Abstain, "timed out"):
                step()
