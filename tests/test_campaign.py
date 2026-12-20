import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scout.adapters import fingerprint
from scout.campaign import compare_ledgers, execute


class Campaign(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        engine = patch("scout.campaign.engine_identity", return_value="0" * 64)
        engine.start()
        self.addCleanup(engine.stop)
        self.root = Path(tmp.name)
        self.path = self.root / "campaign.json"
        self.graph = {"format": "scout/1", "mode": "Terminal", "initial": [0],
                      "atoms": {"ready": "state", "start": "step"},
                      "rows": [{"truth": ["ready"], "actions": [
                          {"to": 0, "name": "wait", "truth": []}]}]}
        self.m = {"schema": "scout-campaign/1", "component": "unit fixture",
                  "requirements": [
                      {"id": "finishes", "reference": "requirements.md#finish",
                       "statement": "Every start is followed by a ready state.",
                       "formula": ["always", ["implies", "start", ["eventually", "ready"]]],
                       "trigger": "start"}],
                  "models": [
                      {"id": "selected", "path": "graph.json", "revision": "fixture/1",
                       "bounds": "one state", "sha256": fingerprint(self.graph)},
                      {"id": "other", "path": "absent.json", "revision": "fixture/2",
                       "bounds": "two states", "sha256": fingerprint(self.graph)}]}
        (self.root / "graph.json").write_text(json.dumps(self.graph))
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.m))

    @staticmethod
    def backend(g, jobs, **options):
        return {job: {"verdict": "Verified"} for job in jobs}

    @patch("scout.campaign.run", side_effect=backend)
    def test_explicit_approval_and_vacuity(self, mock):
        report = execute(self.path, ["selected"])
        self.assertEqual(report["cells"][0]["exposure"], 0)
        self.assertEqual(report["cells"][0]["adequacy"], "unexercised")
        self.assertEqual(report["review_queue"][0]["reason"], "unexercised")
        self.assertEqual(len(report["cells"]), 1)
        mock.assert_called_once()

    @patch("scout.campaign.run")
    def test_prevalidation_before_any_run(self, mock):
        with self.assertRaisesRegex(ValueError, "not a local input"):
            execute(self.path, ["selected", "other"])
        mock.assert_not_called()

    @patch("scout.campaign.run")
    def test_changed_input_and_modified_formula_reject(self, mock):
        change = copy.deepcopy(self.graph)
        change["rows"][0]["truth"] = []
        (self.root / "graph.json").write_text(json.dumps(change))
        with self.assertRaisesRegex(ValueError, "digest changed"):
            execute(self.path, ["selected"])
        self.m["models"][0]["sha256"] = fingerprint(change)
        self.m["requirements"][0]["formula"] = ["always", "unmapped"]
        self.save()
        with self.assertRaisesRegex(ValueError, "unknown observable"):
            execute(self.path, ["selected"])
        mock.assert_not_called()

    @patch("scout.campaign.run")
    def test_graph_schema_rejects_bad_valuation(self, mock):
        self.graph["rows"][0]["truth"] = ["start"]
        (self.root / "graph.json").write_text(json.dumps(self.graph))
        self.m["models"][0]["sha256"] = fingerprint(self.graph)
        self.save()
        with self.assertRaisesRegex(ValueError, "declared state atom"):
            execute(self.path, ["selected"])
        mock.assert_not_called()

    @patch("scout.campaign.run")
    def test_escape_and_missing_approval_reject(self, mock):
        with self.assertRaisesRegex(ValueError, "explicit"):
            execute(self.path, [])
        self.m["models"][0]["path"] = "../outside.json"
        self.save()
        with self.assertRaisesRegex(ValueError, "relative paths"):
            execute(self.path, ["selected"])
        mock.assert_not_called()

    @patch("scout.campaign.run", side_effect=backend)
    def test_mismatched_bounds_not_equivalence(self, mock):
        self.m["models"][1]["path"] = "graph.json"
        self.save()
        report = execute(self.path, ["selected", "other"])
        row = report["comparisons"][0]
        self.assertFalse(row["same_declared_bounds"])
        self.assertTrue(row["same_observed_verdict"])
        self.assertEqual(row["model_equivalence"], "not established")

    @patch("scout.campaign.run", side_effect=backend)
    def test_regression_needs_matched_claim_scope_and_exposed_baseline(self, mock):
        a = execute(self.path, ["selected"])
        b = copy.deepcopy(a)
        def outcome():
            return compare_ledgers(a, b)["changes"][0]["change"]
        self.assertEqual(outcome(), "unchanged")
        b["cells"][0]["status"] = "Violated"
        self.assertEqual(outcome(), "new-violation-baseline-exposure-unconfirmed")
        a["cells"][0]["adequacy"] = "trigger-reached"
        self.assertEqual(outcome(), "new-violation")
        b["cells"][0]["requirement_sha256"] = "modified"
        self.assertEqual(outcome(), "claim-or-model-scope-changed")
        b["engine_sha256"] = "modified"
        self.assertEqual(outcome(), "checker-or-limits-changed")
