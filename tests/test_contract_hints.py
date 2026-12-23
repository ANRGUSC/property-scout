import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scout import contract_hints
from scout.campaign import formula
from scout.patterns import A, F, G, I, N, O, X


class HintsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.graph = dict(format="scout/1", mode="Terminal", initial=[0],
                          atoms=dict(stop="step", empty="state", stopped="state"),
                          rows=[dict(truth=[], actions=[dict(name="stop", truth=["stop"], to=1)]),
                                dict(truth=["empty", "stopped"], actions=[])])

    def source(self, name, content):
        path = self.root / name
        path.write_text(content, encoding="utf8")
        return path

    def test_static_assertions(self):
        source = self.source("test_queue.py", '''raise RuntimeError("must never execute")
def test_stop(self):
    stop()
    assert (stopped and
            not empty), "message"
    self.assertFalse(empty or stopped)
    self.assertTrue(stopped)
''')
        result = contract_hints.report(self.graph, [source])
        self.assertTrue(result["review_required"])
        self.assertEqual(result["refused"], [])
        rows = result["candidates"]
        self.assertEqual([r["formula"] for r in rows],
                         [G(I("stop", X(A("stopped", N("empty"))))),
                          G(N(O("empty", "stopped"))), G("stopped")])
        self.assertEqual(rows[0]["trigger"], "stop")
        self.assertEqual(rows[0]["provenance"], dict(
            kind="assertion", line=4, start=3, end=5, path=str(source),
            sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            excerpt='    stop()\n    assert (stopped and\n            not empty), "message"'))
        for row in rows:
            self.assertEqual(formula(json.loads(json.dumps(row["formula"])), self.graph["atoms"]),
                             row["formula"])

    def test_api_and_docs(self):
        api = self.source("queue.py", '''def stop():
    """Close the queue.
    Requires: not stopped
    Ensures: stopped
    """
''')
        docs = self.source("docs.md", """# Queue
- Always empty.
Never stopped
Before stop, not empty.
After stop, immediately stopped.
After stop, eventually empty.
""")
        result = contract_hints.report(self.graph, [api, docs])
        self.assertEqual(result["refused"], [])
        self.assertEqual([r["formula"] for r in result["candidates"]], [
            G(I("stop", N("stopped"))), G(I("stop", X("stopped"))),
            G("empty"), G(N("stopped")), G(I("stop", N("empty"))),
            G(I("stop", X("stopped"))), G(I("stop", X(F("empty"))))])
        self.assertEqual([r["provenance"]["line"] for r in result["candidates"]],
                         [3, 4, 2, 3, 4, 5, 6])

    def test_refusals(self):
        api = self.source("queue.py", '''def stop():
    """Ensures: stopped unless retry"""
    if empty:
        assert stopped
    assert check()
    assert stop
    assert unknown
    queue.stop()
    assert stopped
    self.assertTrue(stopped, empty)
''')
        docs = self.source("docs.txt", """After stop, stopped.
After empty, eventually stopped.
Always stop.
Never unknown
Before stop, eventually stopped.
After stop, eventually empty unless retry.
""")
        result = contract_hints.report(self.graph, [api, docs])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(len(result["refused"]), 13)
        for row in result["refused"]:
            self.assertTrue(row["reason"])
            self.assertIn("excerpt", row["provenance"])

    def test_invalid_inputs(self):
        with self.assertRaises(SyntaxError):
            contract_hints.report(self.graph, [self.source("broken.py", "assert (")])
        with self.assertRaises(ValueError):
            contract_hints.report(self.graph, [self.source("queue.sh", "Always empty")])
        self.graph["initial"] = [9]
        with self.assertRaises(ValueError):
            contract_hints.report(self.graph, [self.source("check.py", "assert empty")])

    def test_cli(self):
        parser = argparse.ArgumentParser()
        contract_hints.register(parser.add_subparsers(dest="task"))
        src = self.source("queue.py", "assert empty")
        graph = self.source("queue.json", json.dumps(self.graph))
        output = self.root / "review.json.gz"
        args = parser.parse_args(["hints", str(graph), str(src), "-o", str(output)])
        contract_hints.execute(args, parser)
        original = output.read_bytes()
        self.assertEqual(json.loads(gzip.decompress(original))["candidates"][0]["formula"],
                         ["always", "empty"])
        with self.assertRaises(SystemExit) as error:
            contract_hints.execute(args, parser)
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(output.read_bytes(), original)
