"""End-to-end exercise of the Rust example with no native model checker."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scout import project


@unittest.skipUnless(shutil.which("rustc"), "Rust scheduler example requires rustc")
class RustCampaign(unittest.TestCase):
    def test_portable_scheduler(self):
        from examples.rust_campaign.reproduce import run

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "scheduler"
            summary = run(folder)
            self.assertTrue(summary["repeated"])
            self.assertEqual(summary["api_replays"], 4)
            self.assertEqual(len(summary["decisions"]), 8)
            self.assertEqual({c["status"] for c in summary["decisions"]}, {"Inconclusive"})
            with project.connect(folder / "scheduler.db") as db:
                stored = project.get_run(db)
            self.assertEqual(stored["reviews"], [])
            self.assertEqual({(c["model"], c["requirement"]) for c in stored["ledger"]["cells"]
                              if c["status"] == "Violated"},
                             {("regular", "priority"), ("regular", "progress")})
            observed = json.loads((folder / "api-replays.json").read_bytes())
            self.assertEqual({(r["attempt"], r["requirement"]) for r in observed},
                             {(a, k) for a in ("ledger", "repeat") for k in ("priority", "progress")})
            for replay in observed:
                i = replay["refuted_at"]
                states, actions = replay["states"], replay["actions"]
                start = replay["cycle_start"]
                self.assertEqual(states[start], states[-1])
                self.assertEqual(len(actions), start + 2 * replay["cycle_length"])
                if replay["requirement"] == "priority":
                    self.assertEqual(actions[i], "Dispatch")
                    self.assertTrue(states[i]["urgent"] and states[i]["regular"])
                    self.assertTrue(states[i + 1]["urgent"])
                    self.assertFalse(states[i + 1]["regular"] or states[i + 1]["served_urgent"])
                else:
                    self.assertEqual(actions[i], "SubmitUrgent")
                    self.assertTrue(all(s["urgent"] and not s["served_urgent"] for s in states[i + 1:]))
            with self.assertRaises(FileExistsError):
                run(folder)
