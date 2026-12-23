import copy
import json
from pathlib import Path
import unittest

from scout.induce_cli import report


class Training(unittest.TestCase):
    def test_separate_configurations(self):
        root = Path(__file__).resolve().parents[1] / "examples" / "requirements"
        a, b = [json.loads((root / f"{name}.json").read_text()) for name in ("drain", "stalled")]
        with self.assertRaisesRegex(ValueError, "duplicate training"):
            report(a, train=[a])
        with self.assertRaisesRegex(ValueError, "duplicates training"):
            report(a, train=[b], against=b)
        test = copy.deepcopy(a)
        test["rows"][0]["actions"][0]["name"] = "third"
        out = report(a, train=[b], against=test)
        self.assertEqual(len(out["training"]), 2)
        self.assertTrue(out["candidates"])
        self.assertTrue(all("transfer" in row for row in out["candidates"]))
        with self.assertRaisesRegex(ValueError, "requires --train"):
            report(a, responses=True)
        self.assertEqual(report(a, train=[b], responses=True)["family"], "responses")
