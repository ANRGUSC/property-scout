"""Check fixture realization, checkpoint reuse, and failure-sensitive scoring."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.v22 import fixtures, manual, oracle, scout_arm


class LocalEvaluation(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.frozen = self.root / "fixtures"
        fixtures.prepare(self.frozen)
        self.output = self.root / "manual"
        self.output.mkdir()
        self.answer_key = oracle.adjudication(self.frozen)

    def test_manual_claims_replay_and_resume(self):
        manual.run(self.output, self.frozen)
        with patch.object(manual, "check", side_effect=AssertionError("already checked")):
            manual.run(self.output, self.frozen)
        report = manual.review(self.output, self.frozen)
        score = oracle.score(self.answer_key, report["decisions"])
        self.assertEqual((score["points"], score["possible"]), (9, 9))
        self.assertEqual(report["control_witness_replays"], 3)

    def test_incorrect_evidence_loses_points(self):
        manual.run(self.output, self.frozen)
        decisions = manual.review(self.output, self.frozen)["decisions"]
        decisions[0]["complete"] = False
        decisions[1]["witness"] = ["inspect"]
        decisions[2]["trigger_hits"] = 1
        decisions.pop()
        decisions.append(decisions[-1])
        score = oracle.score(self.answer_key, decisions)
        self.assertEqual((score["points"], score["possible"]), (4, 9))

    def test_mutated_graph_is_rejected(self):
        path = self.frozen / "queue-changed.json"
        packet = json.loads(path.read_bytes())
        packet["rows"][0]["actions"][1]["to"] = 0
        fixtures.save(path, packet)
        with self.assertRaisesRegex(ValueError, "graph"):
            oracle.adjudication(self.frozen)

    def test_scout_preserves_pending_and_separates_exposure(self):
        packet = fixtures.load(self.frozen / "scheduler-idle-only.json")
        evidence = dict(state_count=1, hits={"settled": 1}, result=dict(verdict="Verified"))
        result = dict(model="scheduler-idle-only", id=fixtures.CLAIM, first=evidence, repeat=evidence,
                      status="incomplete", reasons=["constant-observable"], review_required=True,
                      graph_sha256=fixtures.fingerprint(packet), evidence_sha256="example")
        row, replays = scout_arm.decision(result, packet)
        self.assertEqual((row["status"], row["tool_status"], replays), ("unexercised", "incomplete", 0))
        self.assertTrue(row["tool_review_required"])
        result["reasons"].append("repeat-disagreement")
        row, _ = scout_arm.decision(result, packet)
        self.assertFalse(row["complete"])
        self.assertEqual(row["status"], "incomplete")


if __name__ == "__main__":
    unittest.main()
