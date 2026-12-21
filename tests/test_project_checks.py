"""Exercise supplemental checks through the existing persistent project commands."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout import project, project_checks
from scout.__main__ import main
from scout.adapters import fingerprint, graph


class ProjectChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "campaign.sqlite"
        self.request = self.root / "checks.json"
        self.manifest = self.root / "campaign.json"
        self.mapping = dict(kind="register", initial=0, actions={
            "call": {"invoke": 1, "op": "read"},
            "good": {"return": 1, "value": 0},
            "bad": {"return": 1, "value": 1},
            "skip": None,
        })
        models = []
        for name, edges in (
            ("clean", [[("call", 1)], [("good", 2)], []]),
            ("gap", [[("call", 1), ("skip", 3)], [("good", 2)], [], []]),
            ("broken", [[("call", 1), ("skip", 3)], [("bad", 2)], [], []]),
        ):
            g = graph([0], lambda state: edges[state], {"done": lambda state: state == 2}, {})
            models.append(dict(id=name, path=f"{name}.json", sha256=fingerprint(g),
                               revision="fixture/1", bounds="one read or skipped work"))
            self.write(self.root / f"{name}.json", g)
        self.write(self.manifest, dict(schema="scout-campaign/1", component="register fixture",
                                      models=models, requirements=[
            dict(id="claim", formula=["eventually", "done"], reference="fixture",
                 statement="The worker finishes.")]))
        self.selection = ["--model", "clean", "--model", "gap", "--model", "broken"]
        self.cli("init", self.db, self.manifest, *self.selection)

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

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

    def history_spec(self, ident, model, *actions, depth=8, paths=20):
        return dict(id=ident, model=model, kind="history", max_depth=depth, max_paths=paths,
                    mapping=dict(self.mapping, actions={a: self.mapping["actions"][a] for a in actions}))

    def test_observations_archive_and_old_runs(self):
        self.cli("run", self.db, *self.selection)
        legacy = self.cli("export", self.db)
        self.assertNotIn("checks", legacy)
        checks = [
            dict(id="reach", model="clean", kind="ctlstar",
                 formula=["forall", ["always", ["exists", ["eventually", "done"]]]]),
            dict(id="trap", model="broken", kind="recover", formula="done"),
            self.history_spec("read", "clean", "call", "good"),
            self.history_spec("skip", "gap", "call", "good", "skip"),
            self.history_spec("bad", "broken", "call", "bad", "skip"),
            self.history_spec("depth", "clean", "call", "good", depth=1),
            self.history_spec("paths", "gap", "call", "good", "skip", paths=1),
        ]
        self.write(self.request, dict(schema=project_checks.REQUEST, checks=checks))
        for model in ("clean", "gap", "broken"):
            (self.root / f"{model}.json").unlink()
        summary = self.cli("run", self.db, *self.selection, "--checks", self.request,
                           "--fail-on-review", code=1)
        archive = self.cli("export", self.db)
        rows = {x["id"]: x for x in archive["checks"]["results"]}
        self.assertEqual({key: r["status"] for key, r in rows.items()},
                         dict(reach="observed-pass", trap="violation-observed",
                              read="observed-pass", skip="incomplete", bad="violation-observed",
                              depth="incomplete", paths="incomplete"))
        self.assertEqual(rows["bad"]["first"]["paths"][0]["report"]["verdict"], "Violated")
        self.assertEqual(rows["depth"]["reasons"], ["depth-cut", "pending", "no-completed-history"])
        self.assertEqual(rows["skip"]["reasons"], ["empty"])
        self.assertEqual(rows["paths"]["reasons"], ["path-cut"])
        self.assertEqual(rows["trap"]["first"]["result"]["trace"]["prefix"][0]["action"], "skip")
        self.assertEqual(archive["gates"], legacy["gates"])
        self.assertTrue(all(r["review_required"] for r in rows.values()))
        self.assertEqual({r["check"] for r in summary["review_queue"] if "check" in r}, set(rows))
        page = self.root / "report.html"
        self.cli("report", self.db, "-o", page)
        self.assertIn("Supplemental observations", page.read_text())
        self.assertEqual(self.cli("history", self.db)[1]["checks"], summary["checks"])
        backup, restored = self.root / "backup.sqlite", self.root / "restored.sqlite"
        receipt = self.cli("backup", self.db, backup)
        self.cli("restore", backup, restored, "--sha256", receipt["sha256"])
        self.assertEqual(self.cli("export", restored), archive)
        self.assertEqual(self.cli("export", restored, "--run-id", "1"), legacy)
        self.cli("doctor", restored)

    def test_invalid_inputs_and_native_failure_are_atomic(self):
        for check in (
            dict(id="outside", model="broken", kind="recover", formula="done"),
            dict(id="unknown", model="clean", kind="ctlstar", formula=["always", "done"]),
            self.history_spec("partial", "clean", "call"),
            self.history_spec("bound", "clean", "call", "good", paths=0),
        ):
            with self.subTest(check=check):
                self.write(self.request, dict(schema=project_checks.REQUEST, checks=[check]))
                self.cli("run", self.db, "--model", "clean", "--checks", self.request, code=2)
        spec = dict(id="recover", model="clean", kind="recover", formula="done")
        self.write(self.request, dict(schema=project_checks.REQUEST, checks=[spec]))
        with patch.object(project_checks, "_branch", side_effect=RuntimeError("checker failed")):
            self.cli("run", self.db, "--model", "clean", "--checks", self.request, code=2)
        self.assertEqual(self.cli("history", self.db), [])

    def test_identity_and_replay_integrity(self):
        checks = [self.history_spec("read", "clean", "call", "good")]
        self.write(self.request, dict(schema=project_checks.REQUEST, checks=checks))
        self.cli("run", self.db, "--model", "clean", "--checks", self.request)
        with project.connect(self.db) as db:
            digest, payload = db.execute("SELECT digest,payload FROM runs").fetchone()
            data = project._decode(digest, payload)
            row = data["checks"]["results"][0]
            row["first"]["paths"][0]["steps"][0]["slot"] = 50
            del row["result_sha256"]
            row["result_sha256"] = fingerprint(row)
            updated = project._record(data)
            db.execute("UPDATE runs SET digest=?, payload=?", updated)
        self.cli("export", self.db, code=2)
        self.cli("doctor", self.db, code=2)
        self.cli("backup", self.db, self.root / "tampered.sqlite", code=2)
        self.assertFalse((self.root / "tampered.sqlite").exists())


if __name__ == "__main__":
    unittest.main()
