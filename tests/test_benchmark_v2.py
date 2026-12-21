import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.v2 import fixtures, measure, suite
from scout.adapters import fingerprint
from scout.audit import audit


class FrozenBenchmark(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-m", "evaluation.v2", *args],
                                text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return result.stdout

    def test_freeze_topologies_controls_and_splits(self):
        frozen = suite.verify()
        dev = {m.name for m in fixtures.machine_set("dev")}
        heldout = {m.name for m in fixtures.machine_set("heldout")}
        self.assertEqual(len(heldout), 4)
        self.assertFalse(dev & heldout)
        self.assertEqual(dev | heldout, set(frozen))
        self.assertEqual({frozen[name]["family"] for name in heldout},
                         {"home", "media", "travel", "work"})
        topologies = set()
        for machine in fixtures.MACHINES:
            graph = fixtures.packet(machine, "reference")
            topologies.add(tuple(tuple(edge["to"] for edge in row["actions"])
                                 for row in graph["rows"]))
            manifest, models = fixtures.task(machine)
            self.assertEqual(len({fingerprint(g) for g in models.values()}), 5)
            for requirement in manifest["requirements"]:
                if "trigger" in requirement:
                    for g in models.values():
                        self.assertTrue(any(requirement["trigger"] in action["truth"]
                                            for row in g["rows"] for action in row["actions"]))
        self.assertEqual(len(topologies), 20)

    def test_freeze_rejects_changed_answers_and_split(self):
        changed = self.root / "frozen.json"
        changed.write_text(suite.FROZEN_PATH.read_text().replace("Verified", "Violated", 1))
        with patch.object(suite, "FROZEN_PATH", changed), self.assertRaisesRegex(ValueError, "freeze"):
            suite.verify()
        with patch.object(fixtures, "HELDOUT", set()), self.assertRaisesRegex(ValueError, "split"):
            suite.verify()

    def test_blind_export_and_separate_charters(self):
        public, keys = self.root / "public", self.root / "keys"
        self.cli("export", public, "--split", "heldout")
        self.cli("charters", keys, "--split", "heldout")
        frozen = suite.verify()
        self.assertEqual({path.name for path in public.iterdir()}, fixtures.HELDOUT)
        for path in public.iterdir():
            manifest = json.loads((path / "campaign.json").read_bytes())
            files = {"campaign.json", "contract.md"} | {m["path"] for m in manifest["models"]}
            self.assertEqual({p.name for p in path.iterdir()}, files)
            for file in path.iterdir():
                self.assertNotRegex(file.read_text(), "Verified|Violated|expected")
            expected = frozen[path.name]["expected"]
            charter = json.loads((keys / path.name / "charter.json").read_bytes())
            pins = {r["id"]: fingerprint(r) for r in manifest["requirements"]}
            self.assertEqual(len(charter["targets"]), 15)
            for target in charter["targets"]:
                claim = target["requirement"]
                self.assertEqual(target["requirement_sha256"], pins[claim])
                self.assertEqual(target["expected"], expected[target["model"]][claim])
                if target["expected"] == "Violated":
                    self.assertTrue(target["reason"])
        self.cli("charters", public, expected=2)

    def test_full_portable_against_recorded_run_and_raw_evidence(self):
        evidence = self.root / "raw"
        result = json.loads(self.cli("run", "--evidence", evidence))
        recorded = json.loads(suite.FROZEN_PATH.with_name("results.json").read_bytes())
        self.assertTrue(result["passed"])
        self.assertEqual(result["scenarios"], 100)
        self.assertEqual(result["equivalent_pairs_checked"], 20)
        self.assertEqual(result["arms"]["portable"], recorded["arms"]["portable"])
        self.assertEqual(result["arms"]["portable"]["verdicts"], {"Verified": 220, "Violated": 80})
        machine = evidence / "print"
        ledger = json.loads((machine / "portable.json").read_bytes())
        report = audit(machine / "campaign.json", ledger, list(fixtures.assignments(fixtures.MACHINES[0])))
        self.assertEqual(report["violations_replayed"], 4)

    def test_rejects_duplicate_missing_and_inconclusive_secondary(self):
        machine = fixtures.MACHINES[0]
        expected = {"case1": {"post": "Verified"}}
        cell = dict(model="case1", requirement="post", status="Verified",
                    cross_check=dict(status="Inconclusive"))
        for malformed in ([], [cell, cell]):
            with self.assertRaises(ValueError):
                measure._record([], machine, "dual", malformed, expected)
        rows = []
        measure._record(rows, machine, "dual", [cell], expected)
        self.assertEqual(len(measure._score(rows)["mismatches"]), 1)

    def test_native_client_rejects_broken_witness(self):
        manifest, graphs = fixtures.task(fixtures.MACHINES[0])

        def bad_engine(graph, jobs, **kwargs):
            return {job: dict(verdict="Violated", trace={}) for job in jobs}

        with patch("scout.engine.run", side_effect=bad_engine), self.assertRaises(ValueError):
            measure.direct(manifest, graphs)

    def test_paired_pilot_score_requires_every_decision_once(self):
        rows = [dict(machine=machine, model=model, requirement=claim, status=status)
                for machine, task in suite.verify().items() if task["split"] == "heldout"
                for model, claims in task["expected"].items() for claim, status in claims.items()]
        perfect, partial = self.root / "perfect", self.root / "partial"
        perfect.write_text(json.dumps(rows))

        def run(submission, code):
            partial.write_text(json.dumps(submission))
            result = subprocess.run([sys.executable, "-m", "evaluation.v2.score",
                                     perfect, partial, perfect, perfect],
                                    text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, code, result.stderr)
            if code != 2:
                return json.loads(result.stdout)

        self.assertTrue(run(rows, 0)["passed"])
        rows.pop()
        rows[0]["status"] = "Inconclusive"
        rows[1]["status"] = "Verified" if rows[1]["status"] == "Violated" else "Violated"
        result = run(rows, 1)
        self.assertEqual(result["arms"]["B"], dict(correct=57, incorrect=1, missing=1, inconclusive=1))
        self.assertEqual(len(result["mismatches"]), 3)
        run(rows + [rows[0]], 2)
        run([dict(rows[0], machine="unknown")], 2)
        run([dict(rows[0], status="unknown")], 2)
