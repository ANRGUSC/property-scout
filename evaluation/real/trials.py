"""Paired work-budget and CPU comparisons. See PROTOCOL.md before running."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import adjudicate

BASE = "2ac67c9e5fae06c3ebf16d131f1372cbd843532d"
PREDICTIONS = "9bb55e1ef2e4c7558c691c0ecc09689cbca92b60c5a12122b594047acefcab72"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WINDOWS = (19, 34, 22, 27, 31, 21, 29, 33, 25, 23, 30, 28, 24, 32, 20, 26)
BUDGET = 360


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cpu(child=False):
    r = resource.getrusage(resource.RUSAGE_CHILDREN if child else resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def save(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True, indent=2)
        print(file=f)


def execute(data, output, windows=WINDOWS, *, arms=None):
    if digest(HERE / "predictions.json") != PREDICTIONS:
        raise ValueError("changed oracle predictions")
    before = time.monotonic(), cpu()
    audit = adjudicate.audit(data)
    audit.update(seconds=time.monotonic()-before[0], cpu=cpu()-before[1])
    output.mkdir(parents=True, exist_ok=False)
    save(output / "audit.json", audit)
    archive = subprocess.check_output(["git", "archive", "--format=zip", BASE, "scout"], cwd=ROOT)
    with ZipFile(io.BytesIO(archive)) as z:
        z.extractall(output / "previous")
    # A fresh process for every allocation, including both uninterrupted controls.
    for arm in arms or ("project", "batch", "single", "project-full", "batch-full"):
        execute_arm(data, output, arm, (BUDGET,) if arm.endswith("-full") else windows)


def execute_arm(data, output, arm, windows):
    work = output / arm
    work.mkdir()
    source = ROOT if arm.startswith("batch") else output / "previous"
    env = dict(os.environ, PYTHONPATH=str(source))
    env.pop("PYTHONSAFEPATH", None)
    worker = HERE / "worker.py"
    remaining = BUDGET
    for i, allocation in enumerate(windows):
        limit = min(allocation, remaining)
        if not limit:
            break
        command = [sys.executable, "-S", "-B", worker, arm.split("-")[0],
                   data / "campaign.json", work / "db", str(limit)]
        start = time.monotonic(), cpu(True)
        with TemporaryDirectory(dir=work) as staging:
            # -B alone allows cache reads from the checkout. Neither worker
            # should benefit from the parent interpreter's existing bytecode.
            isolated = dict(env, TMPDIR=staging, PYTHONPYCACHEPREFIX=str(Path(staging) / "cold"))
            child = subprocess.run(command, cwd=work, env=isolated,
                                   stdout=subprocess.PIPE, timeout=600)
        elapsed, used = time.monotonic()-start[0], cpu(True)-start[1]
        records = [json.loads(line) for line in child.stdout.splitlines()]
        save(work / f"window-{i:02}.json", dict(allocation=limit, seconds=elapsed, cpu=used,
                                               events=records, exit=child.returncode))
        if (child.returncode not in (0, 91) or not records or
                sum(e["event"] == "pass" for e in records) != limit or
                records[-1]["event"] != ("complete" if child.returncode == 0 else "preempt")):
            raise ValueError(f"invalid allocation {arm}, window {i}")
        remaining -= limit
        print(arm, i, BUDGET - remaining, round(used, 3), flush=True)
    if remaining:
        raise ValueError("insufficient allocation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    execute(args.data.resolve(), args.output.resolve())
