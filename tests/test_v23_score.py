import unittest

from evaluation.v23.score import read, score


class FrozenScore(unittest.TestCase):
    def setUp(self):
        self.inputs = [read(n) for n in ("reference", "results", "review", "trials")]

    def test_observed(self):
        result = score(*self.inputs)
        self.assertEqual(result["selected"], 13)
        for key, expected in (("match", 13), ("transfer", 42), ("incidental", 17)):
            self.assertEqual(sum(r[key] for r in result["cases"].values()), expected)

    def test_wrong_answer(self):
        self.inputs[-1][0]["answer"][0] = []
        with self.assertRaisesRegex(ValueError, "incorrect authoring"):
            score(*self.inputs)

    def test_missing_pair(self):
        self.inputs[-1].pop()
        with self.assertRaisesRegex(ValueError, "incomplete pairs"):
            score(*self.inputs)

    def test_duplicate_credit(self):
        self.inputs[2]["queue"][3][0] = 5
        with self.assertRaisesRegex(ValueError, "invalid credit"):
            score(*self.inputs)

    def test_unlinked_match(self):
        self.inputs[2]["sqlite"][0][0] = "match"
        with self.assertRaisesRegex(ValueError, "bad review"):
            score(*self.inputs)
