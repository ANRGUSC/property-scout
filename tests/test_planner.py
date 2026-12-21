import copy
import json
from pathlib import Path
import unittest

from scout.adapters import fingerprint
from scout.campaign import execute
from scout.planner import GATE_ACTIONS, prioritize, summarize


def model(name, machine="queue", representation="graph", configuration="normal"):
    return dict(id=name, machine=machine, representation=representation,
                configuration=configuration, path=f"{name}.json", revision="r1",
                bounds="capacity 2", sha256=fingerprint(name))


def record(manifest, number, *names):
    cells, reviews = [], []
    for spec in manifest["models"]:
        if names and spec["id"] not in names:
            continue
        for req in manifest["requirements"]:
            ids = dict(model=spec["id"], requirement=req["id"])
            cells.append(dict(**ids, **{k: spec[k] for k in
                                       ("machine", "representation", "configuration",
                                        "bounds", "revision") if k in spec},
                              requirement_sha256=fingerprint(req), evidence_sha256=spec["sha256"],
                              status="Verified", adequacy="trigger-reached"))
            reviews.append(dict(**ids, status="Verified",
                                gates={k: dict(status="pass", reason="fixture") for k in GATE_ACTIONS}))
    return dict(run_id=number, gates=reviews,
                ledger=dict(schema="scout-campaign-result/1", component=manifest["component"],
                            manifest_sha256=fingerprint(manifest), cells=cells))


class Planner(unittest.TestCase):
    def setUp(self):
        self.m = dict(schema="scout-campaign/1", component="controlled workload",
                      models=[model("a"), model("b"), model("c", "server", "trace", "small")],
                      requirements=[dict(id="drain", statement="drains", reference="spec",
                                         formula=["eventually", "empty"])])

    def test_first_batch_diversifies_without_imagined_cartesian_product(self):
        summary = summarize(self.m, [])
        self.assertEqual(summary["coverage"]["declared"], 3)
        self.assertEqual(summary["coverage"]["missing"], 3)
        self.assertEqual(len(summary["dimensions"]), 4)
        self.assertEqual(summary["dimensions"]["machine"][0]["declared"], 2)
        self.assertEqual(prioritize(self.m, [], 2)["selected"], ["a", "c"])
        self.m["models"].reverse()
        self.assertEqual(prioritize(self.m, [], 2)["selected"], ["a", "c"])

    def test_real_portable_ledger_and_unlabeled_models(self):
        path = Path(__file__).parents[1] / "examples/requirements/campaign.json"
        spec = json.loads(path.read_bytes())
        run = dict(run_id=1, ledger=execute(path, ["drain"], backend="portable"), gates=[])
        summary = summarize(spec, [run])
        self.assertEqual(summary["coverage"]["current"], 2)
        self.assertEqual(summary["coverage"]["all_gates_pass"], 0)
        self.assertIsNone(summary["dimensions"]["configuration"][0]["value"])
        self.assertEqual(prioritize(spec, [run], 1)["selected"], ["stalled"])

    def test_history_uses_latest_record_for_each_pair_and_scope(self):
        history = [record(self.m, 1), record(self.m, 2, "a")]
        self.m["models"][0]["configuration"] = "large"
        self.m["models"][1]["revision"] = "r2"
        summary = summarize(self.m, history)
        self.assertEqual(summary["coverage"]["stale"], 2)
        a, b, c = summary["cells"]
        self.assertEqual(a["changed"], ["configuration"])
        self.assertEqual(b["changed"], ["revision"])
        self.assertEqual(c["reasons"], ["review-outdated"])
        self.assertEqual(c["status"], "Verified")
        self.assertEqual(summary["coverage"]["all_gates_pass"], 0)
        self.assertEqual(prioritize(self.m, history, 2)["selected"], ["b", "a"])
        self.m["component"] = "other"
        self.assertEqual(summarize(self.m, history)["coverage"]["stale"], 3)

    def test_equal_digest_cannot_hide_changed_bounds_machine_or_representation(self):
        history = [record(self.m, 1)]
        for field in ("machine", "representation", "configuration", "bounds", "sha256"):
            with self.subTest(field=field):
                spec = copy.deepcopy(self.m)
                spec["models"][0][field] = "1" * 64
                self.assertEqual(summarize(spec, history)["cells"][0]["changed"], [field])

    def test_new_and_edited_claims(self):
        history = [record(self.m, 1)]
        self.m["requirements"][0]["statement"] = "returns to idle"
        self.m["requirements"].append(dict(self.m["requirements"][0], id="new"))
        counts = summarize(self.m, history)["coverage"]
        self.assertEqual((counts["stale"], counts["missing"], counts["verified"]), (3, 3, 0))
        self.assertEqual(prioritize(self.m, history, 1)["ranking"][0]["untested"], 2)

    def test_no_blind_repeat_and_no_starvation(self):
        history = [record(self.m, 1)]
        for review in history[0]["gates"]:
            review["gates"]["negative_control"]["status"] = "unknown"
        for i, name in enumerate(("a", "b", "c")):
            plan = prioritize(self.m, history, 1)
            self.assertEqual(plan["selected"], [name])
            followup = record(self.m, i + 2, plan["selected"][0])
            followup["gates"][0]["gates"]["negative_control"]["status"] = "unknown"
            history.append(followup)
        self.assertEqual(prioritize(self.m, history, 100)["selected"], [])
        actions = summarize(self.m, history)["next_experiments"]
        self.assertTrue(all(row["paused"] for row in actions))
        self.assertIn("matched control", actions[0]["actions"][0])
        self.m["models"][0]["revision"] = "new"
        self.assertEqual(prioritize(self.m, history, 1)["selected"], ["a"])

    def test_missing_gates_unexercised_and_inconclusive(self):
        run = record(self.m, 1)
        del run["gates"][0]["gates"]["backend_agreement"]
        cells = run["ledger"]["cells"]
        cells[0]["adequacy"] = "unexercised"
        cells[1]["status"] = run["gates"][1]["status"] = "Inconclusive"
        summary = summarize(self.m, [run])
        self.assertEqual(summary["cells"][0]["reasons"], ["unexercised", "backend_agreement:unknown"])
        self.assertEqual(summary["coverage"]["inconclusive"], 1)
        self.assertEqual(summary["coverage"]["needs_attention"], 2)
        self.assertEqual(set(prioritize(self.m, [run], 3)["selected"]), {"a", "b"})

    def test_control_first_and_stale_attestations_do_not_block_renewal(self):
        history = [record(self.m, 1)]
        history[0]["gates"][0]["gates"]["assumptions"]["status"] = "unknown"
        history[0]["gates"][1]["gates"]["negative_control"]["status"] = "unknown"
        self.assertEqual(prioritize(self.m, history, 1)["selected"], ["b"])
        history.append(record(self.m, 2))
        self.m["models"][0]["path"] = "moved.json"
        self.assertEqual(len(prioritize(self.m, history, 3)["selected"]), 3)

    def test_opposing_raw_verdicts_remain_visible(self):
        first, last = record(self.m, 1), record(self.m, 2)
        first["ledger"]["cells"][1]["status"] = first["gates"][1]["status"] = "Violated"
        summary = summarize(self.m, [first, last])
        self.assertEqual(summary["cells"][1]["reasons"], ["conflict"])
        self.assertEqual(prioritize(self.m, [first, last], 3)["selected"], ["b"])

    def test_raw_violations_survive_unknown_or_stale_reviews(self):
        run = record(self.m, 1)
        run["ledger"]["cells"][0]["status"] = "Violated"
        run["gates"][0].update(raw_status="Violated", status="Inconclusive")
        run["gates"][0]["gates"]["fidelity"]["status"] = "unknown"
        report = summarize(self.m, [run])
        self.assertEqual(report["cells"][0]["status"], "Violated")
        self.assertEqual(report["cells"][0]["gated_status"], "Inconclusive")
        self.assertEqual(report["coverage"]["violated"], 1)
        self.assertEqual(report["coverage"]["gated_violated"], 0)
        self.assertEqual(report["coverage"]["gated_verified"], 2)
        self.m["models"][2]["path"] = "elsewhere.json"
        summary = summarize(self.m, [run])
        self.assertEqual(summary["coverage"]["violated"], 1)
        self.assertEqual(summary["coverage"]["gated_inconclusive"], 3)

    def test_invalid_budget_duplicate_and_orphan_records(self):
        for value in (0, -1, False, 1.25):
            with self.assertRaises(ValueError):
                prioritize(self.m, [], value)
        run = record(self.m, 1)
        with self.assertRaises(ValueError):
            summarize(self.m, [run, run])
        run["gates"][0]["model"] = "other"
        with self.assertRaises(ValueError):
            summarize(self.m, [run])
        run["gates"] = []
        run["ledger"]["cells"].append(run["ledger"]["cells"][0])
        with self.assertRaises(ValueError):
            summarize(self.m, [run])

    def test_unchanged_clean_history_is_not_rerun(self):
        history = [record(self.m, 1)]
        snapshot = copy.deepcopy(history)
        self.assertEqual(prioritize(self.m, history, 100)["selected"], [])
        report = summarize(self.m, history)
        self.assertEqual(report["coverage"]["all_gates_pass"], 3)
        self.assertEqual(report["next_experiments"], [])
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(history, snapshot)
