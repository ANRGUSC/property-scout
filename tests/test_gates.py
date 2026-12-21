"""Quality-gate policy tests. Simulated reviews here are not campaign evidence."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from scout.campaign import execute
from scout.gates import GATE_NAMES, HUMAN, assess


MANIFEST = Path(__file__).resolve().parents[1] / "examples/requirements/campaign.json"


def reviewed(ledger):
    return [dict(model=c["model"], requirement=c["requirement"],
                 manifest_sha256=ledger["manifest_sha256"], evidence_sha256=c["evidence_sha256"],
                 requirement_sha256=c["requirement_sha256"], reviewer="test fixture",
                 **{g: dict(decision="accept", evidence=f"fixture for {g}") for g in HUMAN})
            for c in ledger["cells"]]


def simulate_agreement(ledger):
    """Test the policy with simulated native metadata on portable results."""
    labels = {"ltl": "stateright-tl", "recover": "stateright"}
    for c in ledger["cells"]:
        c["backend"] = labels[c["kind"]]
        c["cross_check"] = dict(backend="portable", engine_sha256=ledger["engines"][c["kind"]],
                                status=c["status"])
        if c["status"] == "Violated":
            c["cross_check"]["trace"] = c["result"]["trace"]
    ledger["backend"] = "mixed" if len(ledger["engines"]) > 1 else ledger["cells"][0]["backend"]
    ledger["engines"] = dict.fromkeys(ledger["engines"], "a" * 64)
    ledger["engine_sha256"] = ledger["engines"].get("ltl")


class Gates(unittest.TestCase):
    def setUp(self):
        self.ledger = execute(MANIFEST, ["drain", "stalled"], backend="portable", coverage=True)
        self.reviews = reviewed(self.ledger)

    def assess(self, **options):
        kwargs = dict(reviews=self.reviews, repeated=True, audited=True)
        return assess(self.ledger, **(kwargs | options))

    def test_no_implicit_promotion_or_lost_violation(self):
        before = deepcopy(self.ledger)
        rows = self.assess(reviews=[])
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(row["status"], "Inconclusive")
            self.assertEqual(tuple(row["gates"]), GATE_NAMES)
            self.assertEqual(len(row["gates"]), 8)
            for g in (*HUMAN, "backend_agreement"):
                self.assertEqual(row["gates"][g]["status"], "unknown")
        failed = next(c for c in rows if c["raw_status"] == "Violated")
        self.assertTrue(failed["trace"]["cycle"])
        self.assertTrue(failed["result"]["trace"]["cycle"])
        failed["trace"]["cycle"].clear()
        self.assertEqual(self.ledger, before)

    def test_all_gates_retain_both_outcomes(self):
        simulate_agreement(self.ledger)
        rows = self.assess()
        self.assertEqual([r["status"] for r in rows],
                         ["Verified", "Verified", "Violated", "Verified"])
        for row in rows:
            self.assertTrue(all(g["status"] == "pass" for g in row["gates"].values()))
            self.assertEqual(row["reviewer"], "test fixture")

    def test_reviews_require_scope_and_pair_matching(self):
        simulate_agreement(self.ledger)
        for key in ("manifest_sha256", "evidence_sha256", "requirement_sha256"):
            stale = deepcopy(self.reviews)
            stale[0][key] = "0" * 64
            first, second, *_ = self.assess(reviews=stale)
            self.assertEqual(first["status"], "Inconclusive")
            self.assertNotIn("reviewer", first)
            self.assertEqual(second["status"], "Verified")
        self.ledger["cells"] = self.ledger["cells"][:2]
        self.assertEqual([r["status"] for r in self.assess()], ["Verified", "Verified"])

    def test_reject_and_observed_rerun_audit_evidence(self):
        simulate_agreement(self.ledger)
        for g in HUMAN:
            reject = deepcopy(self.reviews)
            reject[0][g]["decision"] = "reject"
            first = self.assess(reviews=reject)[0]
            self.assertEqual(first["status"], "Inconclusive")
            self.assertEqual(first["gates"][g]["status"], "fail")
        for opt, gate in (("audited", "reproducibility"), ("repeated", "determinism")):
            first = self.assess(**{opt: False})[0]
            self.assertEqual(first["status"], "Inconclusive")
            self.assertEqual(first["gates"][gate]["status"], "unknown")
            with self.assertRaises(ValueError):
                self.assess(**{opt: "yes"})

    def test_review_validation_also_covers_unselected_models(self):
        bad = self.reviews[0]
        for entries in ({}, [bad, bad], [dict(bad, reviewer=" ")],
                        [dict(bad, manifest_sha256="not a digest")],
                        [dict(bad, assumptions={"decision": True, "evidence": "ok"})],
                        [dict(bad, fidelity={"decision": "accept", "evidence": ""})],
                        [dict(bad, model="unused", audited=True)]):
            with self.assertRaises(ValueError):
                self.assess(reviews=entries)

    def test_reachability_and_sensitivity_block_untested_success(self):
        simulate_agreement(self.ledger)
        c = self.ledger["cells"][0]
        for adequacy, exposure, outcome in (("unexercised", 0, "fail"),
                                            ("fair-execution-exposure-unchecked", 3, "unknown")):
            c.update(adequacy=adequacy, exposure=exposure)
            row = self.assess()[0]
            self.assertEqual(row["gates"]["reachability"]["status"], outcome)
            self.assertEqual(row["status"], "Inconclusive")
        c.update(adequacy="trigger-reached", exposure=3)
        c["coverage"]["probes"].pop()
        self.assertEqual(self.assess()[0]["gates"]["non_vacuity"]["status"], "fail")
        c["coverage"]["status"] = "vacuous"
        self.assertEqual(self.assess()[0]["gates"]["non_vacuity"]["status"], "fail")
        del c["coverage"]
        self.assertEqual(self.assess()[0]["gates"]["non_vacuity"]["status"], "unknown")

    def test_agreement_needs_distinct_conclusive_checkers(self):
        simulate_agreement(self.ledger)
        check = self.ledger["cells"][0]["cross_check"]
        for status, outcome in (("Violated", "fail"), ("Inconclusive", "unknown")):
            check["status"] = status
            row = self.assess()[0]
            self.assertEqual(row["gates"]["backend_agreement"]["status"], outcome)
            self.assertEqual(row["status"], "Inconclusive")
        check.update(status="Verified", engine_sha256=self.ledger["engine_sha256"])
        self.assertEqual(self.assess()[0]["status"], "Inconclusive")

    def test_recovery_and_unconditional_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.json"
            data = json.loads(MANIFEST.read_text())
            data["requirements"] = [dict(id="recovery", reference="contract",
                                         statement="Empty is recoverable.", formula="empty",
                                         kind="recover")]
            for spec in data["models"]:
                (path.parent / spec["path"]).write_bytes((MANIFEST.parent / spec["path"]).read_bytes())
            path.write_text(json.dumps(data))
            self.ledger = execute(path, ["drain", "stalled"], backend="portable")
        simulate_agreement(self.ledger)
        self.reviews = reviewed(self.ledger)
        clean, trap = self.assess()
        self.assertEqual((clean["status"], trap["status"]), ("Verified", "Violated"))
        self.assertTrue(trap["trace"]["trap_reachable_states"])
        self.ledger["cells"][0]["result"]["trap_states"] = 1
        self.assertEqual(self.assess()[0]["status"], "Inconclusive")
