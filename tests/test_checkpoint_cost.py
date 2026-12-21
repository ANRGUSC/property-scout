"""Check the work done per checkpoint without machine-specific timing thresholds."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout import batch, campaign, project
from scout.adapters import fingerprint


MANIFEST = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"
MODELS = ["drain", "stalled"]


class CheckpointCost(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "project.db"
        with project.connect(self.path, create=True) as db:
            project.register(db, MANIFEST, MODELS)

    def test_canonical_record_uses_one_serialization(self):
        value = {"z": [None, True, "雪", 1.25], "a": {"b": 2}}
        with patch.object(json, "dumps", wraps=json.dumps) as dumps:
            digest, data = project._record(value)
        self.assertEqual(dumps.call_count, 1)
        self.assertEqual(digest, fingerprint(value))
        self.assertEqual(project._decode(digest, data), value)
        with self.assertRaises(ValueError):
            project._record([float("nan")])

    def test_streams_all_runs_in_one_query_and_rejects_dangling_checkpoint(self):
        batch.start(self.path, "queue", models=MODELS)
        with project.connect(self.path) as db:
            statements = []
            db.set_trace_callback(statements.append)
            report = batch._report(db, "queue")
            self.assertEqual([row["run_id"] for row in report["completed"]], [1, 2])
            self.assertEqual(len([sql for sql in statements if "runs" in sql.lower()]), 1)
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("DELETE FROM runs WHERE id=2")
        with self.assertRaisesRegex(ValueError, "no such run"):
            batch.handoff(self.path, "queue")

    def test_reuses_manifest_only_within_catalogue_and_checks_latest(self):
        for name in ("first", "second"):
            batch.start(self.path, name, models=MODELS, plan_only=True)
        with patch.object(campaign, "_index_manifest", wraps=campaign._index_manifest) as index, \
                patch.object(project, "_decode", wraps=project._decode) as decode:
            self.assertEqual(len(batch.handoff(self.path)["batches"]), 2)
            self.assertEqual(index.call_count, 1)
            self.assertEqual(decode.call_count, 3)  # One manifest and two plans.
        with project.connect(self.path) as db:
            db.execute("INSERT INTO versions(digest,manifest) SELECT digest,'{}' FROM versions")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            batch.handoff(self.path, "first")

    def test_noncanonical_payload_and_tampering(self):
        batch.start(self.path, "queue", models=MODELS)
        expected = batch.handoff(self.path, "queue")
        with project.connect(self.path) as db:
            db.execute("UPDATE runs SET payload=' ' || payload")
        self.assertEqual(batch.handoff(self.path, "queue"), expected)
        with project.connect(self.path) as db:
            db.execute("UPDATE runs SET payload='{}' WHERE id=2")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            batch.handoff(self.path, "queue")
