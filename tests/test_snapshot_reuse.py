"""Bounded manifest reuse must not share checker inputs or mask edits."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout import batch, campaign, project
from scout.adapters import fingerprint


MANIFEST = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"
MODELS = ["drain", "stalled"]
OPTIONS = dict(reviews=[], backend="portable", seconds=20, product_limit=100000)


class SnapshotReuse(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        with project.connect(self.path, create=True) as db:
            project.register(db, MANIFEST, MODELS)

    def test_one_index_per_drive_but_independent_checks_and_audits(self):
        batch.start(self.path, "queue", models=MODELS, plan_only=True)
        with patch.object(campaign, "_index_manifest", wraps=campaign._index_manifest) as index, \
                patch.object(campaign, "validate_graph_packet",
                             wraps=campaign.validate_graph_packet) as validate, \
                patch.object(campaign, "execute", wraps=campaign.execute) as execute, \
                patch.object(project, "audit", wraps=project.audit) as audit:
            batch._drive(self.path, "queue", None, None)
        self.assertEqual(index.call_count, 2)  # One for the drive, one for final handoff.
        self.assertEqual((execute.call_count, audit.call_count), (4, 4))
        self.assertEqual(validate.call_count, 8)
        self.assertEqual(len({id(c.args[0]) for c in validate.call_args_list}), 8)
        formulas = [c.args[1]["cells"][0]["formula"] for c in audit.call_args_list]
        self.assertEqual(len({id(f) for f in formulas}), 4)

    def test_changed_database_bytes_between_checkpoints_invalidate_index(self):
        original = batch._step

        def step(*args):
            result = original(*args)
            with project.connect(self.path) as db:
                db.execute("UPDATE versions SET manifest='{}'")
            return result

        with patch.object(batch, "_step", side_effect=step), \
                self.assertRaisesRegex(ValueError, "digest mismatch"):
            batch.start(self.path, "queue", models=MODELS)
        with project.connect(self.path) as db:
            self.assertEqual(len(list(project.history(db))), 1)
            self.assertEqual(db.execute("SELECT completed FROM scout_batches").fetchone(), (1,))

    def test_drift_after_execution_rejects_run(self):
        original = campaign.execute

        def execute(path, *args, **kwargs):
            ledger = original(path, *args, **kwargs)
            if target == "mount":
                path.write_bytes(path.read_bytes() + b" ")
            elif target == "graph":
                (path.parent / "drain.json").write_bytes(b"{}")
            else:
                manifest = json.loads(MANIFEST.read_bytes())
                manifest["component"] = "changed"
                db.execute("UPDATE versions SET manifest=?, digest=?",
                           (json.dumps(manifest), fingerprint(manifest)))
            return ledger

        for target, error in (("mount", "manifest changed"), ("graph", "digest changed"),
                              ("database", "replan")):
            with self.subTest(target=target), project.connect(self.path) as db, \
                    patch.object(campaign, "execute", side_effect=execute):
                with self.assertRaisesRegex(ValueError, error):
                    project.run(db, ["drain"], **OPTIONS)
                self.assertEqual(list(project.history(db)), [])
                db.rollback()
