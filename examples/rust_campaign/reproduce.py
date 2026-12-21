"""Compile a two-class Rust scheduler and replay adverse schedules on its API."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from scout import project
from scout.__main__ import write
from scout.bridge import stage
from scout.generate import discover, generate

HERE = Path(__file__).resolve().parent
MODELS = ["urgent", "regular"]
EXPECTED = {(model, key): "Violated" if model == "regular" and key in ("priority", "progress")
            else "Verified" for model in MODELS
            for key in ("record", "priority", "progress", "possible")}


def prepare(root):
    """Archive the exact sources used by both the exporter and the replay program."""
    source = root / "src"
    shutil.copytree(HERE / "src", source)
    shutil.copyfile(HERE / "recipe.json", root / "recipe.json")
    (api,) = discover(source)
    if api["kind"] != "reducer" or api["flag"] != "regular_first":
        raise ValueError("unexpected reducer")
    graphs = {}
    for model, setting in zip(MODELS, ("off", "on"), strict=True):
        folder = root / "generated" / setting
        graph, _, metadata = generate(source, api, setting, folder)
        write(folder / "driver.json", metadata)
        write(folder / "graph.json.gz", graph)
        graphs[model] = graph
    stage(root / "recipe.json", root / "staged")
    shutil.copyfile(HERE / "README.md", root / "staged" / "README.md")
    return graphs


def replay(binary, model, requirement, graph, trace):
    """Execute the prefix and two cycle traversals, then check concrete observations."""
    prefix, cycle = trace["prefix"], trace["cycle"]
    if not cycle:
        raise ValueError("a priority or progress violation needs a cycle")
    hops = prefix + cycle * 2
    actions = [hop["action"] for hop in hops]
    proc = subprocess.run([str(binary), model], input="\n".join(actions) + "\n",
                          capture_output=True, check=True, text=True, timeout=15)
    states = []
    fields = ("urgent", "regular", "served_urgent")
    for index, line in zip([trace["start"], *(h["to"] for h in hops)],
                           proc.stdout.splitlines(), strict=True):
        tokens = line.split()
        if set(tokens) - {"true", "false"}:
            raise ValueError("unexpected replay response")
        state = {k: v == "true" for k, v in zip(fields, tokens, strict=True)}
        if {k + "=true" for k, v in state.items() if v} != set(graph["rows"][index]["truth"]):
            raise ValueError("API replay disagrees with the generated graph")
        states.append(state)
    start = len(prefix)
    if not states[start] == states[start + len(cycle)] == states[-1]:
        raise ValueError("API replay failed to close the cycle")

    # Direct checks on concrete fields, independent of the formula evaluator.
    # Progress starts at the successor to exclude any previous service pulse.
    for i, action in enumerate(actions[:start + len(cycle)]):
        if requirement == "priority":
            refuted = (action == "Dispatch" and states[i]["urgent"] and states[i]["regular"]
                       and states[i + 1]["urgent"] and not states[i + 1]["regular"]
                       and not states[i + 1]["served_urgent"])
        elif requirement == "progress":
            refuted = (action == "SubmitUrgent"
                       and not any(s["served_urgent"] for s in states[i + 1:]))
        else:
            raise ValueError("unexpected requirement")
        if refuted:
            return dict(model=model, requirement=requirement, refuted_at=i, cycle_start=start,
                        cycle_length=len(cycle), actions=actions, states=states)
    raise ValueError("API execution did not reproduce the reported violation")


def run(destination, backend="portable"):
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=False)
    graphs = prepare(root)
    database = root / "scheduler.db"
    with project.connect(database, create=True) as db:
        project.register(db, root / "staged/campaign.json", MODELS)
    with project.connect(database) as db:
        record = project.run(db, MODELS, backend=backend, reviews=[], seconds=90, product_limit=100000)
    if not record["repeated"]:
        raise ValueError("campaign outcomes changed on repeat")

    replays = []
    with TemporaryDirectory() as tmp:
        binary = Path(tmp) / "replay"
        subprocess.run(["rustc", "--edition=2021", "-C", "overflow-checks=yes",
                        str(root / "src/replay.rs"), "-o", str(binary)], check=True, timeout=120)
        for attempt in ("ledger", "repeat"):
            cells = record[attempt]["cells"]
            outcomes = {(c["model"], c["requirement"]): c["status"] for c in cells}
            if len(cells) != len(EXPECTED) or outcomes != EXPECTED:
                raise ValueError(f"unexpected scheduler results {outcomes}")
            for c in cells:
                results = {c["backend"]: c["result"]}
                if backend == "dual":
                    if c["cross_check"]["status"] != c["status"]:
                        raise ValueError("checker abstention or disagreement")
                    results["portable"] = c["cross_check"]
                if c["status"] == "Violated":
                    for checker, result in results.items():
                        observed = replay(binary, c["model"], c["requirement"],
                                          graphs[c["model"]], result["trace"])
                        replays.append(dict(attempt=attempt, checker=checker, **observed))
    write(root / "api-replays.json", replays)
    summary = dict(backend=backend, run_id=record["run_id"], repeated=record["repeated"],
                   api_replays=len(replays), decisions=[
                       {k: row[k] for k in ("model", "requirement", "raw_status", "status")}
                       for row in record["gates"]])
    write(root / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new output directory")
    parser.add_argument("--backend", choices=("portable", "dual"), default="portable")
    args = parser.parse_args()
    print(json.dumps(run(args.destination, args.backend), indent=2))
