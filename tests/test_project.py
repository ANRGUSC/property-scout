"""End-to-end v2 tests use a fresh database and real portable checks."""

import copy
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout import project
from scout.__main__ import main
from scout.audit import audit
from scout.coverage import structural_warnings
from scout.gates import GATE_NAMES


class Project(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        src = Path(__file__).resolve().parents[1] / "examples/requirements"
        self.path = Path(shutil.copytree(src, self.root / "inputs")) / "campaign.json"
        self.db = self.root / "campaign.sqlite"
        self.approve = ("--model", "drain", "--model", "stalled")
        self.spec = json.loads(self.path.read_bytes())
        for entry in self.spec["models"]:
            entry.update(machine="worker", representation="explicit", configuration=entry["id"])
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.spec))

    def cli(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        actual = 0
        with patch.object(sys, "argv", ["scout", *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            try:
                main()
            except SystemExit as exc:
                actual = exc.code
        self.assertEqual(actual, code, (args, err.getvalue()))
        self.assertNotIn("Traceback", err.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else None

    def init(self):
        return self.cli("init", self.db, self.path, *self.approve)

    def test_frozen_snapshot_budget_and_recovery(self):
        self.assertEqual(self.init()["version"], 1)
        shutil.rmtree(self.path.parent)
        plan = self.cli("plan", self.db, "--budget", 1)
        first = self.cli("run", self.db, "--budget", 1, "--fail-on-review", code=1)
        self.assertTrue(first["repeated"])
        self.assertEqual(first["selected"], plan["selected"])
        second = self.cli("run", self.db, "--budget", 1)
        self.assertNotEqual(first["selected"], second["selected"])
        stats = self.cli("coverage", self.db)
        self.assertEqual(stats["coverage"]["current"], 4)
        self.assertEqual(stats["coverage"]["violated"], 1)
        self.assertEqual(stats["coverage"]["gated_inconclusive"], 4)
        self.assertEqual(stats["dimensions"]["machine"][0]["value"], "worker")
        self.assertEqual(len(self.cli("history", self.db)), 2)
        self.cli("export", self.db, "--run-id", 999, code=2)
        for run in (1, 2):
            data = self.cli("export", self.db, "--run-id", run)
            self.assertEqual(set(data["gates"][0]["gates"]), set(GATE_NAMES))
            target = self.root / f"{run}.html"
            self.cli("report", self.db, "--run-id", run, "-o", target)
            self.assertIn("Inconclusive", target.read_text())
            with project.connect(self.db) as db, project.mounted(db, data["version"]) as (_, path, _):
                for key in ("ledger", "repeat"):
                    self.assertEqual(audit(path, data[key], data["audit"]["models"])["cells"], 2)

    def test_expand_changes_scope_and_invalidates_reviews(self):
        self.init()
        self.cli("run", self.db, "--model", "drain")
        self.spec["models"][0]["configuration"] = "new scheduler"
        self.save()
        self.assertEqual(self.cli("expand", self.db, self.path, *self.approve)["version"], 2)
        self.cli("expand", self.db, self.path, *self.approve, code=2)
        self.assertEqual(self.cli("coverage", self.db)["coverage"]["stale"], 2)
        self.cli("run", self.db, "--model", "drain")
        diff = self.cli("regress", self.db, "--baseline", 1, "--fail-on-review", code=1)
        self.assertEqual({r["change"] for r in diff["changes"]}, {"claim-or-model-scope-changed"})
        self.assertEqual(self.cli("export", self.db, "--run-id", 1)["version"], 1)

    def test_invalid_inputs_do_not_clobber_or_commit(self):
        self.cli("init", self.db, self.path, "--model", "drain", code=2)
        self.assertFalse(self.db.exists())
        self.init()
        self.cli("init", self.db, self.path, *self.approve, code=2)
        self.cli("run", self.db, "--model", "unknown", code=2)
        self.cli("run", self.db, "--budget", 0, code=2)
        self.cli("history", self.db, "-o", self.db, code=2)
        self.assertEqual(self.cli("history", self.db), [])
        self.cli("run", self.db, "--budget", 2)
        path = self.root / "pending.json"
        self.cli("review-template", self.db, "-o", path)
        self.assertEqual(len(json.loads(path.read_bytes())), 4)
        self.cli("run", self.db, "--budget", 1, "--reviews", path, code=2)
        self.assertEqual(len(self.cli("history", self.db)), 1)
        with project.connect(self.db) as db:
            db.execute("UPDATE runs SET payload='{}'")
        self.cli("export", self.db, code=2)

    def test_standalone_outputs_and_audit(self):
        ledger, page = self.root / "ledger.json.gz", self.root / "review.html"
        self.cli("campaign", self.path, *self.approve, "--backend", "portable",
                 "--coverage", "-o", ledger, "--html", page, "--fail-on-review", code=1)
        original = page.read_bytes()
        self.cli("campaign-report", ledger, "-o", page)
        self.assertEqual(original, page.read_bytes())
        self.assertEqual(self.cli("campaign-audit", self.path, ledger,
                                  *self.approve)["violations_replayed"], 1)
        self.cli("campaign-diff", ledger, ledger, "-o", self.root / "diff.json",
                 "--fail-on-review", code=1)
        self.cli("campaign", self.path, *self.approve, "--backend", "portable",
                 "--cross-check", "-o", ledger, code=2)
        self.cli("campaign", self.path, *self.approve, "--backend", "portable",
                 "-o", self.path.parent / "stalled.json", code=2)
        bad = self.root / "bad.json"
        bad.write_text('{"a":0,"a":1}')
        self.cli("campaign-diff", bad, bad, "-o", self.root / "diff.json", code=2)

    def test_structural_warnings_supplement_single_occurrence_probes(self):
        from evaluation.coverage_controls import ADDITIONS
        for name, issue in (("tautology", "self-implication"), ("duplicate-conjunct", "duplicate-operand")):
            spec = copy.deepcopy(self.spec)
            r = spec["requirements"][0]
            r["trigger"], r["formula"] = ADDITIONS["queue"][name]
            self.path.write_text(json.dumps(spec))
            data = self.cli("discover", self.path, "--model", "drain")
            self.assertIn(issue, {g["issue"] for g in data["gaps"]})
            database = self.root / name
            self.cli("init", database, self.path, *self.approve)
            self.cli("run", database, "--model", "drain")
            run = self.cli("export", database)
            self.assertEqual(run["ledger"]["cells"][0]["coverage"]["status"], "sensitive")
            self.assertEqual(run["gates"][0]["gates"]["non_vacuity"]["status"], "fail")
        self.assertEqual(list(structural_warnings(["or", "x", ["not", "x"]]))[0]["issue"],
                         "complementary-operands")
