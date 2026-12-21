import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.lru_cache.build import Experiment, build, write
from examples.lru_cache.replay import replay
from scout.adapters import fingerprint
from scout.campaign import validate_graph_packet
from scout.explore import explore


def counter(**overrides):
    options = dict(
        factory=list,
        actions=lambda s: ["inc"] if len(s) < 2 else [],
        step=lambda obj, label: obj.append(label),
        snapshot=lambda obj: obj,
        states={"full": lambda s: len(s) == 2},
        steps={"grew": lambda s, a, e, t: len(t) == len(s) + 1},
    )
    return explore(**(options | overrides))


class Explore(unittest.TestCase):
    def test_detached_mutable_states_and_exact_limits(self):
        out = counter(max_states=3, max_edges=2, mode="Tlc")
        self.assertEqual(out.snapshots, [[], ["inc"], ["inc", "inc"]])
        self.assertEqual(out.paths, [(), ("inc",), ("inc", "inc")])
        self.assertEqual(out.graph["mode"], "Tlc")
        self.assertEqual(out.graph["rows"][2], {"truth": ["full"], "actions": []})
        self.assertEqual(out.graph["rows"][0]["actions"][0],
                         {"truth": ["grew"], "name": "inc", "to": 1})
        self.assertEqual(counter(max_calls=out.calls).calls, out.calls)
        validate_graph_packet(out.graph)

    def test_caps_cannot_turn_unexplored_states_into_deadlocks(self):
        for limit in ("max_states", "max_edges", "max_calls"):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "cap"):
                counter(**{limit: 1})
            for invalid in (True, 0, 1.5):
                with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "positive"):
                    counter(**{limit: invalid})

    def test_canonical_actions_and_shortest_paths(self):
        def move(obj, label):
            obj[:] = [label.upper()]

        a = counter(actions=lambda s: ["b", "a"], step=move)
        b = counter(actions=lambda s: ["a", "b"], step=move)
        self.assertEqual(a, b)
        self.assertEqual(a.paths, [(), ("a",), ("b",)])
        self.assertEqual(a.snapshots, [[], ["A"], ["B"]])

    def test_bool_and_integer_are_distinct(self):
        out = counter(actions=lambda _: ["b", "i"],
                      step=lambda o, a: o.append(True if a == "b" else 1) if not o else None)
        self.assertEqual(len(out.paths), 3)
        self.assertIs(type(out.snapshots[1][0]), bool)
        self.assertIs(type(out.snapshots[2][0]), int)

    def test_reject_alias_with_different_next_behavior(self):
        def increment(obj, label):
            obj.append(label)
            return len(obj)

        # The omitted counter is detectable even though no atom uses it.
        with self.assertRaisesRegex(ValueError, "snapshot conflict"):
            counter(snapshot=lambda _: [], step=increment)

    def test_reject_unstable_observers_even_on_deadlock(self):
        alternator = itertools.cycle((True, False))
        with self.assertRaisesRegex(ValueError, "unstable"):
            counter(actions=lambda _: [], states={"p": lambda _: next(alternator)})
        with self.assertRaisesRegex(ValueError, "unstable initial"):
            counter(actions=lambda _: [], factory=lambda: [next(alternator)])

    def test_reject_unstable_return_and_replay(self):
        alternating = itertools.cycle([0, 1])
        with self.assertRaisesRegex(ValueError, "unstable"):
            counter(step=lambda obj, label: next(alternating))

        # Initial outgoing edge is identical twice, then changes on replay.
        values = iter((0, 0, 1))

        def step(obj, action):
            obj.append(next(values))

        with self.assertRaisesRegex(ValueError, "unstable replay"):
            counter(step=step)

    def test_reject_bad_names_types_and_lossy_json(self):
        cases = [
            dict(states={"grew": bool}),
            dict(steps={" ": bool}),
            dict(states={"ok": lambda _: 1}),
            dict(actions=lambda _: ["a", "a"]),
            dict(actions=lambda _: [""]),
            dict(actions=lambda _: "one"),
            dict(snapshot=lambda _: {1: "a"}),
            dict(snapshot=lambda _: (1,)),
            dict(snapshot=lambda _: float("nan")),
            dict(snapshot=lambda _: "\ud800\udc00"),
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                counter(**kwargs)


class OrderedCache(unittest.TestCase):
    def test_oracle_against_literal_history(self):
        for seq in itertools.product(["read:A", "read:B", "read:C", "clear"], repeat=5):
            obj = Experiment(False)
            history = []
            for action in seq:
                result = obj.step(action)
                if action == "clear":
                    history.clear()
                    self.assertEqual(obj.ages, {})
                    continue
                before = list(dict.fromkeys(reversed(history)))[:2]
                history.append(action[-1])
                after = list(dict.fromkeys(reversed(history)))[:2]
                self.assertEqual(obj.ages, {key: age for age, key in enumerate(after)})
                self.assertEqual(result["expected"], next(iter(set(before) - set(after)), None))

    def test_replay_rejects_wrong_slot_open_cycle_and_nonwitness(self):
        case = build(False)
        source = 0
        hops = []
        for label in ["read:A", "read:B", "read:A", "read:C", "clear"]:
            edges = case.graph["rows"][source]["actions"]
            slot = next(i for i, edge in enumerate(edges) if edge["name"] == label)
            source = edges[slot]["to"]
            hops.append(dict(slot=slot, action=label, to=source))
        trace = dict(start=0, prefix=[], cycle=hops)
        self.assertEqual(replay(case, "eviction", trace)["actual"], "A")
        self.assertEqual(replay(case, "membership", trace)["expected"], ["A", "C"])
        with self.assertRaisesRegex(ValueError, "cycle failed"):
            replay(case, "eviction", dict(trace, cycle=hops[:-1]))
        with self.assertRaisesRegex(ValueError, "could not reproduce"):
            replay(case, "membership", dict(trace, cycle=[hops[-1]]))
        hops[0]["slot"] = -1
        with self.assertRaisesRegex(ValueError, "invalid action slot"):
            replay(case, "eviction", trace)

    def test_ready_for_campaign(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "cache"
            write(folder)
            with self.assertRaises(FileExistsError):
                write(folder)
            spec = json.loads((folder / "campaign.json").read_text())
            self.assertEqual(len(spec["requirements"]), 5)
            self.assertEqual([m["id"] for m in spec["models"]], ["lru", "fifo"])
            for model in spec["models"]:
                graph = validate_graph_packet(json.loads((folder / model["path"]).read_text()))
                self.assertEqual(model["sha256"], fingerprint(graph))
                lru = model["id"] == "lru"
                self.assertEqual(len(graph["rows"]), 10 if lru else 22)
                index = 0
                for key in "ABAC":
                    edges = graph["rows"][index]["actions"]
                    edge = next(a for a in edges if a["name"] == "read:" + key)
                    index = edge["to"]
                self.assertIn("evict", edge["truth"])
                self.assertEqual("correct_victim" in edge["truth"], lru)
                self.assertEqual("members_match" in graph["rows"][index]["truth"], lru)
