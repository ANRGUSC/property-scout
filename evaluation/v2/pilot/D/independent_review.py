"""Recheck the exported handoff without importing either checker or Property Scout."""

from collections import Counter
import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_bytes())


def require(condition):
    if not condition:
        raise ValueError("inconsistent handoff evidence")


def replay(rows, cell, trace):
    state = trace["start"]
    states = [state]
    steps = trace["prefix"] + trace["cycle"]
    for edge in steps:
        choices = rows[state]["actions"]
        if choices:
            require(edge["slot"] >= 0)
            action = choices[edge["slot"]]
            require((action["name"], action["to"]) == (edge["action"], edge["to"]))
        else:
            require(edge == {"slot": -1, "action": "", "to": state})
        state = edge["to"]
        states.append(state)
    req = cell["requirement"]
    if req == "possible":
        # These specific controls have terminal or absorbing trap witnesses.
        require(not trace["cycle"] and cell["formula"] not in rows[state]["truth"])
        require(all(a["to"] == state for a in rows[state]["actions"]))
        return
    loop = len(trace["prefix"])
    require(trace["cycle"] and state == states[loop])
    fired = [i for i, edge in enumerate(steps) if "do " + edge["action"] == cell["trigger"]]
    goal = cell["formula"][1][2][1]
    if req == "post":
        require(any(goal not in rows[states[i+1]]["truth"] for i in fired))
    else:
        require(req == "progress")
        require(any(all(goal[1] not in rows[n]["truth"] for n in states[min(i+1, loop):])
                    for i in fired))


def review():
    data = load("results.json")
    require(len(data) == 60 and data[:6] == load("partial.json"))
    counts = Counter()
    seen = set()
    for path in sorted(Path("evidence").glob("*-case*.json")):
        machine, model = path.stem.split("-")
        graph = load(f"../inputs/{machine}/{model}.json")
        run = load(path)
        for gate in run["gates"]:
            require(gate["raw_status"] == gate["repeat_status"] and gate["status"] == "Inconclusive")
            counts["unreviewed"] += 1
        for key in ("ledger", "repeat"):
            for cell in run[key]["cells"]:
                req = cell["requirement"]
                identity = (machine, model, req, key)
                require(identity not in seen)
                seen.add(identity)
                require(dict(machine=machine, model=model, requirement=req, status=cell["status"]) in data)
                require(cell["status"] == cell["cross_check"]["status"] == cell["result"]["verdict"])
                if cell["status"] == "Violated":
                    for trace in (cell["result"]["trace"], cell["cross_check"]["trace"]):
                        require(trace["start"] in graph["initial"])
                        replay(graph["rows"], cell, trace)
                        counts["replays"] += 1
    require(len(seen) == 120 and counts == {"unreviewed": 60, "replays": 64})
    return counts


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True))
