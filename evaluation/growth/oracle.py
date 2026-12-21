#!/usr/bin/env python3
"""Predict bounded queue properties using only the observed length."""
import json


def graph(n):
    if n < 1:
        raise ValueError("capacity must be positive")
    rows = []
    for length in range(n + 1):
        truth = ["present"] if length else ["empty"]
        if length == n:
            truth.append("full")
        transitions = (
            ("push", min(n, length + 1)),
            ("pop", max(0, length - 1)),
            ("tick", length),
        )
        rows.append({
            "truth": truth,
            "actions": [
                {"name": name, "to": target, "truth": [name]}
                for name, target in transitions
            ],
        })
    return {
        "format": "scout/1",
        "initial": [0],
        "mode": "Terminal",
        "atoms": {
            "push": "step", "pop": "step", "tick": "step",
            "empty": "state", "present": "state", "full": "state",
        },
        "rows": rows,
    }


def reachable(initial, adjacency):
    seen = set(initial)
    work = list(seen)
    while work:
        for target in adjacency[work.pop()]:
            if target not in seen:
                seen.add(target)
                work.append(target)
    return seen


def evaluate(model):
    rows = model["rows"]
    successors = [{edge["to"] for edge in row["actions"]} for row in rows]
    states = reachable(model["initial"], successors)
    empty = {s for s in states if "empty" in rows[s]["truth"]}
    after_push = {
        edge["to"]
        for s in states for edge in rows[s]["actions"]
        if "push" in edge["truth"]
    }
    post = all("present" in rows[t]["truth"] for t in after_push)

    # In a finite graph, an infinite path avoiding empty must reach a
    # nonempty cycle. Pruning dead ends keeps both cycles and their feeders.
    avoiding = states - empty
    while True:
        remaining = {s for s in avoiding if successors[s] & avoiding}
        if remaining == avoiding:
            break
        avoiding = remaining
    progress = after_push.isdisjoint(avoiding)

    predecessors = {s: set() for s in states}
    for s in states:
        for target in successors[s]:
            predecessors[target].add(s)
    possible = states == reachable(empty, predecessors)

    return {
        key: "Verified" if holds else "Violated"
        for key, holds in (
            ("post", post), ("progress", progress), ("possible", possible)
        )
    }


def predictions():
    return {str(n): evaluate(graph(n)) for n in range(1, 49)}


if __name__ == "__main__":
    print(json.dumps(predictions(), sort_keys=True, separators=(",", ":")))
