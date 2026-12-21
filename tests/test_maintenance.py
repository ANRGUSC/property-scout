"""Database lifecycle, offline recovery and installation diagnostics."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scout import maintenance, project
from scout.adapters import fingerprint


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "requirements" / "campaign.json"
MODELS = ["drain", "stalled"]


class Maintenance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "original #1.db"
        self.snapshot = self.root / "snapshot.db"
        self.target = self.root / "restored.db"
        with project.connect(self.source, create=True) as db:
            project.register(db, EXAMPLE, MODELS)

    def append_run(self):
        with project.connect(self.source) as db:
            project.run(db, MODELS, reviews=[], backend="portable", seconds=10,
                        product_limit=100000)

    def test_backup_while_writing_in_wal_mode(self):
        with project.connect(self.source) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            db.execute("CREATE TABLE local_notes(text)")
            db.execute("INSERT INTO local_notes VALUES ('saved')")
            db.commit()
            self.append_run()
            db.execute("INSERT INTO local_notes VALUES ('uncommitted')")
            receipt = maintenance.backup(self.source, self.snapshot)
        self.assertEqual(receipt["runs"], 1)
        self.assertEqual(receipt["sha256"], hashlib.sha256(self.snapshot.read_bytes()).hexdigest())
        if os.name == "posix":
            self.assertEqual(self.snapshot.stat().st_mode & 0o777, 0o600)
        self.assertFalse(maintenance._sidecars(self.snapshot))
        result = maintenance.restore(self.snapshot, self.target, sha256=receipt["sha256"])
        self.assertEqual(result["sha256"], receipt["sha256"])
        self.assertEqual(self.target.read_bytes(), self.snapshot.read_bytes())
        with project.connect(self.target) as db, project.connect(self.source) as original:
            self.assertEqual(list(db.execute("SELECT * FROM local_notes")), [("saved",)])
            self.assertEqual(list(project.history(db)), list(project.history(original)))
        self.assertEqual(maintenance.doctor(self.target)["database"]["runs"], 1)

    def test_resumable_restore_and_invalid_checkpoint(self):
        from scout import batch

        batch.start(self.source, "night", models=MODELS, max_models=1)
        before = batch.handoff(self.source, "night")
        receipt = maintenance.backup(self.source, self.snapshot)
        self.assertEqual(receipt["scout_checkpoints"], 1)
        maintenance.restore(self.snapshot, self.target)
        self.assertEqual(batch.handoff(self.target, "night"), before)
        batch.resume(self.target, "night")
        self.assertEqual(maintenance.doctor(self.target)["database"]["scout_checkpoints"], 2)
        self.assertEqual(batch.handoff(self.source, "night"), before)
        with project.connect(self.snapshot) as db:
            db.execute("UPDATE scout_checkpoints SET digest='bad'")
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            maintenance.restore(self.snapshot, self.root / "invalid.db")

    def test_corruption_and_invalid_references_fail_closed(self):
        self.append_run()
        for sql in ("PRAGMA user_version=999", "DROP TABLE runs",
                    "ALTER TABLE versions ADD COLUMN extension",
                    "UPDATE evidence SET packet='{}'", "DELETE FROM evidence",
                    "UPDATE versions SET digest='bad'", "UPDATE runs SET payload='{}'",
                    "UPDATE runs SET version=999", "CREATE TABLE scout_batches(name)"):
            with self.subTest(sql=sql):
                maintenance.backup(self.source, self.snapshot)
                with project.connect(self.snapshot) as db:
                    db.execute("PRAGMA foreign_keys=OFF")
                    db.execute(sql)
                with self.assertRaises((ValueError, sqlite3.Error)):
                    maintenance.restore(self.snapshot, self.target)
                self.assertFalse(self.target.exists())
                self.snapshot.unlink()

    def test_existing_destinations_sidecars_and_digest_mismatch(self):
        receipt = maintenance.backup(self.source, self.snapshot)
        self.assertEqual(receipt["runs"], 0)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            maintenance.restore(self.snapshot, self.target, sha256="0" * 64)
        self.assertFalse(self.target.exists())
        sidecar = Path(str(self.target) + "-wal")
        sidecar.touch()
        with self.assertRaises(FileExistsError):
            maintenance.backup(self.source, self.target)
        with self.assertRaisesRegex(ValueError, "sidecar"):
            maintenance.backup(self.source, sidecar)
        self.target.write_bytes(b"untouched")
        with self.assertRaisesRegex(ValueError, "standalone"):
            maintenance.restore(self.target, self.root / "other.db")
        sidecar.unlink()
        for op in (maintenance.restore, maintenance.backup):
            with self.assertRaises(FileExistsError):
                op(self.snapshot, self.target)
            self.assertEqual(self.target.read_bytes(), b"untouched")

    def test_interrupted_publication_leaves_no_partial_snapshot(self):
        with patch.object(maintenance.os, "link", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                maintenance.backup(self.source, self.snapshot)
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_doctor_replays_instead_of_trusting_rehashed_decisions(self):
        self.append_run()
        original = self.source.read_bytes()
        with patch.dict(os.environ, {"SCOUT_ENGINE": str(self.root / "missing")}):
            report = maintenance.doctor(self.source)
            self.assertTrue(report["portable_tested"])
            self.assertFalse(report["native_tested"])
            self.assertEqual(report["database"]["runs"], 1)
            with self.assertRaisesRegex(ValueError, "SCOUT_ENGINE"):
                maintenance.doctor(self.source, require_native=True)
        self.assertEqual(original, self.source.read_bytes())
        with project.connect(self.source) as db:
            payload = json.loads(db.execute("SELECT payload FROM runs").fetchone()[0])
            payload["gates"][0]["status"] = "Verified"
            db.execute("UPDATE runs SET digest=?,payload=?", (fingerprint(payload), json.dumps(payload)))
        with self.assertRaisesRegex(ValueError, "gates"):
            maintenance.doctor(self.source)

    def test_command_exit_code_and_json(self):
        parser = argparse.ArgumentParser()
        maintenance.register(parser.add_subparsers(dest="task"))
        with redirect_stdout(io.StringIO()) as output:
            maintenance.dispatch(parser.parse_args(["doctor", str(self.source)]), parser)
        self.assertEqual(json.loads(output.getvalue())["database"]["versions"], 1)
        args = parser.parse_args(["backup", str(self.target), str(self.snapshot)])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            maintenance.dispatch(args, parser)
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.snapshot.exists())
        self.assertFalse(self.target.exists())
