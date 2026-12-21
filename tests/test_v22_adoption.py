import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from examples.v22_adoption import __main__ as adoption
from scout import campaign, engine


def _native_available():
    try:
        engine.frontend()
    except RuntimeError:
        return False
    return all(shutil.which(os.environ.get(setting, default)) for setting, default in (
        ("SCOUT_ENGINE", "stateright-engine"),
        ("SCOUT_HISTORY", "stateright-history"),
    ))


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class AdoptionTests(unittest.TestCase):
    def test_portable_cli_matches_checked_in_outcomes_and_exports_approved_graphs(self):
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "case-run"
            command = [sys.executable, "-m", "examples.v22_adoption", str(output),
                       "--portable", "--verify-reference"]
            subprocess.run(command, text=True, capture_output=True, check=True)
            archived = Path(adoption.__file__).with_name("expected-outcomes.json")
            self.assertEqual(_read(output / "summary.json"), _read(archived))
            for name in ("scheduler", "queue", "document"):
                base = output / name
                _, planned = campaign.plan(base / "campaign.json",
                                           ["baseline", "control", "comparison"])
                self.assertEqual(len(planned), 3)
                specs = _read(base / "checks.json")["checks"]
                self.assertEqual(len({row["id"] for row in specs}), len(specs))
            report = _read(output / "report.json")
            again = subprocess.run(command, text=True, capture_output=True, check=False)
            self.assertEqual(again.returncode, 2)
            self.assertEqual(_read(output / "report.json"), report)

    @unittest.skipUnless(_native_available(), "requires the pinned Frontends engine and history checker")
    def test_native_histories_match_every_reference_path(self):
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "document-run"
            report = adoption.reproduce(output, "document")
            variants = report["cases"][0]["variants"]
            for row, expected in zip(variants, (0, 0, 662), strict=True):
                check = row["checks"]["register-linearizable"]["results"]["stateright-history"]
                self.assertEqual(check["summary"]["paths"], 924)
                self.assertEqual(check["summary"]["emitted"], 924)
                self.assertEqual(check["summary"]["violated"], expected)
                self.assertTrue(row["oracle"]["legal_overlapping_old_read"])
                self.assertTrue((output / "document" / check["evidence"]).is_file())

    @unittest.skipUnless(_native_available() and importlib.util.find_spec("scout.project_checks"),
                         "requires the unified project checks and pinned native tools")
    def test_unified_projects_match_oracle_verdicts_and_observed_status(self):
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "project-run"
            report = adoption.reproduce(output, native=False)
            for case in report["cases"]:
                directory = output / case["name"]
                database = directory / "project.db"
                models = ["--model", "baseline", "--model", "control", "--model", "comparison"]
                commands = [
                    ["init", str(database), str(directory / "campaign.json"), *models],
                    ["run", str(database), *models, "--checks", str(directory / "checks.json")],
                    ["export", str(database)],
                ]
                for args in commands:
                    proc = subprocess.run([sys.executable, "-m", "scout", *args],
                                          text=True, capture_output=True)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                results = json.loads(proc.stdout)["checks"]["results"]
                expected = {key: value for row in case["variants"]
                            for key, value in row["unified_expected"].items()}
                self.assertEqual({row["id"] for row in results}, expected.keys())
                for row in results:
                    attempt = row["first"]
                    if row["kind"] == "history":
                        verdict = "Violated" if attempt["counts"]["violated"] else "Verified"
                        self.assertEqual(attempt["counts"]["emitted"], 924)
                    else:
                        verdict = attempt["result"]["verdict"]
                    self.assertEqual({"verdict": verdict, "status": row["status"]},
                                     expected[row["id"]])
