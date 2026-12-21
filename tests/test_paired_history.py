"""Paired witnesses must match a contract, receipts and a control execution."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.lru_cache import build, fidelity
from scout import assurance, paired_history, project


class PairedHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.left = fidelity.cache()
        cls.right = fidelity.cache(False)
        with TemporaryDirectory() as tmp, project.connect(Path(tmp) / "cache.db", create=True) as db:
            models = ["lru", "fifo"]
            root = Path(tmp) / "models"
            build.write(root)
            project.register(db, root / "campaign.json", models)
            run = project.run(db, models, reviews=[], backend="portable",
                              seconds=90, product_limit=100000)

            def assess(claim, left):
                return assurance.assess(db, run["run_id"], "lru", claim, "fifo",
                                        fidelity=left, control_fidelity=cls.right)

            cls.eviction = assess("eviction", cls.left)
            cls.membership = assess("membership", cls.left)
            cls.shallow = fidelity.cache(depth=3)
            cls.mixed = assess("eviction", cls.shallow)

    def test_both_contracts_match_their_own_atoms(self):
        for assessment, atom in ((self.eviction, "correct_victim"),
                                 (self.membership, "members_match")):
            witness = paired_history.check(assessment, self.left, self.right)
            self.assertEqual(witness["status"], "pass", witness)
            self.assertEqual(len(witness["path"]), 4)
            self.assertEqual(witness["changes"], {atom: dict(baseline=True, control=False)})

    def test_mixed_depth_remains_unknown(self):
        self.assertEqual(self.mixed["baseline"]["fidelity"]["status"], "pass")
        result = paired_history.check(self.mixed, self.shallow, self.right)
        self.assertEqual(result["status"], "unknown")
        self.assertIn("depth", result["reason"])

    def test_rebind_and_replay(self):
        self.assertEqual(paired_history.check(self.eviction, self.right, self.left)["status"], "fail")
        broken = deepcopy(self.eviction)
        broken["control"]["triggered_violation"]["trace"]["start"] = -1
        self.assertEqual(paired_history.check(broken, self.left, self.right)["status"], "fail")
        broken["control"]["triggered_violation"] = None
        self.assertEqual(paired_history.check(broken, self.left, self.right)["status"], "pass")
