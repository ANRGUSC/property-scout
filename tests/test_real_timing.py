"""Synthetic one-second passes. No database, compilers or recorded runs."""
from copy import deepcopy
import unittest

from evaluation.real import timing


def sample(arm):
    width = 9 if arm == "project" else 1
    cursor = 0
    windows = []
    for size in timing.LIMITS:
        events = [dict(event="start", saved=cursor, cpu=0)]
        tick = 0
        while tick < size:
            group = timing.MODELS[cursor:cursor + width]
            for phase in (1, 2):
                for model in group:
                    if tick < size:
                        tick += 1
                        events.append(dict(event="pass", model=model, phase=phase, cpu=tick - .5))
            if tick % (2 * width) == 0:
                events.append(dict(event="commit", models=group, cpu=tick))
                cursor += width
        events.append(dict(event="preempt", cpu=size, checker_cpu=0, checker_wall=0))
        windows.append(timing.compact(dict(events=events, allocation=size, exit=91,
                                           cpu=size, seconds=size)))
    return windows


def fixture():
    old = dict(validated=585, passes=360, duplicated=112, unique_uncommitted=14)
    new = dict(validated=880, passes=360, duplicated=8, unique_uncommitted=0)
    cut = dict(validated=875, passes=359, duplicated=8, unique_uncommitted=1)
    durations = dict(windows=14, cpu=360, wall=360, checker_cpu=0, checker_wall=0)
    delta = dict(coverage_gain=295 / 585, duplicate_reduction=104 / 112, both_met=True)
    return dict(arms=dict(project=dict(old, **durations, review_cpu=0),
                          batch=dict(new, **durations, review_cpu=1)),
                equal_pass=delta, external_control=None, uninterrupted=None,
                equal_cpu=dict(cpu_budget=360, arms=dict(project=old, batch=new), effect=delta),
                equal_cpu_with_review=dict(cpu_budget=360, arms=dict(project=old, batch=cut),
                                           effect=dict(delta, coverage_gain=290 / 585)))


class TimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = {a: sample(a) for a in timing.PAIR}

    def test_replay_both_cutoffs(self):
        timing.verify_study("cold", self.sample, fixture())
        _, timeline = timing.replay("batch", self.sample["batch"])
        self.assertEqual(timing.count(timeline, 1.999)["validated"], 0)
        self.assertEqual(timing.count(timeline, 2)["validated"], 5)
        self.assertEqual(timing.count(timeline, 19)["unique_uncommitted"], 1)
        self.assertEqual(timing.count(timeline, 19.5)["duplicated"], 1)
        result = fixture()
        result["equal_cpu_with_review"]["arms"]["batch"]["validated"] = 880
        with self.assertRaisesRegex(ValueError, "equal_cpu_with_review"):
            timing.verify_study("cold", self.sample, result)

    def test_reject_modified_logs(self):
        for change in ("phase", "model", "cursor", "deletion", "stamp", "infinite", "exit"):
            with self.subTest(change=change):
                windows = deepcopy(self.sample["batch"])
                row = windows[1]
                if change == "phase":
                    row["events"][0][1] *= -1
                elif change == "model":
                    row["events"][2][1] = [1]
                elif change == "cursor":
                    row["saved"] -= 1
                elif change == "deletion":
                    row["events"].pop()
                elif change == "stamp":
                    row["events"][1][0] = 0
                elif change == "infinite":
                    row["cpu"] = float("inf")
                else:
                    row["exit"] = 0
                with self.assertRaises(ValueError):
                    timing.replay("batch", windows)

    def test_zero_effects_and_undefined_denominator(self):
        for repeats in (0, 8):
            data = dict(duplicated=repeats, validated=900)
            timing.check("tie", timing.effect(data, data),
                         dict(coverage_gain=0.0, duplicate_reduction=0.0 if repeats else None,
                              both_met=False))
