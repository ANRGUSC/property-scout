"""Cross-runtime checks use the real Node executable when available."""

from copy import deepcopy
import shutil
import subprocess
import unittest
from unittest.mock import patch

from examples.lru_cache import cross_runtime, fidelity
from scout.adapters import fingerprint


@unittest.skipUnless(shutil.which("node"), "requires Node.js")
class MapComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cross_runtime.probe()
        cls.fifo = fidelity.cache(False)

    def test_full_comparison_and_digest(self):
        report = cross_runtime.run()
        self.assertEqual(report.pop("sha256"), fingerprint(report))
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["node"], self.data["node"])
        for policy, victim in (("lru", "B"), ("fifo", "A")):
            summary = report["policies"][policy]
            self.assertEqual(summary["prefixes"], 1365)
            self.assertEqual(summary["observations_sha256"], fingerprint(self.data[policy]))
            case = next(row for row in self.data[policy]
                        if row["path"] == ["read:" + k for k in "ABAC"])
            self.assertEqual(case["event"]["victim"], victim)
            self.assertEqual(case["event"]["expected"], "B")

    def test_missing_prefix_wrong_policy_and_corrupt_frontier(self):
        rows = self.data["fifo"]
        with self.assertRaisesRegex(ValueError, "1365 Node prefixes"):
            cross_runtime.compare(self.fifo, rows[:-1], False)
        with self.assertRaisesRegex(ValueError, "fifo Node mismatch"):
            cross_runtime.compare(self.fifo, self.data["lru"], False)
        # A change only at the very last depth-five prefix must still fail.
        wrong = deepcopy(rows)
        wrong[-1]["event"]["victim"] = "A"
        with self.assertRaisesRegex(ValueError, "fifo Node mismatch"):
            cross_runtime.compare(self.fifo, wrong, False)

    def test_shallow_python_receipt(self):
        with self.assertRaisesRegex(ValueError, "depth-five"):
            cross_runtime.compare(fidelity.cache(depth=3), self.data["lru"], True)


class ProbeTests(unittest.TestCase):
    def test_timeout_propagates(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("node", 15)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                cross_runtime.probe()
            self.assertEqual(run.call_args.kwargs["timeout"], 15)
