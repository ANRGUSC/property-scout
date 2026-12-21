import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from examples.lru_cache import rehearse
from scout import project, qualification
from scout.adapters import fingerprint
from scout.gates import HUMAN


class QualificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name) / "cache"
        home = Path(os.environ.get("SR_HOME", Path(__file__).resolve().parents[2] / "stateright-frontends"))
        cls.dual = bool((home / "tools/evidence.py").is_file()
                        and shutil.which(os.environ.get("SCOUT_ENGINE", "stateright-engine"))
                        and shutil.which(os.environ.get("SCOUT_UPSTREAM", "stateright-upstream")))
        cls.summary = rehearse.run(cls.root, "dual" if cls.dual else "portable")

    def test_no_self_approval(self):
        self.assertEqual(self.summary["qualification"], "review")
        self.assertEqual(self.summary["coverage"]["satisfied"], 0)
        self.assertEqual(self.summary["replay"]["eviction"]["actual"], "A")
        self.assertEqual(self.summary["mechanical"]["eviction"], "pass" if self.dual else "unknown")

    def test_modified_inventory_and_missing_control(self):
        inventory = rehearse.inventory()
        pin = fingerprint(inventory)
        inventory["targets"] = inventory["targets"][:2]
        with project.connect(self.root / "resumed.db") as db:
            with self.assertRaisesRegex(ValueError, "charter changed"):
                qualification.assess(db, inventory, self.root / "receipts", charter_sha256=pin)
            result = qualification.assess(db, inventory, self.root / "receipts",
                                          charter_sha256=fingerprint(inventory))
            self.assertEqual(result["status"], "review")
            self.assertFalse(result["pairs"])
            self.assertIn(["missing-counterpart"], [item["reasons"] for item in result["blockers"]])

    def test_gate_decisions_and_receipts_are_both_required(self):
        # Synthetic acceptance notes exist only inside this temporary test database.
        inventory = rehearse.inventory()
        database = self.root / "test-only.db"
        shutil.copyfile(self.root / "resumed.db", database)
        empty = self.root / "empty"
        empty.mkdir()
        with project.connect(database) as db:
            def assess(receipts, notes=None):
                return qualification.assess(db, inventory, receipts, charter_sha256=fingerprint(inventory), reviews=notes)

            reviews = []
            for run in project.history(db):
                for row in run["gates"]:
                    reviews.append(dict(model=row["model"], requirement=row["requirement"],
                                        reviewer="synthetic-test-only",
                                        manifest_sha256=run["ledger"]["manifest_sha256"],
                                        evidence_sha256=row["evidence_sha256"],
                                        requirement_sha256=row["requirement_sha256"],
                                        **{k: dict(decision="accept", evidence="test") for k in HUMAN}))
            options = dict(backend="dual" if self.dual else "portable", seconds=90, product_limit=100000)
            project.run(db, ["lru", "fifo"], reviews=reviews, **options)
            self.assertEqual(assess(empty)["status"], "review")
            result = assess(self.root / "receipts")
            self.assertEqual(result["status"], "review")
            notes = [dict(pair_sha256=p["pair_sha256"], reviewer="second-test-only",
                          decision="accept", evidence="test only") for p in result["pairs"]]
            same = [dict(note, reviewer="Synthetic-test-only") for note in notes]
            self.assertEqual(assess(self.root / "receipts", same)["status"], "review")
            result = assess(self.root / "receipts", notes)
            self.assertEqual(result["status"], "qualified" if self.dual else "review", result["blockers"])
            # A newer unreviewed observation must supersede the approved one.
            project.run(db, ["fifo"], reviews=[], **options)
            self.assertEqual(assess(self.root / "receipts", notes)["status"], "review")

    def test_ambiguous_controls_and_offline_report(self):
        from scout.qualification_report import render

        inventory = rehearse.inventory()
        inventory["targets"].append(dict(inventory["targets"][-1], model="third", configuration="third"))
        with project.connect(self.root / "resumed.db") as db:
            result = qualification.assess(db, inventory, self.root / "receipts",
                                          charter_sha256=fingerprint(inventory))
        self.assertIn(["ambiguous-counterpart"], [item["reasons"] for item in result["blockers"]])
        result["inventory"]["component"] = "<script>example</script>"
        page = render(result)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("First observed difference", page)
