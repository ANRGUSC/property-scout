"""Compare both unmodified scheduler policies with live full-history probes."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from examples.rust_campaign.fidelity import _snapshots, run
from scout.adapters import fingerprint
from scout.fidelity import verify


class RustFidelity(unittest.TestCase):
    def test_export_keys_require_all_three_fields_in_order(self):
        for row in ("S\t1\turgent=false,regular=true,served_urgent=false",
                    "S\t0\turgent=false,regular=true",
                    "S\t0\turgent=true,regular=true,served_urgent=1"):
            with self.assertRaises(ValueError):
                _snapshots(row)

    @unittest.skipUnless(shutil.which("rustc"), "Rust scheduler example requires rustc")
    def test_compiled_policy_pair(self):
        from scout import assurance, project

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            result = run(root)
            receipts = {}
            for policy, states, edges in (("urgent", 6, 11), ("regular", 5, 9)):
                receipt = json.loads((root / f"{policy}.json").read_bytes())
                receipts[policy] = receipt
                graph = json.loads((root / "staged/models" / f"{policy}.json").read_bytes())
                report = verify(receipt, graph_sha256=fingerprint(graph))
                self.assertEqual(report, result["fidelity"][policy])
                self.assertEqual(report["status"], "pass")
                self.assertEqual((report["states_reached"], report["edges_reached"]),
                                 (states, edges))
                self.assertEqual((report["prefixes"], report["calls"]), (43, 332))
            with project.connect(root / "scheduler.db") as db:
                pair = assurance.assess(db, result["run_id"], "urgent", "priority", "regular",
                                        fidelity=receipts["urgent"],
                                        control_fidelity=receipts["regular"])
            self.assertEqual(pair["status"], "unknown")
            self.assertEqual(pair["flip"], "pass")
            for side in ("baseline", "control"):
                self.assertEqual(pair[side]["checks"]["history"], "pass")
                self.assertEqual(pair[side]["checks"]["backend_agreement"], "unknown")
            diff = pair["observed_difference"]
            self.assertEqual(diff["path"], ["SubmitRegular", "SubmitUrgent", "Dispatch"])
            self.assertEqual(diff["changes"]["event"], {
                "baseline": dict(urgent=False, regular=True, served_urgent=True),
                "control": dict(urgent=True, regular=False, served_urgent=False),
            })
