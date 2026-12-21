"""Exercise paired assurance on retained finite-model project runs."""

import argparse
from copy import deepcopy
import io
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.lru_cache import build, fidelity
from scout import assurance, project
from scout.adapters import fingerprint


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


    def test_bad_receipt_documents(self):
        path = self.root / "receipt.json"
        for text in ('{"schema": "x", "schema": "y"}', 'null', '[]'):
            path.write_text(text)
            with self.assertRaises(ValueError):
                assurance._read(path)

    def test_different_bounds_and_identical_graphs_rejected(self):
        manifest = json.loads(QUEUE.read_text())
        for spec in manifest["models"]:
            (self.root / spec["path"]).write_bytes((QUEUE.parent / spec["path"]).read_bytes())
        path = self.root / "campaign.json"
        baseline, control = manifest["models"]
        control["bounds"] += " changed"
        path.write_text(json.dumps(manifest))
        project.register(self.db, path, MODELS)
        with self.assertRaisesRegex(ValueError, "bounds"):
            self.assess(self.run_models())
        for field in ("bounds", "sha256", "path"):
            control[field] = baseline[field]
        path.write_text(json.dumps(manifest))
        project.register(self.db, path, MODELS)
        with self.assertRaisesRegex(ValueError, "identical"):
            self.assess(self.run_models())

    def test_trigger_must_share_an_execution_with_violation(self):
        models = []
        for name in MODELS:
            graph = dict(format="scout/1", mode="Terminal", initial=[0],
                         atoms={"ping": "step", "ok": "state"}, rows=[
                             dict(truth=["ok"], actions=[dict(name="ping", truth=["ping"], to=1),
                                                        dict(name="other", truth=[], to=2)]),
                             dict(truth=["ok"], actions=[]),
                             dict(truth=["ok"] if name == "drain" else [], actions=[]),
                         ])
            filename = f"{name}.json"
            (self.root / filename).write_text(json.dumps(graph))
            models.append(dict(id=name, path=filename, revision=name, bounds="one choice",
                               sha256=fingerprint(graph)))
        claim = dict(id="always-ok", statement="Always ok.", reference="example",
                     formula=["always", "ok"], trigger="ping")
        path = self.root / "toy.json"
        path.write_text(json.dumps(dict(schema="scout-campaign/1", component="fork",
                                        models=models, requirements=[claim])))
        with project.connect(self.root / "fork.db", create=True) as db:
            project.register(db, path, MODELS)
            run = project.run(db, MODELS, reviews=[], backend="portable",
                              seconds=90, product_limit=100000)
            data = assurance.assess(db, run["run_id"], "drain", claim["id"], "stalled")
        self.assertEqual(data["flip"], "pass")
        self.assertEqual(data["control"]["trigger_witness"]["status"], "pass")
        self.assertEqual(data["control"]["checks"]["trigger_on_violation"], "fail")
        self.assertEqual(data["status"], "fail")


def native_available():
    home = Path(os.environ.get("SR_HOME", QUEUE.parents[3] / "stateright-frontends"))
    return ((home / "tools/evidence.py").is_file()
            and shutil.which(os.environ.get("SCOUT_ENGINE", "stateright-engine"))
            and shutil.which(os.environ.get("SCOUT_UPSTREAM", "stateright-upstream")))


class CacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = fidelity.cache()
        cls.control = fidelity.cache(False)

    def run_cache(self, backend):
        root = Path(self.enterContext(TemporaryDirectory()))
        db = self.enterContext(project.connect(root / "cache.db", create=True))
        build.write(root / "models")
        selected = ["lru", "fifo"]
        project.register(db, root / "models/campaign.json", selected)
        run = project.run(db, selected, reviews=[], backend=backend,
                          seconds=90, product_limit=100000)
        return db, run["run_id"]

    def test_cache_evidence_and_receipt_binding(self):
        db, run_id = self.run_cache("portable")
        args = db, run_id, "lru", "eviction", "fifo"
        data = assurance.assess(*args, fidelity=self.baseline, control_fidelity=self.control)
        self.assertEqual(data["status"], "unknown")
        self.assertEqual(data["observed_difference"]["path"], ["read:" + k for k in "ABAC"])
        events = data["observed_difference"]["changes"]["event"]
        self.assertEqual(events["baseline"]["victim"], "B")
        self.assertEqual(events["control"]["victim"], "A")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            assurance.assess(*args, fidelity=self.control)
        shallow = assurance.assess(*args, fidelity=fidelity.cache(depth=1),
                                   control_fidelity=self.control)
        self.assertEqual(shallow["baseline"]["checks"]["history"], "unknown")
        self.assertIsNone(shallow["observed_difference"])

    @unittest.skipUnless(native_available(), "requires both native engines and Frontends")
    def test_dual_checks_pass_without_review_promotion(self):
        db, run_id = self.run_cache("dual")
        data = assurance.assess(db, run_id, "lru", "eviction", "fifo",
                                fidelity=self.baseline, control_fidelity=self.control)
        self.assertEqual(data["status"], "pass")
        self.assertTrue(all(row["status"] == "Inconclusive"
                            for row in project.get_run(db, run_id)["gates"]))
