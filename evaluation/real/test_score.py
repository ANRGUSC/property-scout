"""Unit checks for the contract replay independent of checker installations."""

import unittest

from evaluation.real import oracle, score


class ReplayTests(unittest.TestCase):
    def test_shortest_witnesses(self):
        # Close the violating prefix with a clear returning to the root.
        for policy in oracle.policies():
            for cap in oracle.CAPACITIES:
                states = tuple(oracle.reachable(policy, cap))
                for claim, path in oracle.counterexamples(policy, cap).items():
                    state, cycle = (), []
                    for command in (*path, "clear"):
                        state, _ = oracle.step(policy, cap, state, command)
                        cycle.append(dict(action=command, to=states.index(state)))
                    trace = dict(start=0, prefix=[], cycle=cycle)
                    score._replay(policy, cap, states, trace, claim)
                    with self.assertRaisesRegex(ValueError, "no actual"):
                        score._replay(policy, cap, states, trace, "clears")
                    cycle[-1]["to"] = 1
                    with self.assertRaisesRegex(ValueError, "leaves contract"):
                        score._replay(policy, cap, states, trace, claim)
