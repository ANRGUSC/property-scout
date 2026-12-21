import copy
import unittest
from unittest.mock import patch

from scout.engine import check_graph, run


class EngineIds(unittest.TestCase):
    def setUp(self):
        self.g = dict(format="scout/1", initial=[2], mode="Terminal", atoms={"p": "state"},
                      rows=[dict(truth=[], actions=[]), dict(truth=["p"], actions=[]),
                            dict(truth=[], actions=[dict(name="go", to=t, truth=[])
                                                    for t in (1, 0)])])

    def test_preserve_external_ids_and_slots(self):
        original = copy.deepcopy(self.g)
        job = ("p", ())
        trace = dict(start=0, prefix=[dict(slot=1, action="go", to=2)],
                     cycle=[dict(slot=-1, action="", to=2)])
        with patch("scout.engine._run_dense",
                   return_value={job: dict(verdict="Violated", trace=trace)}) as checker:
            actual = run(self.g, [job])[job]["trace"]
        dense = checker.call_args.args[0]
        self.assertEqual(dense["initial"], [0])
        self.assertEqual([a["to"] for a in dense["rows"][0]["actions"]], [1, 2])
        self.assertEqual(actual["start"], 2)
        self.assertEqual(actual["prefix"], [dict(slot=1, action="go", to=0)])
        self.assertEqual(actual["cycle"][0]["to"], 0)
        self.assertEqual(self.g, original)

    def test_all_root_types_checked_before_deduplication(self):
        for invalid in (False, 0.0):
            with self.assertRaisesRegex(ValueError, "invalid state"):
                check_graph(dict(self.g, initial=[2, 0, invalid]))
