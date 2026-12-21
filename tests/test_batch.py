"""Durability and immutable selection for whole-model batches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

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

    def test_exit_after_commit_before_ack_keeps_exact_run(self):
        script = """
import os
import sys
from scout import batch
original = batch._step
def abrupt(*args):
    original(*args)
    os._exit(91)
batch._step = abrupt
batch.start(sys.argv[1], "queue", models=["stalled", "drain"])
"""
        child = subprocess.run([sys.executable, "-c", script, str(self.path)], cwd=ROOT, timeout=15)
        self.assertEqual(child.returncode, 91)
        self.assertEqual(self.history(), [1])
        with self.assertRaisesRegex(ValueError, "use resume"):
            batch.start(self.path, "queue", models=["drain"])
        with patch.object(project, "run", wraps=project.run) as run:
            report = batch.resume(self.path, "queue")
        self.assertEqual([c.args[1] for c in run.call_args_list], [["drain"]])
        self.assertEqual([c["model"] for c in report["completed"]], ["stalled", "drain"])
        self.assertEqual(self.history(), [1, 2])

    def test_concurrent_workers_do_not_reissue_jobs(self):
        batch.start(self.path, "queue", models=MODELS, plan_only=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs = list(pool.map(lambda _: batch.resume(self.path, "queue"), range(3)))
        self.assertEqual(self.history(), [1, 2])
        self.assertEqual([r["status"] for r in outputs], ["complete"] * 3)
        self.assertEqual(outputs[0], outputs[1])

    def test_stale_after_expand_keeps_historical_handoff(self):
        first = batch.start(self.path, "queue", models=MODELS, max_models=1)
        path = Path(shutil.copytree(EXAMPLE.parent, self.path.parent / "inputs")) / EXAMPLE.name
        manifest = json.loads(path.read_bytes())
        manifest["models"][0]["configuration"] = "changed"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with project.connect(self.path) as db:
            project.register(db, path, MODELS)
        with self.assertRaisesRegex(ValueError, "stale batch"):
            batch.resume(self.path, "queue")
        historical = batch.handoff(self.path, "queue")
        self.assertEqual(historical["status"], "stale")
        self.assertEqual(historical["current_version"], 2)
        self.assertEqual(historical["completed"], first["completed"])
        self.assertEqual(self.history(), [1])

    def test_checker_change_before_and_during_execution_roll_back(self):
        plan = batch.start(self.path, "queue", models=MODELS, plan_only=True)
        with patch.object(batch.campaign, "portable_identity", return_value="a" * 64):
            with self.assertRaisesRegex(ValueError, "checker changed"):
                batch.resume(self.path, "queue")
            self.assertEqual(batch.handoff(self.path, "queue"), plan)
        original = project.run

        def changed(*args, **kwargs):
            run = original(*args, **kwargs)
            run["repeat"]["engines"]["ltl"] = "b" * 64
            return run

        with patch.object(project, "run", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "checker"):
                batch.resume(self.path, "queue")
        self.assertEqual(self.history(), [])
        self.assertEqual(batch.resume(self.path, "queue")["status"], "complete")

    def test_deadline_prevents_next_dispatch_without_changing_plan(self):
        class Clock:
            monotonic = staticmethod(iter([100, 101, 105]).__next__)

        with patch.object(batch, "time", Clock):
            result = batch.start(self.path, "queue", models=MODELS, deadline=5)
        self.assertEqual(result["pending"], ["stalled"])
        self.assertEqual(result["stop_reason"], "deadline")
        self.assertEqual(self.history(), [1])
        last = batch.resume(self.path, "queue")
        self.assertEqual(result["plan_sha256"], last["plan_sha256"])

    def test_rejects_changed_checkpoint_or_plan_before_dispatch(self):
        batch.start(self.path, "queue", models=MODELS, max_models=1)
        with project.connect(self.path) as db:
            db.execute("UPDATE scout_checkpoints SET digest='bad'")
        with self.assertRaisesRegex(ValueError, "digest"):
            batch.resume(self.path, "queue")
        with project.connect(self.path) as db:
            db.execute("DELETE FROM scout_checkpoints")
        with self.assertRaisesRegex(ValueError, "missing batch checkpoint"):
            batch.resume(self.path, "queue")
        with project.connect(self.path) as db:
            db.execute("UPDATE scout_batches SET plan='{}'")
            self.assertEqual(len(list(project.history(db))), 1)
        with self.assertRaisesRegex(ValueError, "digest"):
            batch.handoff(self.path, "queue")

    def cli(self, task, *options, code=0):
        parser = argparse.ArgumentParser()
        batch.register(parser.add_subparsers(dest="task"))
        args = parser.parse_args([task, str(self.path), "--name", "queue", *map(str, options)])
        stdout, stderr = io.StringIO(), io.StringIO()
        actual = 0
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                batch.dispatch(args, parser)
            except SystemExit as exc:
                actual = exc.code
        self.assertEqual(code, actual, stderr.getvalue())
        return json.loads(stdout.getvalue()) if stdout.getvalue() else None

    def test_cli_saves_progress_retains_review_and_blocks_bad_input(self):
        review = self.path.with_name("reviews.json")
        review.write_text('[{"model": "drain", "model": "stalled"}]', encoding="utf-8")
        for args in (("--model", "unknown"), ("--model", "drain", "--model", "drain"),
                     ("--budget", "0"), ("--budget", "2", "--max-models", "0"),
                     ("--budget", "1", "--deadline", "-1"), ("--model", "drain", "-o", self.path),
                     ("--budget", "1", "--reviews", review)):
            with self.subTest(args=args):
                self.cli("batch", *args, code=2)
        self.cli("resume", code=2)
        self.assertEqual(self.history(), [])
        review.write_text("[]", encoding="utf-8")
        plan = self.cli("batch", "--budget", 2, "--plan-only", "--reviews", review)
        self.assertEqual(plan["pending"], MODELS)
        self.assertEqual(self.history(), [])
        review.unlink()
        result = self.cli("resume", "--max-models", 1, "--fail-on-review", code=1)
        self.assertEqual(result["next_model"], "stalled")
        out = self.path.with_name("handoff.json")
        self.cli("handoff", "-o", out)
        saved = json.loads(out.read_bytes())
        self.assertEqual(saved["completed"], result["completed"])
        self.assertEqual(saved["plan_sha256"], plan["plan_sha256"])
        self.cli("resume", "--fail-on-review", code=1)
        self.assertEqual(self.cli("handoff")["status"], "complete")
        self.assertEqual(self.history(), [1, 2])

    def test_catalogue_finds_plans_and_preserves_named_handoff(self):
        self.assertEqual(batch.handoff(self.path)["batches"], [])
        batch.start(self.path, "queue", budget=2, plan_only=True)
        batch.start(self.path, "done", models=["drain"])
        catalog = batch.handoff(self.path)["batches"]
        self.assertEqual([r["name"] for r in catalog], ["done", "queue"])
        self.assertEqual([r["status"] for r in catalog], ["complete", "paused"])
        self.assertEqual(catalog[0]["progress"], dict(completed=1, total=1, reviews=2))
        self.assertEqual(catalog[1]["next_model"], "drain")
        self.assertEqual(self.history(), [1])

    def test_failed_handoff_publish_does_not_truncate_or_duplicate(self):
        path = self.path.with_name("snapshot.json")
        path.write_text("{}", encoding="utf-8")
        with patch.object(Path, "replace", side_effect=OSError("write interrupted")):
            self.cli("batch", "--budget", 1, "-o", path, code=2)
        self.assertEqual(path.read_bytes(), b"{}")
        self.cli("resume", "-o", path)
        self.assertEqual(json.loads(path.read_bytes())["completed"][0]["run_id"], 1)
        self.assertEqual(self.history(), [1])
