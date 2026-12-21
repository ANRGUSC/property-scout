"""Exercise paired assurance on retained finite-model project runs."""

import argparse
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout import assurance, project


QUEUE = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"
MODELS = ["drain", "stalled"]
CLAIM = "drains-after-stop"


class AssuranceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.database = self.root / "queue.db"
        with project.connect(self.database, create=True) as db:
            project.register(db, QUEUE, MODELS)
        self.db = self.enterContext(project.connect(self.database))

    def run_models(self, selected=MODELS, backend="portable"):
        return project.run(self.db, selected, reviews=[], backend=backend,
                           seconds=90, product_limit=100000)["run_id"]

    def assess(self, run_id, requirement=CLAIM, **kwargs):
        return assurance.assess(self.db, run_id, "drain", requirement, "stalled", **kwargs)

    def test_exact_contract_flip_and_witnesses(self):
        run_id = self.run_models()
        before = project.get_run(self.db, run_id)
        report = self.assess(run_id)
        self.assertEqual(report["flip"], "pass")
        self.assertEqual(report["status"], "unknown")
        for side in ("baseline", "control"):
            row = report[side]
            self.assertEqual(row["checks"]["backend_agreement"], "unknown")
            self.assertEqual(row["checks"]["history"], "unknown")
            trace = row["trigger_witness"]["trace"]
            self.assertTrue(trace["cycle"])
            self.assertTrue(any("stop" in h["step_truth"] for h in trace["prefix"] + trace["cycle"]))
        self.assertEqual(report["control"]["triggered_violation"]["status"], "pass")
        self.assertEqual(project.get_run(self.db, run_id), before)
        self.assertEqual(self.assess(run_id, "never-reopens")["flip"], "fail")
        self.assertEqual(assurance.assess(self.db, run_id, "stalled", CLAIM, "drain")["status"], "fail")

    def test_split_runs_replay_and_require_matching_version(self):
        first, second = self.run_models(["drain"]), self.run_models(["stalled"])
        with self.assertRaisesRegex(ValueError, "no stalled"):
            self.assess(first)
        self.assertEqual(self.assess(first, control_run_id=second)["flip"], "pass")
        self.expand()
        later = self.run_models(["stalled"])
        with self.assertRaisesRegex(ValueError, "version"):
            self.assess(first, control_run_id=later)

    def expand(self):
        manifest = json.loads(QUEUE.read_text())
        for spec in manifest["models"]:
            (self.root / spec["path"]).write_bytes((QUEUE.parent / spec["path"]).read_bytes())
        manifest["requirements"][0]["fairness"] = [{"step": "stop", "strong": True}]
        path = self.root / "campaign.json"
        path.write_text(json.dumps(manifest))
        project.register(self.db, path, MODELS)

    def test_strong_fairness_replayed(self):
        self.expand()
        data = self.assess(self.run_models())
        for side in ("baseline", "control"):
            witness = data[side]["trigger_witness"]
            self.assertEqual(witness["status"], "pass")
            self.assertIs(witness["trace"]["fairness"][0]["strong"], True)
        self.assertEqual(data["control"]["triggered_violation"]["trace"]["fairness"][0]["step"], "stop")

    def test_control_repeat_and_stored_decisions_are_reaudited(self):
        first, second = self.run_models(["drain"]), self.run_models(["stalled"])
        original = project.get_run(self.db, second)
        base = project.get_run(self.db, first)
        for key in ("ledger", "repeat", "audit", "repeat_audit", "repeated", "gates"):
            data = deepcopy(original)
            if key in ("ledger", "repeat"):
                data[key]["cells"][0]["result"]["trace"]["start"] = -1
            elif key in ("audit", "repeat_audit"):
                data[key]["cells"] = True
            elif key == "repeated":
                data[key] = 1
            else:
                data[key][0]["status"] = "Verified"
            with self.subTest(key=key), patch.object(project, "get_run", side_effect=[base, data]):
                with self.assertRaises(ValueError):
                    self.assess(first, control_run_id=second)

    def test_input_validation(self):
        run_id = self.run_models()
        for bad in (True, 0, "1", None):
            with self.assertRaises(ValueError):
                self.assess(bad)
        with self.assertRaises(ValueError):
            self.assess(run_id, "missing")
        with self.assertRaises(ValueError):
            assurance.assess(self.db, run_id, "drain", CLAIM, "drain")

    def test_cli_writes_before_failing_review_and_never_clobbers(self):
        run_id = self.run_models()
        self.db.commit()
        parser = argparse.ArgumentParser()
        assurance.register(parser.add_subparsers())
        dest = self.root / "report.json"
        args = parser.parse_args(["assure", str(self.database), "--run-id", str(run_id),
                                  "--model", "drain", "--control", "stalled",
                                  "--requirement", CLAIM, "-o", str(dest), "--fail-on-review"])
        for code in (1, 2):
            with patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as error:
                assurance.dispatch(args, parser)
            self.assertEqual(error.exception.code, code)
            self.assertEqual(json.loads(dest.read_text())["flip"], "pass")
