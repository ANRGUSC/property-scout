"""Project identity, rerun evidence and cross-run adjudication."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scout import campaign, planner, project


MANIFEST = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"
OPTIONS = dict(reviews=[], backend="portable", seconds=20, product_limit=100000)


class ProjectReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "review.db"
        self.manifest = json.loads(MANIFEST.read_bytes())
        with project.connect(self.db, create=True) as db:
            project.register(db, MANIFEST, ["drain", "stalled"])

    def test_stale_selection_fails_before_checking(self):
        with project.connect(self.db) as db:
            old, manifest = project.version(db)
            changed = self.db.parent / "expanded.json"
            manifest["models"][0]["revision"] = "v2"
            changed.write_text(json.dumps(manifest))
            for entry in manifest["models"]:
                name = entry["path"]
                (self.db.parent / name).write_bytes((MANIFEST.parent / name).read_bytes())
            project.register(db, changed, ["drain", "stalled"])
        with project.connect(self.db) as db, patch.object(campaign, "execute") as checker:
            with self.assertRaisesRegex(ValueError, "replan"):
                project.run(db, ["drain"], expected_version=old, **OPTIONS)
            checker.assert_not_called()
            self.assertEqual(list(project.history(db)), [])

    def test_observations_use_pair_identity_and_checker(self):
        ledger = campaign.execute(MANIFEST, ["drain"], backend="portable", coverage=True)
        second = deepcopy(ledger)
        second["cells"].reverse()
        self.assertEqual(project._observations(ledger), project._observations(second))
        second["engines"]["ltl"] = "e" * 64
        self.assertNotEqual(project._observations(ledger), project._observations(second))

    def test_repeat_only_violation_is_actionable_after_reload(self):
        # A controlled inconclusive first attempt, followed by an actual
        # counterexample on the same evidence. Both ledgers undergo real audit.
        ledger = campaign.execute(MANIFEST, ["stalled"], backend="portable", coverage=True)
        first = deepcopy(ledger)
        cell = first["cells"][0]
        self.assertEqual(cell["status"], "Violated")
        del cell["trace"]
        cell.update(status="Inconclusive", result=dict(verdict="Inconclusive", reason="fixture"))
        first["review_queue"] = campaign.review_queue(first["cells"])
        with project.connect(self.db) as db:
            before = project.run(db, ["stalled"], **OPTIONS)
            with patch.object(campaign, "execute", side_effect=[first, ledger]):
                project.run(db, ["stalled"], **OPTIONS)
        with project.connect(self.db) as db:
            after = project.get_run(db)
        self.assertFalse(after["repeated"])
        self.assertEqual(after["gates"][0]["repeat_status"], "Violated")
        self.assertTrue(after["repeat"]["cells"][0]["trace"]["cycle"])
        summary = planner.summarize(self.manifest, [after])
        self.assertEqual(summary["coverage"]["repeat_only_violations"], 1)
        row = next(c for c in summary["cells"] if c.get("repeat_status") == "Violated")
        self.assertEqual(row["gated_status"], "Inconclusive")
        self.assertIn("repeat-violated", row["reasons"])
        diff = project.regress(before, after)
        self.assertIn("repeat-violated", {q["reason"] for q in diff["review_queue"]})

    def test_conflict_and_withheld_reviews_never_count_as_promoted(self):
        with project.connect(self.db) as db:
            last = project.run(db, ["drain"], **OPTIONS)
        # Synthetic decisions exercise the planner in isolation.
        for row in last["gates"]:
            for gate in row["gates"].values():
                gate["status"] = "pass"
            row["status"] = "Verified"
        old = deepcopy(last)
        old["run_id"] = 0
        for ledger in ("ledger", "repeat"):
            old[ledger]["cells"][0]["status"] = "Violated"
        old["gates"][0].update(raw_status="Violated", status="Violated", repeat_status="Violated")
        last["gates"][1]["status"] = "Inconclusive"
        summary = planner.summarize(self.manifest, [old, last])
        self.assertEqual(summary["coverage"]["verified"], 2)
        self.assertEqual(summary["coverage"]["gated_verified"], 0)
        self.assertEqual(summary["coverage"]["gated_inconclusive"], 2)
        self.assertEqual(summary["coverage"]["all_gates_pass"], 0)
        self.assertIn("conflict", summary["cells"][0]["reasons"])
        self.assertIn("review-missing", summary["cells"][1]["reasons"])
