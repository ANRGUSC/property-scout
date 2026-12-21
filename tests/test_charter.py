"""Contract tests for the independent coverage inventory."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scout import charter, project


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "requirements"


def cell(result, model="drain", requirement="drains-after-stop"):
    return next(c for c in result["cells"]
                if c["model"] == model and c["requirement"] == requirement)


class CharterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.db = Path(tmp.name) / "queue.db"
        models = ["drain", "stalled"]
        with project.connect(cls.db, create=True) as db:
            project.register(db, EXAMPLE / "campaign.json", models)
            _, cls.manifest = project.version(db)
        with project.connect(cls.db) as db:
            cls.run_record = project.run(db, models, reviews=[], backend="portable",
                                         seconds=30, product_limit=100000)

    def setUp(self):
        self.inventory = json.loads((EXAMPLE / "charter.json").read_text(encoding="utf-8"))

    def reviewed(self):
        """Simulate all gates passing in memory to isolate charter accounting."""
        record = deepcopy(self.run_record)
        for review in record["gates"]:
            review["status"] = review["raw_status"]
            for gate in review["gates"].values():
                gate["status"] = "pass"
        return record

    def test_denominator_is_independent_of_history(self):
        empty = charter.compare(self.manifest, [], self.inventory)
        self.assertEqual(empty["coverage"]["missing"], 6)
        self.assertTrue(all(c["actions"] and not c["satisfied"] for c in empty["cells"]))
        report = charter.compare(self.manifest, [self.run_record], self.inventory)
        self.assertEqual(empty["charter_sha256"], report["charter_sha256"])
        self.assertEqual(report["coverage"], dict(
            total=6, current=4, missing=2, stale=0, unexercised=0,
            raw_verified=3, raw_violated=1, raw_inconclusive=0,
            verified=0, controls_confirmed=0, satisfied=0, needs_review=6))
        self.assertEqual(len(report["excluded"]), 1)
        self.assertEqual(report["unlisted"], [])
        for groups in report["dimensions"].values():
            self.assertEqual(sum(g["total"] for g in groups), 6)
        proposal = cell(report, None)["proposed_comparison"]
        self.assertEqual(proposal["axis"], "representation")
        self.assertEqual(proposal["model"], "drain")
        self.assertEqual(proposal["run_id"], 1)
        self.assertIn("fidelity:unknown", cell(report)["reasons"])
        self.assertEqual(cell(report)["labels_from_charter"], list(charter.DIMENSIONS))

    def test_reviewed_controls_are_distinct_from_verified_claims(self):
        report = charter.compare(self.manifest, [self.reviewed()], self.inventory)
        self.assertEqual(report["coverage"]["verified"], 3)
        self.assertEqual(report["coverage"]["controls_confirmed"], 1)
        self.assertEqual(report["coverage"]["satisfied"], 4)
        self.assertEqual(cell(report, "stalled")["actions"], [])
        for target in self.inventory["targets"]:
            target["expected"] = "Verified"
        report = charter.compare(self.manifest, [self.reviewed()], self.inventory)
        self.assertEqual(report["coverage"]["controls_confirmed"], 0)
        self.assertIn("unexpected-verdict", cell(report, "stalled")["reasons"])

    def test_unexercised_and_conflicting_results_are_withheld(self):
        record = self.reviewed()
        cell(record["ledger"])["adequacy"] = "unexercised"
        report = charter.compare(self.manifest, [record], self.inventory)
        self.assertEqual(report["coverage"]["unexercised"], 1)
        self.assertFalse(cell(report)["satisfied"])
        prior = deepcopy(record)
        prior.pop("gates")
        cell(prior["ledger"])["status"] = "Violated"
        report = charter.compare(self.manifest, [prior, dict(self.reviewed(), run_id=2)], self.inventory)
        self.assertIn("conflict", cell(report)["reasons"])
        self.assertFalse(cell(report)["satisfied"])

    def test_repeat_evidence_cannot_be_omitted(self):
        record = self.reviewed()
        record.pop("repeat")
        report = charter.compare(self.manifest, [record], self.inventory)
        self.assertEqual(report["coverage"]["satisfied"], 0)
        self.assertIn("repeat-missing", cell(report)["reasons"])

    def test_scope_identity_survives_remapping_but_detects_scope_reduction(self):
        original = charter.compare(self.manifest, [], self.inventory)
        self.inventory["targets"].reverse()
        for target in self.inventory["targets"]:
            if target["representation"] == "API replay":
                target["model"] = "api"
        mapped = charter.compare(self.manifest, [], self.inventory)
        self.assertEqual(mapped["scope_sha256"], original["scope_sha256"])
        self.assertNotEqual(mapped["charter_sha256"], original["charter_sha256"])
        self.inventory["targets"].pop()
        reduced = charter.compare(self.manifest, [], self.inventory)
        self.assertNotEqual(reduced["scope_sha256"], original["scope_sha256"])

    def test_stale_input_and_disputed_mappings(self):
        for name, value, reason in [
            ("machine", "new-machine", "mapping-mismatch"),
            ("revision", "next", "stale"),
        ]:
            manifest = deepcopy(self.manifest)
            next(m for m in manifest["models"] if m["id"] == "drain")[name] = value
            report = charter.compare(manifest, [self.run_record], self.inventory)
            self.assertEqual(report["coverage"]["stale"], 2)
            self.assertIn(reason, cell(report)["reasons"])
            self.assertIsNone(cell(report)["raw_status"])
        target = self.inventory["targets"][0]
        del target["requirement_sha256"]
        report = charter.compare(self.manifest, [self.reviewed()], self.inventory)
        self.assertIn("unpinned-claim", cell(report)["reasons"])
        self.assertFalse(cell(report)["satisfied"])
        for t in self.inventory["targets"]:
            if t["requirement"] == target["requirement"]:
                t["requirement_sha256"] = "a" * 64
        report = charter.compare(self.manifest, [self.reviewed()], self.inventory)
        self.assertIn("claim-mismatch", cell(report)["reasons"])
        self.assertEqual(report["coverage"]["stale"], 2)

    def test_unlisted_and_unmapped_checks_do_not_disappear(self):
        target = self.inventory["targets"][0]
        target.update(model="undelivered", configuration="new", requirement="unbound")
        report = charter.compare(self.manifest, [self.reviewed()], self.inventory)
        self.assertEqual(len(report["unlisted"]), 1)
        self.assertEqual(report["unlisted"][0]["model"], "drain")
        row = cell(report, "undelivered", "unbound")
        self.assertEqual(row["reasons"], ["missing-model", "missing-requirement"])
        self.assertNotIn("proposed_comparison", row)

    def test_reject_ambiguous_inventories(self):
        first = self.inventory["targets"][0]
        for change in (
            dict(in_scope=1), dict(in_scope=False), dict(machine=" "),
            dict(configuration="elsewhere"), dict(model="other"), dict(expected="Possible"),
            dict(expected="Violated"),
            dict(requirement_sha256="a" * 64), dict(extra=True), dict(model="bad name"),
        ):
            inventory = deepcopy(self.inventory)
            inventory["targets"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                charter.compare(self.manifest, [], inventory)
        for inventory in (dict(self.inventory, targets=[]), dict(self.inventory, component="other"),
                          dict(self.inventory, targets=[first, first])):
            with self.assertRaises(ValueError):
                charter.compare(self.manifest, [], inventory)

    def invoke(self, *args):
        parser = argparse.ArgumentParser()
        charter.register(parser.add_subparsers(dest="action", required=True))
        parsed = parser.parse_args(["charter", str(self.db), *map(str, args)])
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            try:
                charter.dispatch(parsed, parser)
            except SystemExit as exc:
                return exc.code, out.getvalue()
        return 0, out.getvalue()

    def test_cli_review_gate_preserves_report_and_inputs(self):
        inventory = EXAMPLE / "charter.json"
        code, stdout = self.invoke(inventory)
        self.assertEqual(code, 0)
        report = json.loads(stdout)
        self.assertEqual(report["version"], 1)
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "out" / "report.json"
            self.assertEqual(self.invoke(inventory, "-o", output, "--fail-on-review")[0], 1)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
            alias = Path(tmp) / "alias"
            alias.hardlink_to(self.db)
            self.assertEqual(self.invoke(inventory, "-o", alias)[0], 2)
            for suffix in ("-wal", "-shm", "-journal"):
                self.assertEqual(self.invoke(inventory, "-o", str(self.db) + suffix)[0], 2)
            broken = Path(tmp) / "invalid.json"
            broken.write_text('{"schema":"wrong",' + inventory.read_text()[1:])
            self.assertEqual(self.invoke(broken)[0], 2)
