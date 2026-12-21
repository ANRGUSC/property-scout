"""Revision gates operate on local evidence, without invoking a native checker."""
from copy import deepcopy
import unittest

from scout.campaign import compare_ledgers


def ledger():
    cell = dict(model="queue", requirement="drains", reference="contract.md",
                statement="The queue drains.", backend="stateright-tl", kind="ltl",
                revision="v1", bounds="capacity 3", graph_states=8, termination_mode="Terminal",
                graph_sha256="a"*64, evidence_sha256="b"*64, requirement_sha256="c"*64,
                status="Verified", result={"verdict": "Verified"},
                adequacy="trigger-reached", exposure=2)
    return dict(schema="scout-campaign-result/1", component="queue", backend="stateright-tl",
                engine_sha256="d"*64, engines={"ltl": "d"*64}, manifest_sha256="e"*64,
                limits={"seconds_per_model_query_kind": 10, "product_nodes": 100},
                cells=[cell], review_queue=[])


def mixed():
    report = ledger()
    report.update(backend="mixed", engines={"ltl": "d"*64, "recover": "f"*64})
    report["cells"].append(dict(report["cells"][0], requirement="can-empty",
                               kind="recover", backend="stateright", requirement_sha256="1"*64,
                               statement="Empty is reachable from every state."))
    return report


class Comparison(unittest.TestCase):
    def setUp(self):
        self.a, self.b = ledger(), ledger()
        self.row = self.b["cells"][0]

    def diff(self):
        return compare_ledgers(self.a, self.b)

    def reasons(self):
        return [x["reason"] for x in self.diff()["review_queue"]]

    def test_reordered_cells_same_and_no_mutation(self):
        a, b = mixed(), mixed()
        b["cells"].reverse()
        saved = deepcopy(b)
        self.assertEqual(compare_ledgers(a, a), compare_ledgers(a, b))
        self.assertEqual(b, saved)
        self.assertEqual(compare_ledgers(a, b)["review_queue"], [])

    def test_adding_recovery_does_not_reclassify_ltl(self):
        diff = compare_ledgers(self.a, mixed())
        self.assertEqual([c["change"] for c in diff["changes"]], ["added", "unchanged"])
        self.assertFalse(diff["review_queue"])
        self.assertEqual(compare_ledgers(mixed(), self.a)["review_queue"][0]["reason"],
                         "removed")

    def test_native_checker_changes_scoped_per_query_kind(self):
        for kind, req in (("ltl", "drains"), ("recover", "can-empty")):
            b = mixed()
            b["engines"][kind] = "0"*64
            if kind == "ltl":
                b["engine_sha256"] = "0"*64
            queue = compare_ledgers(mixed(), b)["review_queue"]
            self.assertEqual([(q["requirement"], q["reason"]) for q in queue],
                             [(req, "checker-or-limits-changed")])

    def test_recover_only_uses_recovery_digest(self):
        b = mixed()
        b.update(cells=b["cells"][1:], backend="stateright", engine_sha256=None)
        del b["engines"]["ltl"]
        self.assertFalse(compare_ledgers(b, b)["review_queue"])
        del b["engines"]["recover"]
        self.assertEqual(compare_ledgers(b, b)["review_queue"][0]["reason"],
                         "incomplete-evidence")

    def test_portable_and_secondary_checker(self):
        self.b["backend"] = self.row["backend"] = "portable"
        self.assertEqual(self.reasons(), ["checker-or-limits-changed"])
        self.assertFalse(compare_ledgers(self.b, self.b)["review_queue"])
        self.b["backend"] = self.row["backend"] = "stateright-tl"
        self.row["cross_check"] = dict(backend="portable", engine_sha256="f"*64,
                                       status="Inconclusive")
        self.assertEqual(self.reasons(),
                         ["checker-or-limits-changed", "cross-check-inconclusive"])
        self.row["cross_check"]["status"] = "Violated"
        self.assertEqual(compare_ledgers(self.b, self.b)["review_queue"][0]["reason"],
                         "incomplete-evidence")

    def test_secondary_changes_do_not_hide_other_issues(self):
        self.b["limits"]["product_nodes"] += 1
        self.row.update(bounds="capacity 4", status="Violated",
                        result={"verdict": "Violated", "trace": {}})
        self.assertEqual(self.diff()["changes"][0]["change"], "checker-or-limits-changed")
        self.assertEqual(self.reasons(), ["checker-or-limits-changed",
                                          "claim-or-model-scope-changed", "replay-counterexample"])

    def test_regression_requires_matching_evidence(self):
        self.row.update(status="Violated", result={"verdict": "Violated", "trace": {}},
                        graph_sha256="5"*64, evidence_sha256="6"*64)
        self.assertEqual(self.diff()["changes"][0]["change"], "new-violation")
        self.assertEqual(self.reasons(), ["replay-counterexample"])
        self.a["cells"][0].update(adequacy="no-trigger-declared", exposure=None)
        self.assertEqual(self.diff()["changes"][0]["change"],
                         "new-violation-baseline-exposure-unconfirmed")
        self.a["cells"][0].pop("requirement_sha256")
        self.row.pop("requirement_sha256")
        self.assertEqual(self.diff()["changes"][0]["change"], "incomplete-evidence")
        self.assertIn("incomplete-evidence", self.reasons())

    def test_exposure_loss_and_persistent_vacuity(self):
        self.row.update(graph_sha256="6"*64, evidence_sha256="5"*64, exposure=1)
        self.assertFalse(self.reasons())
        self.assertEqual(self.diff()["changes"][0]["candidate_exposure"], 1)
        self.row.update(adequacy="unexercised", exposure=0)
        self.assertEqual(self.reasons(), ["exposure-lost", "unexercised"])
        self.assertEqual(compare_ledgers(self.b, self.b)["review_queue"][0]["reason"],
                         "unexercised")
        self.assertFalse(compare_ledgers(self.b, self.a)["review_queue"])

    def test_existing_issues_gate_even_with_empty_summary(self):
        self.row.update(status="Inconclusive", result={"verdict": "Inconclusive"},
                        adequacy="fair-execution-exposure-unchecked")
        self.a = deepcopy(self.b)
        self.assertEqual(self.reasons(), ["resolve-inconclusive",
                                          "fair-execution-exposure-unchecked"])

    def test_contradictory_same_graph_result_or_inconsistent_verdict(self):
        self.a["cells"][0].update(status="Violated", result={"verdict": "Violated", "trace": {}})
        self.assertEqual(self.reasons(), ["conflicting-evidence"])
        self.row["result"] = {"verdict": "Inconclusive"}
        self.assertEqual(self.diff()["changes"][0]["candidate_issues"], ["result.verdict"])
        self.assertIn("incomplete-evidence", self.reasons())

    def test_legacy_digest_and_missing_checker_identity(self):
        for report in (self.a, self.b):
            del report["engines"]
            del report["cells"][0]["backend"], report["cells"][0]["kind"]
            report["limits"] = {"seconds_per_model": 10, "product_nodes": 100}
        self.assertFalse(self.reasons())
        for report in (self.a, self.b):
            del report["engine_sha256"]
        self.assertEqual(self.reasons(), ["incomplete-evidence"])

    def test_invalid_shape_and_types(self):
        for invalid in (None, [], dict(self.b, component="other"), dict(self.b, cells=[]),
                        dict(self.b, cells=[self.row] * 2), dict(self.b, manifest_sha256="x"),
                        dict(self.b, limits={}), dict(self.b, engines=[]),
                        dict(self.b, limits={"product_nodes": True, "seconds_per_model": 1})):
            with self.subTest(report=invalid), self.assertRaises(ValueError):
                compare_ledgers(self.a, invalid)
        for name, value in (("exposure", False), ("exposure", -1), ("status", "Success"),
                            ("graph_states", 0), ("model", "a b"), ("kind", "other"),
                            ("termination_mode", "unknown"), ("adequacy", "probably")):
            with self.subTest(field=name), self.assertRaises(ValueError):
                compare_ledgers(self.a, dict(self.b, cells=[dict(self.row, **{name: value})]))

    def test_inconsistent_and_sparse_matrix(self):
        b = mixed()
        b["cells"][1]["bounds"] = "capacity 4"
        with self.assertRaisesRegex(ValueError, "inconsistent model"):
            compare_ledgers(self.a, b)
        b = mixed()
        b["cells"][1]["model"] = "other"
        with self.assertRaisesRegex(ValueError, "missing model"):
            compare_ledgers(self.a, b)

    def test_coverage_review_and_dropped_probe_gate(self):
        self.a["cells"][0]["coverage"] = dict(status="sensitive", probes=[{"atom": "empty"}])
        self.assertEqual(self.reasons(), ["coverage-dropped"])
        self.assertEqual(self.diff()["changes"][0]["change"], "coverage-changed")
        for status in ("vacuous", "inconclusive"):
            self.row["coverage"] = dict(status=status, probes=[{"atom": "empty"}])
            self.assertEqual(self.reasons(), ["coverage-" + status])
        self.row["coverage"] = dict(status="sensitive", probes=[])
        self.assertIn("incomplete-evidence", self.reasons())
        self.row["coverage"] = dict(status="sensitive", probes=[{"atom": "empty"}])
        self.assertFalse(self.reasons())

    def test_embedded_formula_change_even_if_same_digest(self):
        self.a["cells"][0]["formula"] = ["eventually", "empty"]
        self.row["formula"] = ["always", "empty"]
        self.assertEqual(self.reasons(), ["claim-or-model-scope-changed"])
