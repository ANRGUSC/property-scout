from copy import deepcopy
import unittest

from examples.lru_cache import fidelity, oracle
from scout.adapters import fingerprint
from scout.fidelity import verify as verify_history


class CacheOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lru = fidelity.cache()
        cls.fifo = fidelity.cache(False)

    def test_both_live_policies(self):
        for refresh, receipt in ((True, self.lru), (False, self.fifo)):
            with self.subTest(refresh=refresh):
                self.assertEqual(oracle.verify(receipt, refresh), 1365)

    def test_wrong_reported_or_expected_victim(self):
        for field in ("victim", "expected"):
            with self.subTest(field=field):
                receipt = deepcopy(self.fifo)
                # Keep the same incorrect payload on every visit to an edge.
                # The graph omits raw events, so consistency alone still passes.
                for row in receipt["histories"]:
                    event = row["event"]
                    if event and event[field] == "B":
                        event[field] = "A"
                receipt.pop("sha256")
                receipt["sha256"] = fingerprint(receipt)
                self.assertEqual(verify_history(receipt)["status"], "pass")
                with self.assertRaisesRegex(ValueError, "oracle mismatch .* for event"):
                    oracle.verify(receipt, False)

    def test_policy_and_coverage(self):
        with self.assertRaisesRegex(ValueError, "oracle mismatch .* for key"):
            oracle.verify(self.fifo, True)
        with self.assertRaisesRegex(ValueError, "complete matching"):
            oracle.verify(fidelity.cache(False, depth=4), False)
