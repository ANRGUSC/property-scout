"""Measure batch recovery under abrupt process exits on the frozen finite suite."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scout import batch, project

from . import fixtures, suite
from .measure import PRODUCT_LIMIT, SECONDS, identities

BOUNDARIES = ("before-run", "after-run-insert", "after-checkpoint-insert",
              "before-commit", "after-commit-before-reply")
NAME = "recovery"
EXIT = 91


def _interrupt(database, boundary, target):
    """In the disposable worker only, exit without Python or SQLite cleanup."""
    original_run, original_step = project.run, batch._step
    submitted = []

    def stop():
        print(json.dumps(submitted), flush=True)
        os._exit(EXIT)

    def run(db, selected, **options):
        if selected == [target] and boundary == "before-run":
            stop()
        submitted.extend(selected)
        record = original_run(db, selected, **options)
        if selected == [target]:
            if boundary == "after-run-insert":
                stop()
            # SQLite invokes the trace callback *before* each statement.
            def trace(sql):
                statement = sql.strip().upper()
                if (boundary == "after-checkpoint-insert" and statement.startswith("UPDATE SCOUT_BATCHES")
                        or boundary == "before-commit" and statement == "COMMIT"):
                    stop()

            db.set_trace_callback(trace)
        return record

    def step(*args):
        result = original_step(*args)
        if boundary == "after-commit-before-reply" and submitted[-1:] == [target]:
            stop()
        return result

    with patch.object(project, "run", run), patch.object(batch, "_step", step):
        batch.resume(database, NAME)
    raise RuntimeError("requested interruption was not reached")


def _check(database, handoff, selected, expected):
    completed = handoff["completed"]
    ids = list(range(1, len(selected) + 1))
    with project.connect(database) as db:
        history = [run["run_id"] for run in project.history(db)]
    if (history != ids or [row["run_id"] for row in completed] != ids
            or [row["model"] for row in completed] != selected
            or handoff["pending"] != handoff["selected"][len(selected):]):
        raise ValueError("omitted, duplicated or reordered work")
    for row in completed:
        answers = expected[row["model"]]
        for key in ("raw_status", "repeat_status"):
            if (not row["repeated"] or len(row["decisions"]) != len(answers)
                    or {d["requirement"]: d[key] for d in row["decisions"]} != answers):
                raise ValueError("recovered decision differs from frozen expectation")


def _trial(folder, frozen, boundary, index, native=False):
    expected = frozen["expected"]
    models = sorted(expected)
    target = models[index]
    database = folder / (boundary + ".db")
    with project.connect(database, create=True) as db:
        project.register(db, folder / "campaign.json", models)
    plan = batch.start(database, NAME, models=models, plan_only=True, seconds=SECONDS,
                       product_limit=PRODUCT_LIMIT, backend="dual" if native else "portable")
    if plan["manifest_sha256"] != frozen["manifest_sha256"]:
        raise ValueError("unexpected manifest")
    worker = "import sys; from evaluation.v2.recovery import _interrupt; _interrupt(*sys.argv[1:])"
    child = subprocess.run([sys.executable, "-c", worker, str(database.resolve()), boundary, target],
                           cwd=Path(__file__).resolve().parents[2], stdout=subprocess.PIPE,
                           text=True, timeout=900 if native else 60)
    if child.returncode != EXIT:
        raise RuntimeError(f"{folder.name}/{boundary}: expected abrupt worker exit, got {child.returncode}")
    submitted = json.loads(child.stdout)
    if submitted != models[:index + (boundary != "before-run")]:
        raise ValueError("unexpected submissions before interruption")
    count = index + (boundary == "after-commit-before-reply")
    before = batch.handoff(database, NAME)
    _check(database, before, models[:count], expected)
    with patch.object(project, "run", wraps=project.run) as calls:
        after = batch.resume(database, NAME)
        again = batch.resume(database, NAME)
    resumed = [model for call in calls.call_args_list for model in call.args[1]]
    _check(database, after, models, expected)
    if (resumed != models[count:] or after != again or after["status"] != "complete"
            or before["completed"] != after["completed"][:count]
            or not plan["plan_sha256"] == before["plan_sha256"] == after["plan_sha256"]):
        raise ValueError("recovery changed the plan, repeated committed work or missed pending work")
    duplicates = set(submitted).intersection(resumed)
    return dict(machine=folder.name, boundary=boundary, target=target, committed_before=count,
                resumed=len(resumed), resubmitted_committed=len(duplicates.intersection(models[:count])),
                resubmitted_uncommitted=len(duplicates.difference(models[:count])),
                synthetic_scratch_duplicates=len(submitted),
                final_run_ids=[c["run_id"] for c in after["completed"]])


def measure(native=False):
    frozen = suite.verify()
    engines = identities(native)
    trials = []
    with TemporaryDirectory() as temp:
        root = Path(temp) / "exercises"
        fixtures.export(root)
        for i, machine in enumerate(sorted(frozen)):
            for j, boundary in enumerate(BOUNDARIES):
                index = (i + j) % len(frozen[machine]["expected"])
                trials.append(_trial(root / machine, frozen[machine], boundary, index, native))
    if identities(native) != engines:
        raise ValueError("checker changed during evaluation")
    totals = Counter()
    for row in trials:
        for field in ("committed_before", "resumed", "resubmitted_committed",
                      "resubmitted_uncommitted", "synthetic_scratch_duplicates"):
            totals[field] += row[field]
    return dict(schema="scout-recovery-benchmark/1", freeze_sha256=suite.FROZEN_SHA256,
                backend="dual" if native else "portable", engines=engines,
                machines=len(frozen), scenarios=sum(len(v["expected"]) for v in frozen.values()),
                restart_successes=len(trials), interruptions_by_boundary=Counter(
                    t["boundary"] for t in trials),
                checkpoints=sum(len(t["final_run_ids"]) for t in trials),
                totals=dict(totals), trials=trials,
                scope="Process exits only. Synthetic scratch duplicates assume resubmitting all "
                      "models after each exit. Counts exclude mandatory audit repeats and probes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="Use dual native and portable checks")
    parser.add_argument("-o", "--output", type=Path, help="New report file (default stdout)")
    args = parser.parse_args()
    result = measure(args.native)
    text = json.dumps(result, sort_keys=True, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            print(text, file=f)
    else:
        print(text)


if __name__ == "__main__":
    main()
