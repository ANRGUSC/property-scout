"""Evidence checks for scalar comparisons and ordered occurrence replay."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from scout import audit, coverage


class AuditComparisons(unittest.TestCase):
    def test_scalar_fast_path_and_nested_json_types(self):
        fields = dict(name="claim", exposure=1, flag=False, trigger=None)
        with patch.object(audit, "_encode", side_effect=AssertionError):
            audit._expect("cell", fields, **fields)
        for actual, expected in ((True, 1), (0, False), (1.0, 1), (-0.0, 0.0),
                                 (dict(path=[True]), dict(path=[1])),
                                 (float("nan"), float("nan"))):
            with self.subTest(actual=actual), self.assertRaises(ValueError):
                audit._expect("cell", dict(value=actual), value=expected)
        with self.assertRaises(ValueError):
            audit._expect("cell", {}, trigger=None)

    def test_repeated_atom_replays_every_occurrence_and_checks_order(self):
        graph = dict(mode="Terminal", initial=[0], atoms=dict(ready="state"),
                     rows=[dict(truth=["ready"], actions=[])])
        job = (("and", "ready", "ready"), ())
        result = dict(verdict="Violated", trace=dict(start=0, prefix=[],
                      cycle=[dict(slot=-1, action="", to=0)]))

        def recorded(_, queries):
            return {query: deepcopy(result) for query in queries}

        cell = dict(status="Verified", coverage=coverage.measure(graph, [job], recorded)[job])

        def replay(candidate):
            return audit._check_coverage("cell", graph, job, "ltl", candidate)

        with patch.object(coverage, "explain", wraps=coverage.explain) as explain:
            self.assertEqual(replay(cell), 2)
            self.assertEqual(explain.call_count, 2)
        for change in ("missing", "extra", "reordered", "wrong type", "wrong edge"):
            altered = deepcopy(cell)
            probes = altered["coverage"]["probes"]
            if change == "missing":
                probes.pop()
            elif change == "extra":
                probes.append(probes[-1])
            elif change == "reordered":
                probes.reverse()
            elif change == "wrong type":
                probes[0]["path"] = [True]
            else:
                probes[1]["result"]["trace"]["cycle"][0]["to"] = 1
            with self.subTest(change=change), self.assertRaises(ValueError):
                replay(altered)
