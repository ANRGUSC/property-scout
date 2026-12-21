"""Replay and contract drift must invalidate a score."""
import json
import unittest
from unittest.mock import patch

from . import capture, verify


class ReplayTests(unittest.TestCase):
    def test_recovery_path_detects_actual_api_drift(self):
        data = capture.capture("sqlite2")
        trace = dict(start=0, prefix=[dict(action="put0", to=2)], cycle=[])
        verify.replay("sqlite2", data, trace)
        observe = capture.observe

        def changed(name, commands):
            answer = observe(name, commands)
            if commands:
                answer[1] = "invalid"
            return answer

        with patch.object(capture, "observe", changed), self.assertRaisesRegex(ValueError, "API reply"):
            verify.replay("sqlite2", data, trace)

    def test_probe_home_and_invalid_cycle(self):
        data = capture.capture("permits1")
        trace = dict(start=0, prefix=[], cycle=[dict(action="probe", to=0)])
        verify.replay("permits1", data, trace)
        trace["cycle"] = [dict(action="acquire", to=1)]
        with self.assertRaisesRegex(ValueError, "cycle not closed"):
            verify.replay("permits1", data, trace)

    def test_types_and_wrong_target(self):
        with self.assertRaisesRegex(ValueError, "state mismatch"):
            verify.compare([0, False, 1], [0, 0, 1], "state mismatch")
        observed = capture.capture("stream1")
        trace = dict(start=0, prefix=[dict(action="read", to=0)], cycle=[])
        with self.assertRaisesRegex(ValueError, "wrong replay target"):
            verify.replay("stream1", observed, trace)

    def test_published_counts_and_oracle(self):
        result = json.loads((verify.HERE / "results.json").read_text())
        self.assertEqual(result["predictions_sha256"], verify.FROZEN)
        verdicts = verify.oracle.predict()
        for family, row in result["families"].items():
            for model, claims in row["verdicts"].items():
                self.assertEqual([claims[req["id"]] for req in verify.requirements(family)],
                                 verdicts[model]["verdicts"])
        self.assertEqual(result["totals"]["Verified"] + result["totals"]["Violated"], 45)
