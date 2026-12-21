import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scout.adapters import fingerprint
from scout.bridge import stage
from scout.campaign import execute
from scout.generate import project, rust_rows, trie


class Stage(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.recipe = self.root / "recipe.json"
        self.out = self.root / "campaign"
        self.scenario = self.root / "default"
        self.scenario.mkdir()
        self.api = dict(kind="reducer", path="src.rs", actions=["Add", "Take"],
                        fields={"full": "bool"}, scenarios=["default"])
        self.raw = "S\t0\tfull=false\nA\tAdd\t1\nS\t1\tfull=true\nA\tTake\t0\n"
        self.request = dict(
            schema="scout-stage/1", component="bounded buffer",
            models=[dict(id="buf", scenario="default", revision="v1", bounds="capacity 1",
                         machine="buffer", representation="reducer", configuration="normal")],
            requirements=[dict(id="after-add", statement="Adding fills the buffer.",
                               reference="contract", trigger="do Add",
                               formula=["always", ["implies", "do Add", ["next", "full=true"]]])])
        self.write_scenario()

    def write_scenario(self, schema=None):
        go = self.api["kind"] == "rawnode"
        driver = "driver.go" if go else "driver.rs"
        (self.scenario / driver).write_bytes(b"fixture")
        self.metadata = dict(api=self.api, driver=driver, repeatable=True,
                             driver_sha256=hashlib.sha256(b"fixture").hexdigest(),
                             scenario=self.api["scenarios"][0], source_sha256="a"*64,
                             storage_fault=False)
        self.save_metadata()
        (self.scenario / "snapshots.txt").write_text(self.raw)
        rows, atoms = trie(self.raw) if go else rust_rows(self.raw, self.api, schema)
        self.graph = project(rows, atoms, self.api)[0]
        self.save_graph()

    def save_metadata(self):
        (self.scenario / "driver.json").write_text(json.dumps(self.metadata))

    def save_graph(self):
        (self.scenario / "graph.json.gz").write_bytes(gzip.compress(json.dumps(self.graph).encode()))

    def stage(self):
        self.recipe.write_text(json.dumps(self.request))
        return stage(self.recipe, self.out)

    @patch("subprocess.Popen", side_effect=AssertionError("must not launch code"))
    def test_stage_and_check(self, _):
        result = self.stage()
        manifest = json.loads((self.out / "campaign.json").read_bytes())
        self.assertEqual(result["manifest_sha256"], fingerprint(manifest))
        self.assertEqual(result["models"], ["buf"])
        self.assertEqual(manifest["requirements"], self.request["requirements"])
        self.assertEqual(manifest["models"][0]["sha256"], fingerprint(self.graph))
        self.assertEqual(manifest["models"][0]["machine"], "buffer")
        provenance = json.loads((self.out / "provenance.json").read_bytes())
        self.assertEqual(provenance["models"][0]["snapshots_sha256"],
                         hashlib.sha256(self.raw.encode()).hexdigest())
        ledger = execute(result["manifest"], ["buf"], backend="portable")
        self.assertEqual(ledger["cells"][0]["status"], "Verified")
        self.assertEqual({p.name for p in self.out.iterdir()}, {"models", "campaign.json", "provenance.json"})
        with self.assertRaises(FileExistsError):
            self.stage()

    def test_driver_mismatch_and_nonrepeatable(self):
        (self.scenario / "driver.rs").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "driver digest"):
            self.stage()
        self.metadata["repeatable"] = False
        self.save_metadata()
        with self.assertRaisesRegex(ValueError, "metadata"):
            self.stage()
        self.assertFalse(self.out.exists())

    def test_changed_graph_or_snapshot(self):
        self.graph["rows"][1]["truth"] = []
        self.save_graph()
        with self.assertRaisesRegex(ValueError, "projection"):
            self.stage()
        self.write_scenario()
        (self.scenario / "snapshots.txt").write_text(self.raw.replace("Take", "Drop"))
        with self.assertRaisesRegex(ValueError, "projection"):
            self.stage()
        self.assertFalse(self.out.exists())

    def test_malformed_compressed_graph_or_snapshot(self):
        (self.scenario / "graph.json.gz").write_bytes(b"bad graph")
        with self.assertRaisesRegex(ValueError, "compressed"):
            self.stage()
        self.save_graph()
        (self.scenario / "snapshots.txt").write_text("A\tAdd\t3\n")
        with self.assertRaisesRegex(ValueError, "scenario buf"):
            self.stage()

    def test_frozen_projection_must_be_supplied(self):
        self.write_scenario(["full=true", "full=false"])
        with self.assertRaisesRegex(ValueError, "projection"):
            self.stage()
        self.request["models"][0]["state_schema"] = ["full=true", "full=false"]
        self.stage()

    def test_invalid_claim_and_late_failure_never_publish(self):
        self.request["requirements"][0]["formula"] = "unobserved"
        with self.assertRaisesRegex(ValueError, "unknown observable"):
            self.stage()
        self.request["models"].append(dict(self.request["models"][0], id="two", scenario="absent"))
        with self.assertRaisesRegex(ValueError, "scenario two"):
            self.stage()
        self.assertFalse(self.out.exists())

    def test_parent_and_symlink_escape(self):
        self.request["models"][0]["scenario"] = "../default"
        with self.assertRaisesRegex(ValueError, "relative"):
            self.stage()
        self.request["models"][0]["scenario"] = "default"
        path = self.scenario / "driver.rs"
        path.rename(self.root / "fixture")
        path.symlink_to(self.root / "fixture")
        with self.assertRaisesRegex(ValueError, "nonlocal"):
            self.stage()

    def test_go_schedule_projection(self):
        self.api = dict(path="go.mod", kind="rawnode", scenarios=["recovery"])
        self.raw = json.dumps([dict(Action="", Facts={"full=true": False}),
                               dict(Action="Add", Facts={"full=true": True})])
        self.write_scenario()
        self.stage()

    def test_prepare_vote_projection(self):
        self.api = dict(path="src.rs", kind="prepare-vote", peers=["a", "b"],
                        scenarios=["reliable", "loss"])
        self.raw = "S\t0\t\nA\tstart\t1\nS\t1\tstarted\n"
        self.write_scenario()
        self.request["requirements"][0].update(trigger="do start", formula=["eventually", "started"])
        self.stage()
