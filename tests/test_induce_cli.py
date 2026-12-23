import copy
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scout.induce_cli import report


def sample():
    return dict(format="scout/1", mode="Terminal", initial=[0],
                atoms=dict(start="step", active="state"),
                rows=[dict(truth=[], actions=[dict(name="go", truth=["start"], to=1)]),
                      dict(truth=["active"], actions=[])])


class TransferTest(unittest.TestCase):
    def test_target_cannot_change_selection(self):
        source = sample()
        target = copy.deepcopy(source)
        target["rows"][1]["truth"] = []
        data = report(source, against=target)
        self.assertTrue(data["review_required"])
        rows = data["candidates"]
        self.assertEqual(rows[0]["transfer"]["verdict"], "Violated")
        self.assertIn("replay", rows[0]["transfer"])
        self.assertEqual([r["formula"] for r in rows],
                         [r["formula"] for r in report(source)["candidates"]])
        target["rows"][0]["actions"][0]["truth"] = []
        for row in report(source, against=target)["candidates"]:
            self.assertEqual(row["transfer"], dict(verdict="Unexercised", support=0))
        del target["atoms"]["start"]
        with self.assertRaisesRegex(ValueError, "same atom"):
            report(source, against=target)

    def test_exclusive_gzip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "example.json"
            src.write_text(json.dumps(sample()), encoding="utf8")
            dst = Path(tmp) / "review.json.gz"
            cmd = [sys.executable, "-m", "scout", "induce", str(src), "--against",
                   str(src), "-o", str(dst)]
            subprocess.run(cmd, check=True)
            original = dst.read_bytes()
            self.assertEqual(json.loads(gzip.decompress(original))["candidates"][0]
                             ["transfer"]["verdict"], "Verified")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
            self.assertEqual(dst.read_bytes(), original)
