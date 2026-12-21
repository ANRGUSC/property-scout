"""Durability and immutable selection for whole-model batches."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from scout import batch, project


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "requirements" / "campaign.json"
MODELS = ["drain", "stalled"]


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "project.db"
        with project.connect(self.path, create=True) as db:
            project.register(db, EXAMPLE, MODELS)

    def history(self):
        with project.connect(self.path) as db:
            batch.validate(db)
            return [run["run_id"] for run in project.history(db)]

    def test_interrupted_second_insert_restarts_only_uncommitted_work(self):
        marker = self.path.with_name("running")
        child = """
from pathlib import Path
import sys
import time
from scout import batch, project
original = project.run
def block(db, selected, **options):
    result = original(db, selected, **options)
    if selected == ["stalled"]:
        Path(sys.argv[2]).touch()
        time.sleep(60)
    return result
project.run = block
batch.start(sys.argv[1], "queue", models=["drain", "stalled"])
"""
        with subprocess.Popen([sys.executable, "-c", child, str(self.path), str(marker)],
                              cwd=ROOT) as process:
            try:
                end = time.monotonic() + 15
                while not marker.exists() and time.monotonic() < end and process.poll() is None:
                    time.sleep(0.02)
                self.assertTrue(marker.exists())
            finally:
                process.kill()
                process.wait(timeout=10)
        self.assertEqual(self.history(), [1])
        first = batch.handoff(self.path, "queue")
        self.assertEqual(first["pending"], ["stalled"])
        self.assertEqual(first["completed"][0]["model"], "drain")
        last = batch.resume(self.path, "queue")
        self.assertEqual(last["status"], "complete")
        self.assertEqual(last["completed"][:1], first["completed"])
        self.assertEqual([c["run_id"] for c in last["completed"]], [1, 2])
        self.assertEqual(batch.resume(self.path, "queue"), last)
        self.assertEqual(self.history(), [1, 2])

    def test_planner_choices_frozen_despite_interleaved_runs(self):
        first = batch.start(self.path, "queue", budget=2, max_models=1)
        self.assertEqual(first["stop_reason"], "max-models")
        self.assertEqual(first["selected"], MODELS)
        batch.start(self.path, "other", models=["stalled"])
        last = batch.resume(self.path, "queue")
        self.assertEqual(last["plan_sha256"], first["plan_sha256"])
        self.assertEqual([r["run_id"] for r in last["completed"]], [1, 3])
        self.assertEqual(last["pending"], [])
        self.assertTrue(any(r["raw_status"] == "Violated" for r in last["review_queue"]))
        self.assertEqual(self.history(), [1, 2, 3])
