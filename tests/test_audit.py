import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scout import campaign
from scout.audit import audit


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source = Path(__file__).resolve().parents[1] / "examples/requirements"
        self.root = Path(shutil.copytree(source, Path(tmp.name) / "campaign"))
        self.path = self.root / "campaign.json"
        self.models = ["stalled", "drain"]
        self.ledger = campaign.execute(self.path, self.models, backend="portable", coverage=True)

    def check(self, ledger):
        return audit(self.path, ledger, self.models)

    def test_offline_replay_and_summary(self):
        with patch("scout.campaign.run", side_effect=AssertionError), \
                patch("scout.portable.run", side_effect=AssertionError):
            report = audit(self.path, json.loads(json.dumps(self.ledger)), self.models[::-1])
        self.assertFalse(report["legacy"])
        self.assertEqual(report["verdicts"], dict(Verified=3, Violated=1, Inconclusive=0))
        self.assertEqual(report["violations_replayed"], 1)
        self.assertEqual(report["coverage_violations_replayed"], 6)
        self.assertIn("does not authenticate", report["scope"])

    def test_inputs_and_selection(self):
        for selection in ([], ["stalled"], ["drain", "drain"]):
            with self.assertRaises(ValueError):
                audit(self.path, self.ledger, selection)
        path = self.root / "drain.json"
        path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "digest changed"):
            self.check(self.ledger)

    def test_inconsistent_claims_results_and_summaries(self):
        changes = [
            ("component", "other"), ("manifest_sha256", "1" * 64),
            ("review_queue", []), ("comparisons", []), ("cells", self.ledger["cells"][1:]),
            ("cells", self.ledger["cells"] * 2), ("engine_sha256", None),
            ("cells", 0, "requirement_sha256", "1" * 64), ("cells", 0, "graph_states", 1),
            ("cells", 0, "graph_sha256", "1" * 64), ("cells", 0, "evidence_sha256", "1" * 64),
            ("cells", 0, "kind", "recover"), ("cells", 0, "statement", "other"),
            ("cells", 0, "formula", "empty"), ("cells", 0, "bounds", "new bound"),
            ("cells", 0, "trigger", "stopped"), ("cells", 0, "fairness", [{}]),
            ("cells", 0, "exposure", 91), ("cells", 0, "adequacy", "unexercised"),
            ("cells", 0, "result", "verdict", "Verified"), ("cells", 0, "trace", None),
            ("cells", 0, "result", "trace", "start", 1),
            ("cells", 0, "trace", "prefix", 0, "formula_holds", 0),
            ("cells", 1, "result", "trace", {}), ("cells", 1, "coverage", "probes", []),
            ("cells", 1, "coverage", "probes", 0, "path", [99]),
            ("cells", 1, "coverage", "probes", 0, "result", "trace", "start", 1),
        ]
        for *path, field, value in changes:
            ledger = copy.deepcopy(self.ledger)
            record = ledger
            for key in path:
                record = record[key]
            record[field] = value
            with self.subTest(path=path, field=field), self.assertRaises(ValueError):
                self.check(ledger)

    def test_mixed_claims_fairness_and_traps(self):
        manifest = json.loads(self.path.read_text())
        manifest["requirements"][0]["fairness"] = [dict(step="stop", strong=False)]
        manifest["requirements"].append(dict(id="possible", reference="demo", statement="Can empty",
                                              kind="recover", formula="empty"))
        self.path.write_text(json.dumps(manifest))
        ledger = campaign.execute(self.path, self.models, backend="portable", coverage=True)
        self.assertEqual(self.check(ledger)["violations_replayed"], 2)
        ledger["cells"][2]["result"]["trap_states"] = 0
        with self.assertRaisesRegex(ValueError, "trap_states"):
            self.check(ledger)

    def test_abstentions_require_reason(self):
        ledger = campaign.execute(self.path, self.models, backend="portable", product_limit=1)
        self.assertGreater(self.check(ledger)["verdicts"]["Inconclusive"], 0)
        cell = next(c for c in ledger["cells"] if c["status"] == "Inconclusive")
        cell["result"]["reason"] = ""
        with self.assertRaises(ValueError):
            self.check(ledger)

    def test_cross_check_and_legacy_native_format(self):
        # Simulate the native protocol shape without requiring binaries.
        with patch("scout.campaign.run", side_effect=campaign.portable.run), \
                patch("scout.campaign.engine_identity", return_value="a" * 64):
            ledger = campaign.execute(self.path, self.models, cross_check=True)
        self.assertEqual(self.check(ledger)["cross_check_violations_replayed"], 1)
        ledger["cells"][0]["cross_check"]["trace"]["start"] = 1
        with self.assertRaises(ValueError):
            self.check(ledger)
        for cell in ledger["cells"]:
            for key in ("cross_check", "kind", "trigger", "formula", "fairness", "trace"):
                cell.pop(key, None)
        self.assertTrue(self.check(ledger)["legacy"])
        ledger["cells"][0]["result"]["trace"]["start"] = 1
        with self.assertRaises(ValueError):
            self.check(ledger)

    def test_depth_limit_allows_strengthened_probe(self):
        manifest = json.loads(self.path.read_text())
        claim = manifest["requirements"][0]
        formula = "empty"
        for _ in range(48):
            formula = ["not", formula]
        claim["formula"] = formula
        self.path.write_text(json.dumps(manifest))
        ledger = campaign.execute(self.path, self.models, backend="portable", coverage=True)
        self.assertEqual(self.check(ledger)["coverage_violations_replayed"], 6)

    def test_fair_trigger_witness_required_for_confirmed_exposure(self):
        manifest = json.loads(self.path.read_text())
        manifest["requirements"][0]["fairness"] = [dict(step="stop", strong=True)]
        self.path.write_text(json.dumps(manifest))
        report = campaign.execute(self.path, self.models, backend="portable", coverage=True)
        self.assertEqual(self.check(report)["fair_exposures_replayed"], 2)
        cell = report["cells"][0]
        self.assertEqual(cell["adequacy"], "trigger-reached")
        self.assertEqual(cell["fair_exposure"]["verdict"], "Violated")
        cell.pop("fair_exposure")
        with self.assertRaisesRegex(ValueError, "adequacy"):
            self.check(report)

    def test_fair_claim_without_trigger_needs_no_exposure_witness(self):
        spec = json.loads(self.path.read_bytes())
        claim = spec["requirements"][0]
        claim.pop("trigger")
        claim["fairness"] = [dict(step="stop", strong=False)]
        self.path.write_text(json.dumps(spec))
        ledger = campaign.execute(self.path, self.models, backend="portable", coverage=True)
        self.assertEqual(self.check(ledger)["fair_exposures_replayed"], 0)
        self.assertEqual(ledger["cells"][0]["adequacy"], "no-trigger-declared")
