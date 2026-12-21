"""Supplemental interrupted replay, not a dual-check or campaign comparison.

Run python -m evaluation.real.historical DATA NEW_DIR with SR_HOME and
SCOUT_ENGINE as for the native trials. The pinned client checks four LTL
queries, including its own witness replay. The external wrapper supplies
per-model checkpoints, a repeat and a reverse traversal for drain. It
does not supply sensitivity probes, dual checking, or a project ledger.
Only the parent process imports current code for post-hoc validation.
"""

import argparse
from collections import Counter
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

BASE = "65786c2ce780295100743848bf5ad63809bfb687"
HERE = Path(__file__).resolve().parent
EXIT = 91


def read(path):
    return json.loads(path.read_bytes())


def ordered(manifest):
    return sorted(manifest["models"],
                  key=lambda m: (sha256(m["machine"].encode()).digest(), m["id"]))


def freeze(f):
    return tuple(map(freeze, f)) if isinstance(f, list) else f


def drain(graph):
    """The old engine validates that every row is reachable before this call."""
    rows = graph["rows"]
    predecessors = [[] for _ in rows]
    good = set()
    for i, row in enumerate(rows):
        if "empty" in row["truth"]:
            good.add(i)
        for edge in row["actions"]:
            predecessors[edge["to"]].append(i)
    todo = list(good)
    while todo:
        for parent in predecessors[todo.pop()]:
            if parent not in good:
                good.add(parent)
                todo.append(parent)
    if len(good) == len(rows):
        return {"verdict": "Verified"}

    # Produce a finite prefix to a trap if the traversal finds one.
    start, = graph["initial"]
    queue = [start]
    paths = {start: []}
    for i in queue:
        if i not in good:
            return dict(verdict="Violated", trace=dict(start=start, prefix=paths[i], cycle=[]))
        for slot, edge in enumerate(rows[i]["actions"]):
            j = edge["to"]
            if j not in paths:
                paths[j] = paths[i] + [dict(slot=slot, action=edge["name"], to=j)]
                queue.append(j)
    raise ValueError("unreachable trap")


def worker(data, output, limit):
    from scout import engine

    if Path(engine.__file__).resolve() != output / "previous/scout/engine.py":
        raise ValueError("wrong historical client")
    manifest = read(data / "campaign.json")
    jobs = {r["id"]: (freeze(r["formula"]), ()) for r in manifest["requirements"]
            if r["kind"] == "ltl"}
    for model in ordered(manifest):
        name = model["id"]
        checkpoint = output / "saved" / (name + ".json")
        if checkpoint.exists():
            continue
        graph = read(data / model["path"])
        pair = []
        for phase in (1, 2):
            if not limit:
                os._exit(EXIT)
            answers = engine.run(graph, list(jobs.values()))
            results = {key: answers[job] for key, job in jobs.items()}
            results["drain"] = drain(graph)
            record = dict(model=name, phase=phase, results=results)
            print(json.dumps(record), flush=True)
            pair.append(record)
            limit -= 1
        temp = checkpoint.with_suffix(".tmp")
        temp.write_text(json.dumps(pair), encoding="ascii")
        temp.replace(checkpoint)


def validate(data, output, windows):
    from scout.witness import explain
    from . import score

    manifest, axes, states, expected = score._contract(data / "campaign.json")
    claims = {r["id"]: r for r in manifest["requirements"]}
    models = ordered(manifest)
    committed = []
    replays = 0
    counts = Counter()
    collapsed = set()
    for window in windows:
        records = window["attempts"]
        for index, record in enumerate(records):
            model = models[len(committed)]
            name = model["id"]
            phase = index % 2 + 1
            if (record["model"], record["phase"]) != (name, phase):
                raise ValueError("wrong attempt order")
            graph = read(data / model["path"])
            _, policy, cap = axes[name]
            results = record["results"]
            if results.keys() != claims.keys():
                raise ValueError("missing or extra result")
            for key, result in results.items():
                claim = claims[key]
                trigger = claim["trigger"]
                if not any(trigger in item["truth"] for row in graph["rows"]
                           for item in [row, *row["actions"]]):
                    raise ValueError("trigger not exercised")
                if result["verdict"] != expected[policy][str(cap)][key]:
                    raise ValueError(f"disagreement at {name}/{key}")
                if result["verdict"] == "Violated":
                    explain(graph, (claim["formula"], ()), result, kind=claim["kind"])
                    if claim["kind"] == "ltl":
                        score._replay(policy, cap, states[name], result["trace"], key)
                    replays += 1
                if phase == 2:
                    counts[result["verdict"]] += 1
                    collapsed.add((policy, cap, key))
            if phase == 2:
                if read(output / "saved" / model["path"]) != records[index-1:index+1]:
                    raise ValueError("mismatched checkpoint")
                committed.append(name)
    if {p.stem for p in (output / "saved").glob("*.json")} != set(committed):
        raise ValueError("incorrect checkpoint set")
    return dict(models=committed, validated=counts.total(), verified=counts["Verified"],
                violated=counts["Violated"], collapsed=len(collapsed), all_attempt_replays=replays)


def execute(data, output):
    from . import trials

    if trials.digest(HERE / "predictions.json") != trials.PREDICTIONS:
        raise ValueError("changed predictions")
    (output / "saved").mkdir(parents=True)
    archive = subprocess.check_output(["git", "archive", "--format=zip", BASE, "scout"],
                                      cwd=HERE.parents[1])
    previous = output / "previous"
    with ZipFile(io.BytesIO(archive)) as z:
        z.extractall(previous)
    env = dict(os.environ, PYTHONPATH=str(previous))
    binary = Path(shutil.which(env.get("SCOUT_ENGINE", "stateright-engine"))).resolve()
    env["SCOUT_ENGINE"] = str(binary)
    env["SR_HOME"] = str(Path(env["SR_HOME"]).resolve())
    windows = []
    remaining = trials.BUDGET
    for i, allocation in enumerate(trials.WINDOWS):
        limit = min(remaining, allocation)
        if not limit:
            break
        cmd = [sys.executable, "-S", "-B", "-P", HERE / "historical.py",
               "--worker", data, output, str(limit)]
        start, before = time.monotonic(), trials.cpu(True)
        child = subprocess.run(cmd, cwd=previous, env=env, capture_output=True, timeout=600)
        wall, used = time.monotonic()-start, trials.cpu(True)-before
        records = [json.loads(line) for line in child.stdout.splitlines()]
        if child.returncode != EXIT or len(records) != limit:
            raise ValueError(f"unexpected worker exit {child.returncode}: {child.stderr!r}")
        windows.append(dict(allocation=limit, cpu=used, seconds=wall,
                            exit=child.returncode, attempts=records))
        trials.save(output / f"window-{i:02}.json", windows[-1])
        remaining -= limit
    if remaining:
        raise ValueError("insufficient allocation")
    start, before = time.monotonic(), trials.cpu()
    report = validate(data, output, windows)
    unique = {(r["model"], r["phase"]) for w in windows for r in w["attempts"]}
    report.update(base=BASE, engine_sha256=trials.digest(binary), dual=False,
                  ltl="stateright-tl", drain="external reverse reachability",
                  passes=trials.BUDGET, duplicated=trials.BUDGET-len(unique),
                  allocations=[w["allocation"] for w in windows],
                  cpu=sum(w["cpu"] for w in windows), seconds=sum(w["seconds"] for w in windows),
                  validation_cpu=trials.cpu()-before, validation_seconds=time.monotonic()-start)
    trials.save(output / "report.json", report)
    print(json.dumps(dict(report, models=len(report["models"])), indent=2))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("data", type=Path)
        parser.add_argument("output", type=Path)
        args = parser.parse_args()
        execute(args.data.resolve(), args.output.resolve())
