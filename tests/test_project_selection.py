"""Selected runs unpack only the approved evidence from a complete snapshot."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scout import maintenance, project
from scout.adapters import fingerprint


MANIFEST = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"
OPTIONS = dict(reviews=[], backend="portable", seconds=20, product_limit=100000)


class ProjectSelection(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.enterContext(project.connect(self.root / "test.db", create=True))

    def test_packet_reads_follow_selection_and_ledgers_bind_full_snapshot(self):
        manifest = json.loads(MANIFEST.read_bytes())
        base = manifest["models"][0]
        packet = json.loads((MANIFEST.parent / base["path"]).read_bytes())
        manifest["models"] = []
        for i in range(180):
            packet["rows"][0]["actions"][0]["name"] = f"submit-{i}"
            name = f"m{i}"
            spec = dict(base, id=name, path=name + ".json", sha256=fingerprint(packet))
            (self.root / spec["path"]).write_text(json.dumps(packet))
            manifest["models"].append(spec)
        path = self.root / "campaign.json"
        path.write_text(json.dumps(manifest))
        project.register(self.db, path, [s["id"] for s in manifest["models"]])
        for selected in (["m179"], ["m90", "m0"]):
            queries = []
            self.db.set_trace_callback(queries.append)
            run = project.run(self.db, selected, **OPTIONS)
            self.db.set_trace_callback(None)
            reads = [sql for sql in queries if "FROM evidence" in sql]
            self.assertEqual(len(reads), len(selected))
            for key in ("ledger", "repeat"):
                self.assertEqual(run[key]["manifest_sha256"], fingerprint(manifest))
                self.assertEqual({c["model"] for c in run[key]["cells"]}, set(selected))

    def test_corrupt_packet_blocks_selected_run_and_full_audit(self):
        project.register(self.db, MANIFEST, ["drain", "stalled"])
        _, manifest = project.version(self.db)
        digest = manifest["models"][0]["sha256"]
        self.db.execute("UPDATE evidence SET packet='{}' WHERE digest=?", (digest,))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            project.run(self.db, ["drain"], **OPTIONS)
        self.assertEqual(list(project.history(self.db)), [])
        project.run(self.db, ["stalled"], **OPTIONS)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            maintenance._inspect(self.db, replay=True)

    def test_selection_cannot_hide_invalid_paths_or_duplicate_ids(self):
        project.register(self.db, MANIFEST, ["drain", "stalled"])
        for change in (dict(path="../bad"), dict(path="./drain.json"),
                       dict(path="drain.json/child"), dict(id="drain")):
            with self.subTest(change=change):
                manifest = json.loads(MANIFEST.read_bytes())
                manifest["models"][1].update(change)
                self.db.execute("UPDATE versions SET digest=?, manifest=?",
                                (fingerprint(manifest), json.dumps(manifest)))
                with self.assertRaises(ValueError):
                    project.run(self.db, ["drain"], **OPTIONS)
        self.assertEqual(list(project.history(self.db)), [])
