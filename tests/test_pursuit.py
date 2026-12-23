import gzip
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scout import pursuit
from scout.induce_cli import report


def sample(name, labels=("a", "b"), active=True):
    edge = dict(name=name, truth=list(labels), to=1)
    return dict(format="scout/1", mode="Terminal", initial=[0],
                atoms=dict(a="step", b="step", active="state"),
                rows=[dict(truth=[], actions=[edge]),
                      dict(truth=["active"] if active else [], actions=[])])


class PursuitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "checks.sqlite"
        self.frozen = report(sample("train"))
        self.targets = [sample("bad", active=False), sample("good"), sample("silent", ())]

    def test_split_and_replay(self):
        whole = pursuit.pursue(self.frozen, self.targets, ":memory:", 100)
        first = pursuit.pursue(self.frozen, self.targets, self.db, 2)
        self.assertEqual(first["counts"]["Pending"], 10)
        events = [self.frozen["candidates"][r["candidate"]]["trigger"]
                  for r in first["attempts"]]
        self.assertEqual(set(events), {"a", "b"})
        last = pursuit.pursue(self.frozen, reversed(self.targets), self.db, 100)
        self.assertEqual(whole["attempts"], first["attempts"] + last["attempts"])
        self.assertEqual(last["results"], whole["results"])
        self.assertEqual(last["counts"]["Unexercised"], 4)
        self.assertEqual(last["counts"]["Violated"], 2)
        with patch.object(pursuit, "check_one", side_effect=AssertionError):
            with patch.object(pursuit, "explain", wraps=pursuit.explain) as replay:
                again = pursuit.pursue(self.frozen, self.targets, self.db, 10)
                self.assertEqual(replay.call_count, 2)
                self.assertEqual(again["attempts"], [])
                self.assertEqual(again["results"], whole["results"])

    def test_retest_refutation_on_added_graph(self):
        self.frozen["candidates"].reverse()
        pursuit.pursue(self.frozen, self.targets[:1], self.db, 4)
        result = pursuit.pursue(self.frozen, self.targets[:2], self.db, 2)
        phases = [self.frozen["candidates"][r["candidate"]]["phase"]
                  for r in result["attempts"]]
        self.assertEqual(phases, ["next", "next"])

    def test_inconclusive(self):
        def run(limit):
            return pursuit.pursue(self.frozen, self.targets[1:2], self.db, 4, limit)
        self.assertEqual(run(1)["counts"]["Inconclusive"], 4)
        self.assertEqual(run(1)["attempts"], [])
        self.assertEqual(run(1000)["counts"]["Verified"], 4)
        self.assertEqual(run(2000)["attempts"], [])

    def test_interruption(self):
        original = pursuit.check_one

        def fail(*args):
            if mock.call_count == 2:
                raise KeyboardInterrupt
            return original(*args)

        with patch.object(pursuit, "check_one", side_effect=fail) as mock:
            with self.assertRaises(KeyboardInterrupt):
                pursuit.pursue(self.frozen, self.targets, self.db, 4)
        inspect = pursuit.pursue(self.frozen, self.targets, self.db, 0)
        self.assertEqual(inspect["remaining"], 11)
        with sqlite3.connect(self.db) as db:
            saved, = db.execute("SELECT suggestions FROM pursuit_studies").fetchone()
            self.assertEqual(json.loads(saved), json.loads(json.dumps(self.frozen)))
        db.close()

    def test_reject_before_recording(self):
        wrong = sample("wrong")
        wrong["atoms"]["a"] = "state"
        for targets in ([sample("train")], self.targets * 2, [*self.targets, wrong]):
            with self.assertRaises(ValueError):
                pursuit.pursue(self.frozen, targets, self.db, 1)
        self.frozen["candidates"][0]["trigger"] = "b"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            pursuit.pursue(self.frozen, self.targets, self.db, 1)
        self.assertFalse(self.db.exists())

    def test_cli(self):
        frozen, target, out = [self.db.with_name(name)
                               for name in ("f.json", "g.json", "r.json.gz")]
        frozen.write_text(json.dumps(self.frozen))
        target.write_text(json.dumps(self.targets[0]))
        cmd = [sys.executable, "-m", "scout", "pursue", str(frozen), str(target),
               "--db", str(self.db), "--budget", "1", "-o", str(out)]
        subprocess.run(cmd, check=True)
        self.assertEqual(json.loads(gzip.decompress(out.read_bytes()))["remaining"], 3)
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
        self.assertEqual(json.loads(subprocess.check_output(cmd[:-2]))["remaining"], 2)
