"""Check the scorer independent of process execution and timing."""

from copy import deepcopy
import unittest

from evaluation.real.report import effect, expected_window, reconcile, totals
from evaluation.real.trials import BUDGET, WINDOWS


def replay(groups, width):
    windows = []
    remaining, saved = BUDGET, 0
    for limit in WINDOWS:
        if remaining == 0:
            break
        allocation = min(remaining, limit)
        events = [dict(event="start", saved=saved)]
        for action in expected_window(groups, saved, width, allocation):
            if action[0] == "commit":
                events.append(dict(event="commit", models=action[1]))
                saved += len(action[1])
            else:
                events.append(dict(event="pass", model=action[1], phase=action[2]))
        events.append(dict(event="preempt", checker_cpu=0, checker_wall=0))
        for i, event in enumerate(events):
            event["cpu"] = i
        windows.append(dict(allocation=allocation, events=events, exit=91,
                            cpu=len(events), seconds=len(events)))
        remaining -= allocation
    return windows


class Accounting(unittest.TestCase):
    def setUp(self):
        self.groups = [[f"m{g}_{i}" for i in range(9)] for g in range(20)]

    def test_analytical_schedule(self):
        rows = {}
        for arm, width in (("project", 9), ("batch", 1), ("single", 1)):
            committed, events, _ = reconcile(self.groups, arm, replay(self.groups, width))
            rows[arm] = totals(events)
            self.assertEqual(len(committed)*5, rows[arm]["validated"])
        self.assertEqual(rows["project"], dict(validated=585, passes=360, duplicated=112,
                                                unique_uncommitted=14))
        self.assertEqual(rows["batch"], dict(validated=880, passes=360, duplicated=8,
                                              unique_uncommitted=0))
        self.assertTrue(effect(rows["project"], rows["batch"])["both_met"])
        self.assertFalse(effect(rows["single"], rows["batch"])["both_met"])

    def test_no_credit_before_commit(self):
        row = [(1, ("pass", "m", 1)), (2, ("pass", "m", 2)), (3, ("commit", ["m"]))]
        self.assertEqual(totals(row, 2.999)["validated"], 0)
        self.assertEqual(totals(row, 3)["validated"], 5)
        self.assertIsNone(effect(totals(row), totals(row))["duplicate_reduction"])

    def test_altered_records_are_rejected(self):
        clean = replay(self.groups, 1)
        for mode in ("cursor", "phase", "deletion", "time", "last"):
            rows = deepcopy(clean)
            if mode == "cursor":
                rows[1]["events"][0]["saved"] += 1
            elif mode == "phase":
                rows[0]["events"][1]["phase"] = 2
            elif mode == "deletion":
                del rows[2]["events"][1]
            elif mode == "time":
                rows[3]["events"][1]["cpu"] = 1e9
            else:
                rows.pop()
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                reconcile(self.groups, "batch", rows)
