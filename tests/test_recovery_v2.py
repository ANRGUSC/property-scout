"""Smoke all five interruption points without running the entire matrix in CI."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.v2 import fixtures, recovery, suite


class RecoveryTests(unittest.TestCase):
    def test_one_machine_all_boundaries(self):
        frozen = suite.verify()
        machine = sorted(frozen)[0]
        with TemporaryDirectory() as temp:
            root = Path(temp) / "exercises"
            fixtures.export(root)
            for index, boundary in enumerate(recovery.BOUNDARIES):
                with self.subTest(boundary=boundary):
                    trial = recovery._trial(root / machine, frozen[machine], boundary, index)
                    self.assertEqual(trial["final_run_ids"], [1, 2, 3, 4, 5])
                    self.assertEqual(trial["committed_before"], [0, 1, 2, 3, 5][index])
                    self.assertEqual(trial["resumed"], [5, 4, 3, 2, 0][index])
                    self.assertEqual(trial["resubmitted_committed"], 0)
                    self.assertEqual(trial["resubmitted_uncommitted"], [0, 1, 1, 1, 0][index])
                    self.assertEqual(trial["synthetic_scratch_duplicates"], [0, 2, 3, 4, 5][index])
