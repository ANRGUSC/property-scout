import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scout.adapters import graph, quotient
from scout.branching import discover, recheck, recoverable
from scout.engine import run


def sample(trap=False):
    return graph([0], lambda s: ([("finish", 1), ("wait", 2)] if s == 0
                                 else [("retry", 0)] if s == 2 and not trap else []),
                 {"done": lambda s: s == 1, "start": lambda s: s == 0,
                  "recovered": lambda s: s == 1}, {})


class Branching(unittest.TestCase):
    def test_recovery_not_universal_eventuality(self):
        g = sample()
        self.assertEqual(len(recoverable(g, "done")), 3)
        self.assertEqual(run(g, [(("eventually", "done"), ())])[(("eventually", "done"), ())]["verdict"], "Violated")
        report = discover(g)
        self.assertTrue(all(c["result"]["verdict"] == "Verified" for c in report["cards"]))
        diff = recheck(sample(True), json.loads(json.dumps(report)))
        self.assertTrue(diff["regressions"])
        self.assertTrue(any(c["result"].get("trap_states") == 1 for c in diff["cards"]))
        self.assertTrue(any(c["kind"] == "ctlstar" for c in report["cards"]))

    def test_conditional_and_shared_path(self):
        g = graph([0], lambda s: [("a", 1), ("b", 2)] if s == 0 else [],
                  {"doneA": lambda s: s == 1, "doneB": lambda s: s == 2}, {})
        report = discover(g)
        self.assertEqual(len(report["cards"]), 3)
        self.assertTrue(all(c["result"]["verdict"] == "Violated" for c in report["cards"]))
        self.assertTrue(all(c["result"]["trace"]["cycle"] == [] for c in report["cards"]))

    def test_quotient(self):
        g = graph([0, 1], lambda s: [("finish", s+2)] if s < 2 else [],
                  {"done": lambda s: s >= 2}, {})
        h, mapping = quotient(g, [0, 0, 1, 1])
        self.assertEqual(mapping, [0, 0, 1, 1])
        self.assertEqual(len(h["rows"]), 2)
        self.assertEqual(discover(h)["cards"][0]["result"]["verdict"], "Verified")
        with self.assertRaises(ValueError):
            quotient(g, [0, 1, 0, 1])

    def test_history_cli(self):
        g = graph([0], lambda s: [("invoke", 1)] if s == 0 else [("return", 2)] if s == 1 else [],
                  {"done": lambda s: s == 2}, {})
        mapping = dict(kind="register", initial=0, actions={
            "invoke": {"invoke": 1, "op": "read"}, "return": {"return": 1, "value": 0}})
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"g.json").write_text(json.dumps(g))
            (d/"m.json").write_text(json.dumps(mapping))
            cmd = [sys.executable, "-m", "scout", "history", str(d/"g.json"),
                   "--mapping", str(d/"m.json"), "-o", str(d/"out.jsonl")]
            subprocess.run(cmd, check=True)
            report = json.loads((d/"out.jsonl").read_text())
            self.assertEqual(report["report"]["verdict"], "Verified")
            proc = subprocess.run(cmd + ["--max-depth", "1"])
            self.assertEqual(proc.returncode, 2)

    def test_schema_and_budget(self):
        g = sample()
        r = discover(g, budget=1)
        self.assertEqual(len(r["cards"]), 1)
        self.assertGreater(r["candidates"], 1)
        with self.assertRaises(ValueError):
            recheck(dict(g, mode="Tlc"), r)
        with self.assertRaises(ValueError):
            run(g, [("done", (("done", False),))], kind="recover")
