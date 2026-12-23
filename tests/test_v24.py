import unittest
from evaluation.v24.score import score, read
from evaluation.v24.measure import measure


class StudyTest(unittest.TestCase):
    def test_scores(self):
        trials = read("trials")
        result = score(read("results"), read("reference"), trials)
        self.assertEqual(result["quality"]["candidate"]["Verified"], 96)
        self.assertEqual(result["editing"]["assisted"]["correct"], 60)
        trials["counter"]["manual"]["worker"] = "A"
        with self.assertRaises(ValueError):
            score(read("results"), read("reference"), trials)

    def test_frozen_observations(self):
        self.assertEqual(measure(), read("results"))
