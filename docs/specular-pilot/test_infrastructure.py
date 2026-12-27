"""Synthetic failure cases. Neither checker is launched."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


class Infrastructure(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        Path("blind").mkdir()
        Path("key.json").write_text('{"X":"scout","Y":"specular"}')
        case = dict(id="toy", states=["idle", "end"], edges=[[1], [1]], excluded=["end"])
        Path("blind/cases.json").write_text(json.dumps([case]))
        self.d = Path("raw/toy")

    def results(self):
        runpy.run_path(str(HERE / "mask.py"))
        return [json.loads(Path(f"blind/{arm}.json").read_text())[0] for arm in "XY"]

    def test_missing_log(self):
        self.d.mkdir(parents=True)
        (self.d / "scout.status").write_text("0")
        (self.d / "scout.log").write_text('{"verdict":"Violated","trace":{"start":0,"prefix":[{"to":1}],"cycle":[]}}')
        for status in ("timeout", "1", "0", "12"):
            with self.subTest(status=status):
                (self.d / "specular.status").write_text(status)
                x, y = self.results()
                self.assertEqual(x, dict(case="toy", verdict="violated", path=[0, 1]))
                self.assertEqual(y, dict(case="toy", verdict="unknown", path=[]))

    def test_missing_executables(self):
        pins = ["17c64ad05a3e9980fe8f6cc075b54dddbde6099c", "35ce3be0c32b2db896f17cb161ff702d1303c334"]
        with (
            patch.dict(os.environ),
            patch.object(os, "sched_getaffinity", return_value={0}, create=True),
            patch.object(os, "sched_setaffinity", create=True),
            patch.object(subprocess, "run"),
            patch.object(subprocess, "check_output", side_effect=pins),
            patch.object(subprocess, "Popen", side_effect=FileNotFoundError("missing executable")) as launch,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            runpy.run_path(str(HERE / "run.py"))
        self.assertEqual(launch.call_count, 2)
        for name in ("scout", "specular"):
            self.assertEqual((self.d / f"{name}.status").read_text(), "launch-error")
            self.assertIn("missing executable", (self.d / f"{name}.log").read_text())
        self.assertEqual(self.results(), [dict(case="toy", verdict="unknown", path=[])] * 2)

    def test_known_results_and_stale_log(self):
        self.d.mkdir(parents=True)
        (self.d / "scout.status").write_text("0")
        (self.d / "scout.log").write_text('{"verdict":"Verified"}')
        for status, log, verdict, path in (
            ("0", "Model checking completed. No error has been found.", "holds", []),
            ("12", "Invariant Safe is violated.\nx = 0\nx = 1", "violated", [0, 1]),
            ("timeout", "Model checking completed. No error has been found.", "unknown", []),
        ):
            with self.subTest(status=status):
                (self.d / "specular.status").write_text(status)
                (self.d / "checker.log").write_text(log)
                x, y = self.results()
                self.assertEqual(x, dict(case="toy", verdict="holds", path=[]))
                self.assertEqual(y, dict(case="toy", verdict=verdict, path=path))
