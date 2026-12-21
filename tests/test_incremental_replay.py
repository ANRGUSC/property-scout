import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scout import assurance, batch, project
from scout.incremental import ReplaySession

MANIFEST = Path(__file__).resolve().parents[1]/"examples"/"requirements"/"campaign.json"


class ReplayTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.database = Path(root.name)/"queue.db"
        with project.connect(self.database, create=True) as db:
            project.register(db, MANIFEST, ["drain", "stalled"])
        batch.start(self.database, "a", models=["drain"])
        self.session = ReplaySession()

    def read(self, db, version=1):
        return self.session.answers(db, {"drain": (1, 1)}, expected_version=version)

    def test_reuse_only_equal_approved_models_and_contracts(self):
        with project.connect(self.database) as db, patch.object(
                assurance, "_audit_run", wraps=assurance._audit_run) as calls:
            with self.assertRaisesRegex(ValueError, "transaction"):
                self.read(db)
            db.execute("BEGIN")
            result = self.read(db)
            self.read(db)["drain"].clear()
            self.assertEqual(self.read(db), result)
            for field in ("other", "contract"):
                with project.mounted(db) as (_, path, manifest):
                    if field == "other":
                        next(m for m in manifest["models"] if m["id"] == "stalled")["revision"] += "a"
                    else:
                        manifest["requirements"][0]["statement"] += " (new)"
                    path.write_text(json.dumps(manifest))
                    project.register(db, path, ["drain","stalled"])
                if field == "other":
                    self.assertEqual(self.read(db, 2), result)
                    self.assertEqual(calls.call_count, 1)
                    with self.assertRaisesRegex(ValueError, "campaign changed"):
                        self.read(db)
            with self.assertRaisesRegex(ValueError, "contract changed"):
                self.read(db, 3)

    def test_mutations_never_hit(self):
        for update in ("UPDATE runs SET payload='{}'", "UPDATE versions SET manifest='{}'",
                       "UPDATE evidence SET packet='{}'", "DELETE FROM evidence"):
            with self.subTest(update=update), project.connect(self.database) as db:
                db.execute("BEGIN")
                self.read(db)
                db.execute(update)
                with self.assertRaises(ValueError):
                    self.read(db)
                db.rollback()

    def test_no_retention(self):
        self.session = ReplaySession(max_bytes=0)
        with project.connect(self.database) as db, patch.object(
                assurance, "_audit_run", wraps=assurance._audit_run) as calls:
            db.execute("BEGIN")
            self.assertEqual(self.read(db), self.read(db))
            self.assertEqual(calls.call_count, 2)
