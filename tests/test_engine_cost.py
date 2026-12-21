"""Check native replay and process cleanup without wall-clock performance gates."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from scout import engine


class EngineCost(unittest.TestCase):
    def setUp(self):
        self.graph = dict(
            format="scout/1", initial=[0], mode="Terminal",
            atoms={"p": "state", "q": "state", "tick": "step"},
            rows=[dict(truth=["q"], actions=[dict(name="go", to=0, truth=["tick"])])],
        )
        self.job = (("eventually", "p"), (("tick", True),))

    def test_single_witness_matches_projected_batch_with_fairness(self):
        engine.frontend()
        import evidence

        with patch.object(evidence, "replay", wraps=evidence.replay) as replay:
            single = engine.run(self.graph, [self.job, self.job])[self.job]
            self.assertEqual(single["verdict"], "Violated")
            replay.assert_called_once()
            self.assertIsInstance(replay.call_args.args[1], list)
            batch = engine.run(self.graph, [("q", ()), self.job])
            self.assertEqual(batch[self.job], single)
            self.assertEqual(replay.call_count, 2)
            self.assertEqual(replay.call_args.args[2]["fair"], [{"id": 2, "strong": True}])

    def checker(self, body):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "checker"
        path.write_text(f"#!{sys.executable}\n" + body)
        path.chmod(0o700)
        return patch.dict(os.environ, SCOUT_ENGINE=str(path))

    def test_repeated_expansion_validated_once_and_invalid_request_rejected(self):
        with self.checker('''
import json
request = json.loads(input())
for n in (0, 0, False):
    print(json.dumps(dict(version=request["version"], expand=n)), flush=True)
    row = input()
    if n is False:
        raise AssertionError("Boolean expansion accepted")
    assert json.loads(row)["actions"][0]["name"] == "go"
'''), patch.object(engine.json, "loads", wraps=engine.json.loads) as loads:
            with self.assertRaisesRegex(ValueError, "bad expansion"):
                engine.run(self.graph, [self.job])
            self.assertEqual(loads.call_count, 2)

    def test_timeout_reaps_child_and_timer(self):
        processes, timers = [], []
        popen, timer = subprocess.Popen, threading.Timer

        def start(*args, **kwargs):
            processes.append(popen(*args, **kwargs))
            return processes[-1]

        def watchdog(*args):
            timers.append(timer(*args))
            return timers[-1]

        with self.checker("import time\ninput()\ntime.sleep(60)\n"), \
                patch.object(engine.subprocess, "Popen", start), \
                patch.object(engine.threading, "Timer", watchdog):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                engine.run(self.graph, [self.job], seconds=0.1)
        self.assertIsNotNone(processes[0].returncode)
        self.assertTrue(processes[0].stdin.closed and processes[0].stdout.closed)
        self.assertFalse(timers[0].is_alive())
