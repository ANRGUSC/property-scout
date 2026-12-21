"""Run with python3 -m unittest evaluation.real.test_oracle from the project root."""

import json
import unittest
from itertools import combinations
from math import comb, perm
from pathlib import Path

from evaluation.real import oracle


def replay(policy, cap, path):
    state, removed = (), None
    for command in path:
        state, removed = oracle.step(policy, cap, state, command)
    return state, removed


class OracleTests(unittest.TestCase):
    def test_transition_examples(self):
        self.assertEqual(replay("fifo_reject", 2, ("B", "A", "take")), (("A",), "B"))
        self.assertEqual(replay("lifo_back", 2, "ABC"), (("C", "B"), None))
        self.assertEqual(replay("ascending_front", 2, "CBA"), (("A", "C"), None))
        self.assertEqual(replay("descending_back", 2, "BCA"), (("C", "A"), None))
        self.assertEqual(replay("refresh_reset", 2, "ABA"), (("B", "A"), None))
        self.assertEqual(replay("refresh_reset", 2, "ABC"), (("C",), None))
        self.assertEqual(replay("fifo_front", 2, ("take",)), ((), None))

    def test_state_space(self):
        # Every admissible length-n tuple is built by n offers without overflow.
        self.assertEqual(len(set(oracle.policies())), 20)
        for policy in oracle.policies():
            order, _ = policy.split("_")
            for cap in (1, 2, 3):
                paths = oracle.reachable(policy, cap)
                for n in range(cap + 1):
                    # Count permutations, multisets or unrestricted words.
                    if order == "refresh":
                        count = perm(3, n)
                    elif order in ("ascending", "descending"):
                        count = comb(n + 2, n)
                    else:
                        count = 3**n
                    self.assertEqual(sum(len(s) == n for s in paths), count)
                for state, path in paths.items():
                    self.assertLessEqual(len(state), cap)
                    self.assertEqual(len(path), len(state))
                    self.assertEqual(replay(policy, cap, path), (state, None))

    def test_closed_form(self):
        # At refresh capacity 3 every full state already holds the entire
        # alphabet. Otherwise a full state missing A can reject it, or lose
        # a distinct resident to eviction. With duplicates, choose a unique
        # key at the affected end. No shorter prefix can trigger overflow.
        # A pair of unequal keys suffices for an out-of-order take whenever
        # the order allows it. A single clear always establishes drain.
        for policy in oracle.policies():
            order, overflow = policy.split("_")
            for cap in (1, 2, 3):
                with self.subTest(policy=policy, cap=cap):
                    lengths = {}
                    if order != "refresh" or cap < 3:
                        claim = "keepsA" if overflow == "reject" else "keepsOld"
                        lengths[claim] = cap + 1
                    if cap > 1 and order != "ascending":
                        lengths["takesMin"] = 3
                    examples = oracle.counterexamples(policy, cap)
                    self.assertEqual({k: len(v) for k, v in examples.items()}, lengths)
                    expected = {claim: "Verified" for claim in
                                ("keepsA", "takesMin", "keepsOld", "clears", "drain")}
                    expected.update(dict.fromkeys(lengths, "Violated"))
                    self.assertEqual(oracle.expectations(policy, cap), expected)

    def test_shortest_distinctions(self):
        for left, right in combinations(oracle.policies(), 2):
            lo, lf = left.split("_")
            ro, rf = right.split("_")
            for cap in (1, 2, 3):
                # Singletons distinguish only rejection vs replacement.
                # Larger buffers expose order on a pair, including a repeat
                # for refresh. Different overflow rules require a full buffer
                # and a further offer, impossible for refresh at size three.
                if cap == 1:
                    length = 2 if (lf == "reject") != (rf == "reject") else None
                elif lo != ro:
                    length = 2
                elif lo == "refresh" and cap == 3:
                    length = None
                else:
                    length = cap + 1
                path = oracle.distinguish(left, right, cap)
                self.assertEqual(None if path is None else len(path), length)
                if path is not None:
                    self.assertNotEqual(replay(left, cap, path), replay(right, cap, path))

    def test_frozen_predictions(self):
        frozen = Path(__file__).with_name("predictions.json").read_text(encoding="utf-8")
        self.assertEqual(frozen, json.dumps(oracle.predictions(), sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    unittest.main()
