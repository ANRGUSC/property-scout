"""Inventory tests use only local, explicitly selected finite graphs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout.adapters import fingerprint
from scout.campaign import formula, plan
from scout.discovery import inventory


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "campaign.json"
        self.graph = dict(
            format="scout/1", initial=[0], mode="Terminal",
            atoms=dict(on="state", stable="state", absent="state", busy="state",
                       flip="step", reset="step", missing="step"),
            rows=[
                dict(truth=["stable"], actions=[
                    dict(name="same", to=1, truth=["flip"]),
                    dict(name="same", to=0, truth=[])]),
                dict(truth=["stable", "on", "busy"], actions=[
                    dict(name="clear", to=0, truth=["reset"])]),
            ])
        self.manifest = {
            "schema": "scout-campaign/1", "component": "toggle",
            "models": [dict(id="selected", path="graph.json", revision="1",
                            bounds="two states", sha256=""),
                       dict(id="ignored", path="missing.json", revision="2",
                            bounds="two states", sha256="")],
            "requirements": [
                dict(id="persist", reference="notes#stable", statement="stable is preserved",
                     formula=["always", "stable"], trigger="missing",
                     fairness=[dict(step="flip", strong=False)]),
                dict(id="restore", reference="notes#restore", statement="absent can be reached",
                     formula="absent", kind="recover"),
            ],
        }
        self.save()

    def save(self):
        (self.path.parent / "graph.json").write_text(json.dumps(self.graph))
        self.manifest["models"][0]["sha256"] = fingerprint(self.graph)
        self.path.write_text(json.dumps(self.manifest))

    def test_approval_and_bindings(self):
        before = self.path.read_bytes()
        with patch("scout.campaign.run") as native, patch("scout.portable.run") as portable:
            report = inventory(self.path, ["selected"])
            native.assert_not_called()
            portable.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(report, inventory(self.path, ["selected"]))
        self.assertEqual([m["id"] for m in report["models"]], ["selected"])
        axes = report["dimensions"]
        self.assertEqual(axes["configuration"],
                         [dict(label="selected", defaulted=True, models=["selected"])])
        self.assertEqual(axes["requirements"][0]["reference"], "notes#stable")
        self.assertEqual(axes["requirements"][0]["observables"], ["stable"])
        selected = report["models"][0]
        facts = {o["atom"]: o for o in selected["observables"]}
        self.assertEqual(facts["stable"]["formulas"], ["persist"])
        self.assertEqual(facts["missing"]["triggers"], ["persist"])
        self.assertEqual(facts["flip"]["fairness"], ["persist"])
        self.assertEqual(facts["flip"]["formulas"], [])
        self.assertEqual((facts["flip"]["hits"], facts["flip"]["positions"]), (1, 3))
        with self.assertRaisesRegex(ValueError, "approval"):
            inventory(self.path, [])
        self.manifest["models"][0]["sha256"] = "0" * 64
        self.path.write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, "digest"):
            inventory(self.path, ["selected"])

    def test_machine_and_representation_grouping(self):
        second = self.manifest["models"][1]
        second.update(self.manifest["models"][0], id="other")
        self.save()
        # Supply normalized labels at the plan boundary.
        manifest, selected = plan(self.path, ["selected", "other"])
        for name, spec, *_ in selected:
            spec.update(machine="timer", representation="snapshot", configuration=name)
        with patch("scout.discovery.plan", return_value=(manifest, selected)):
            report = inventory(self.path, ["selected", "other"])
        axes = report["dimensions"]
        self.assertEqual(axes["machine"], [
            dict(label="timer", defaulted=False, models=["selected", "other"])])
        self.assertEqual(len(axes["representation"]), 1)
        self.assertEqual(len(axes["configuration"]), 2)
        self.assertIn("no-negative-control-confirmed", {g["issue"] for g in report["gaps"]})

    def test_gaps_and_review_only_candidates(self):
        result = inventory(self.path, ["selected"])
        issues = {gap["issue"] for gap in result["gaps"]}
        self.assertTrue({"constant-on-recorded-positions", "unbound-action",
                         "observable-without-property", "event-without-property",
                         "trigger-unreached", "goal-unreached"} <= issues)
        gap = next(g for g in result["gaps"] if g["issue"] == "unbound-action")
        self.assertEqual(gap["edges"], 1)
        self.assertEqual(gap["example"], dict(state=0, slot=1))
        candidates = result["candidates"]
        self.assertTrue(all(c["status"] == "review-only" for c in candidates))
        self.assertTrue(all("reference" not in c and "id" not in c for c in candidates))
        for candidate in candidates:
            formula(candidate["formula"], self.graph["atoms"])
        proposals = [c["formula"] for c in candidates]
        self.assertIn(["always", ["implies", "flip", ["next", "busy"]]], proposals)
        self.assertIn(["always", ["implies", "reset", ["next", ["not", "busy"]]]], proposals)
        self.assertIn("on", proposals)
        self.assertNotIn("absent", proposals)

    def test_effect_must_hold_on_every_matching_edge(self):
        self.graph["rows"][0]["actions"][1]["truth"] = ["flip"]
        self.save()
        candidates = inventory(self.path, ["selected"])["candidates"]
        self.assertFalse(any(c.get("trigger") == "flip" for c in candidates))

    def test_no_real_steps_and_direct_goal(self):
        self.graph["rows"] = [dict(truth=[], actions=[])]
        self.graph["mode"] = "Tlc"
        self.manifest["requirements"][0]["formula"] = ["always", [
            "implies", "missing", ["eventually", "on"]]]
        self.save()
        result = inventory(self.path, ["selected"])
        self.assertEqual(result["models"][0]["edges"], 0)
        self.assertFalse(result["candidates"])
        self.assertIn(dict(model="selected", issue="goal-unreached", requirement="persist",
                           atom="on"), result["gaps"])
        self.assertIn(dict(model="selected", issue="no-real-steps", atom="flip"), result["gaps"])

    def test_candidate_bound_keeps_all_gaps(self):
        for i in range(60):
            name = f"pending{i}"
            self.graph["atoms"][name] = "state"
            self.graph["rows"][1]["truth"].append(name)
        self.save()
        report = inventory(self.path, ["selected"])
        self.assertEqual(len(report["candidates"]), 8)
        self.assertEqual(len(report["models"][0]["observables"]), len(self.graph["atoms"]))
        self.assertIn(dict(model="selected", issue="observable-without-property",
                           atom="pending59"), report["gaps"])
