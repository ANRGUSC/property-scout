"""Public arithmetic checks requiring neither native engines nor event databases."""
import copy
import unittest

from evaluation import container_report
from evaluation.real import adjudicate, confirm, rescore, timing


class PublicEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = adjudicate.read(timing.RESULTS / "confirmation.json")
        cls.events = adjudicate.read(timing.RESULTS / "timing.json")

    def test_reconstruct_and_plot_all_endpoints(self):
        timing.audit(self.events, timing.RESULTS)
        confirm.audit(self.study)
        output = container_report.render(self.study)
        for token in ("@data", "@gain", "@rows", "@saved"):
            self.assertNotIn(token, output)
        self.assertEqual(output.count("<tr>"), 4)
        self.assertNotIn("<script src", output)

    def test_review_accounting(self):
        result = adjudicate.read(timing.RESULTS / "review.json")
        self.assertEqual(rescore.summarize(self.events, result["samples"]), result)
        for missing in ("optimized1", "optimized3", "cold"):
            samples = copy.deepcopy(result["samples"])
            del samples[missing]
            with self.assertRaises(ValueError):
                rescore.summarize(self.events, samples)

    def test_reject_changed_cost_or_order(self):
        for field in ("order", "verdict", "cost", "rounds"):
            with self.subTest(field):
                obj = copy.deepcopy(self.study)
                row = obj["rounds"][1]
                if field == "order":
                    row["execution_order"].reverse()
                elif field == "verdict":
                    row["equal_cpu"]["arms"]["batch"]["validated"] -= 1
                elif field == "cost":
                    row["arms"]["batch"]["review_cpu"] += 20
                else:
                    obj["rounds"].pop()
                with self.assertRaises(ValueError):
                    confirm.audit(obj)
