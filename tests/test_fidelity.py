import argparse
import contextlib
import io
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.lru_cache.build import build
from examples.lru_cache.fidelity import cache, incomplete
from scout.adapters import fingerprint
from scout.explore import explore
from scout.fidelity import dispatch, measure, register, verify


def loop(**overrides):
    model = explore(list, lambda _: ["b", "a"], lambda s, a: None, lambda _: 1,
                    states={"ok": lambda _: True}, steps={"ran": lambda *args: True})
    defaults = dict(exploration=model, factory=list,
                    observe=lambda s: (1, ["ok"], ["b", "a"]),
                    transition=lambda s, a: (s.append(a), ["ran"]), depth=3)
    return measure(**(defaults | overrides))


def seal(receipt):
    receipt.pop("sha256", None)
    receipt["sha256"] = fingerprint(receipt)
    return receipt


class Fidelity(unittest.TestCase):
    def test_ordered_dict_and_independent_coverage_counts(self):
        for refresh, n in ((True, 10), (False, 22)):
            receipt = cache(refresh)
            graph_digest = fingerprint(build(refresh).graph)
            summary = verify(json.loads(json.dumps(receipt)), graph_sha256=graph_digest)
            self.assertEqual(summary["status"], "pass")
            self.assertIsNone(summary["mismatch"])
            self.assertEqual(summary["states_reached"], n)
            self.assertEqual(summary["edges_reached"], 4*n)
            self.assertEqual(summary["prefixes"], sum(4**k for k in range(6)))
            self.assertEqual(summary["calls"], 2 * sum(k*4**k for k in range(6)))
            self.assertEqual(summary["transitions"], summary["prefixes"] - 1)
            self.assertTrue(summary["all_states"] and summary["all_edges"])

    def test_delayed_event_and_distinguishing_path(self):
        receipt = incomplete()
        self.assertEqual(receipt, incomplete())
        summary = verify(receipt)
        self.assertEqual(summary["status"], "fail")
        self.assertEqual(summary["mismatch"], dict(
            field="event", path=["tick"] * 3, state=0,
            reference=["tick"], actual=True, expected=False,
        ))

    def test_every_field_checked_to_frontier_in_lexical_order(self):
        cases = {
            "states": dict(observe=lambda s: (1, [] if len(s) == 3 else ["ok"], ["a", "b"])),
            "steps": dict(transition=lambda s, a: (s.append(a), [] if len(s) == 3 else ["ran"])),
            "enabled": dict(observe=lambda s: (1, ["ok"], ["a"] if len(s) == 3 else ["a", "b"])),
            "key": dict(observe=lambda s: (True if len(s) == 3 else 1, ["ok"], ["a", "b"])),
        }
        for field, kwargs in cases.items():
            with self.subTest(field=field):
                result = verify(loop(**kwargs))
                self.assertEqual(result["status"], "fail")
                self.assertEqual(result["mismatch"]["path"], ["a"] * 3)
                self.assertEqual(result["mismatch"]["field"], field)

    def test_observed_actions_guide_collection_even_on_mismatch(self):
        receipt = loop(observe=lambda s: (1, ["ok"], ["x"] if not s else []))
        self.assertEqual([r["path"] for r in receipt["histories"]], [[], ["x"]])
        self.assertEqual(verify(receipt)["mismatch"]["path"], [])
        self.assertEqual(verify(receipt)["mismatch"]["field"], "enabled")

    def test_shortest_mismatch_wins_over_earliest_branch(self):
        def transition(s, a):
            s.append(a)
            return None, [] if s in (["a"] * 3, ["b", "b"]) else ["ran"]
        self.assertEqual(verify(loop(transition=transition))["mismatch"]["path"], ["b", "b"])

    def test_truncated_coverage_is_unknown(self):
        partial = verify(cache(False, depth=4))
        self.assertEqual(partial["status"], "unknown")
        self.assertTrue(partial["all_states"])
        self.assertFalse(partial["all_edges"])
        self.assertFalse(verify(cache(depth=1))["all_states"])

    def test_terminal_mode_and_tlc_have_no_synthetic_api_actions(self):
        for mode in ("Terminal", "Tlc"):
            model = explore(list, lambda _: [], None, list, mode=mode,
                            states={"empty": lambda _: True}, steps={})
            report = verify(measure(model, list, lambda s: (s, ["empty"], []), None, depth=5))
            self.assertEqual((report["status"], report["prefixes"], report["calls"]),
                             ("pass", 1, 0))

    def test_invalid_inputs_and_exact_caps(self):
        self.assertEqual(loop(), loop(max_prefixes=15, max_calls=68))
        for opts in (dict(depth=True), dict(depth=129), dict(max_calls=0),
                     dict(max_prefixes=2.5), dict(max_prefixes=14), dict(max_calls=67),
                     dict(observe=lambda s: (1, ["ok"], "one")),
                     dict(observe=lambda s: (1, ["ok"], ["a", "a"])),
                     dict(transition=lambda s, a: (1.0, ["ran"])),
                     dict(transition=lambda s, a: (None, ["ran", "ran"]))):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                loop(**opts)

    def test_receipt_budget_applies_during_collection_and_offline(self):
        receipt = loop()
        with patch("scout.fidelity.MAX_RECEIPT_BYTES", 1024):
            with self.assertRaisesRegex(ValueError, "exceeds"):
                loop()
            with self.assertRaisesRegex(ValueError, "exceeds"):
                verify(receipt)

    def test_live_enabledness_matches_literal_tree_with_terminal_branch(self):
        def step(items, label):
            items.append(label)
            return list(items)

        model = explore(
            list, lambda s: [] if "stop" in s else ["stop", "again"] if len(s) < 2 else ["stop"],
            step, list, states={"done": lambda s: "stop" in s}, steps={},
        )

        def observe(items):
            if items and items[-1] == "stop":
                return items, ["done"], []
            return items, [], ["stop"] + ["again"] * int(len(items) < 2)

        receipt = measure(model, list, observe, lambda obj, a: (step(obj, a), []), depth=5)
        self.assertEqual(verify(receipt)["status"], "pass")
        self.assertEqual([row["path"] for row in receipt["histories"]],
                         [[], ["again"], ["stop"], ["again", "again"],
                          ["again", "stop"], ["again", "again", "stop"]])
        for row in receipt["histories"][1:]:
            self.assertEqual(row["event"], row["path"])
            self.assertEqual(row["key"], row["path"])

    def test_unstable_endpoints_and_intermediate_replays_abort(self):
        flip = itertools.cycle([True, False])
        with self.assertRaisesRegex(ValueError, "unstable replay"):
            loop(transition=lambda s, a: (next(flip), ["ran"]))
        observed = iter([1] * 6 + [2])
        with self.assertRaisesRegex(ValueError, "unstable replay"):
            loop(observe=lambda s: (next(observed), ["ok"], ["a", "b"]))

    def test_bad_digest_and_changed_data(self):
        receipt = loop()
        with self.assertRaisesRegex(ValueError, "graph digest"):
            verify(receipt, graph_sha256="a"*64)
        receipt["histories"][0]["states"] = []
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify(receipt)
        self.assertEqual(verify(seal(receipt))["status"], "fail")

    def test_graph_changes_rechecked_independent_of_checksum(self):
        for change in (
            lambda r: r["snapshots"].clear(),
            lambda r: r["graph"].update(initial=[0, 0]),
            lambda r: r["graph"]["rows"][0]["actions"][0].update(name="b"),
            lambda r: r["graph"]["rows"][0]["actions"][0].update(to=True),
            lambda r: r["graph"]["rows"][0].update(truth=["ok", "ok"]),
            lambda r: r["graph"]["rows"].append(dict(truth=[], actions=[])),
        ):
            receipt = loop()
            change(receipt)
            with self.assertRaises(ValueError):
                verify(seal(receipt))
        receipt = cache(depth=1)
        receipt["snapshots"][0] = receipt["snapshots"][1]
        with self.assertRaisesRegex(ValueError, "duplicate canonical"):
            verify(seal(receipt))

    def test_tree_shape_checked_even_after_mismatch(self):
        for change in (
            lambda r: r.update(calls=True), lambda r: r.update(depth=2),
            lambda r: r["histories"].pop(), lambda r: r["histories"].reverse(),
            lambda r: r["histories"][-1].update(path=["a"]),
            lambda r: r["histories"][-1].update(enabled=["b", "a"]),
            lambda r: r["histories"][0].update(event=False),
            lambda r: r["histories"][-1].update(states=["ok", "ok"]),
            lambda r: r.update(status="pass"),
        ):
            receipt = loop()
            receipt["histories"][0]["states"] = []
            change(receipt)
            with self.assertRaises(ValueError):
                verify(seal(receipt))

    def test_offline_command(self):
        parser = argparse.ArgumentParser()
        register(parser.add_subparsers())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            output = Path(tmp) / "summary.json"

            def run(*options):
                args = parser.parse_args(["fidelity", str(path), *map(str, options)])
                with contextlib.redirect_stderr(io.StringIO()):
                    return dispatch(args, parser)

            for receipt, status in ((loop(), 0), (incomplete(), 1), (cache(depth=1), 1)):
                path.write_text(json.dumps(receipt))
                self.assertEqual(run("-o", output), status)
                self.assertEqual(json.loads(output.read_text()), verify(receipt))
            for opts in (("-o", path), ("--graph-sha256", "bad")):
                with self.assertRaises(SystemExit) as err:
                    run(*opts)
                self.assertEqual(err.exception.code, 2)
                self.assertEqual(json.loads(path.read_text()), receipt)
            path.write_text('{"schema": 1, "schema": 2}')
            with self.assertRaises(SystemExit):
                run()
