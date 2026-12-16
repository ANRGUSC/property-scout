"""Two requests with only one acknowledgement. Run from the project root
with python -m examples.identity. Both schedules are intentional."""

from scout.adapters import graph
from scout.miner import analysis
from pathlib import Path
import json


def build():
    def step(s):
        if s == 0:
            return [("open A", 1), ("open B", 2)]
        if s == 1:
            return [("open B", 3)]
        if s == 2:
            return [("open A", 3)]
        if s == 3:
            return [("ack B", 4)]
        return []

    tests = {"issueA": "open A", "issueB": "open B", "ackA": "ack A", "ackB": "ack B"}
    actions = {
        k: (lambda s, a, t, label=label: a == label) for k, label in tests.items()
    }
    actions["issueAny"] = lambda s, a, t: a.startswith("open")
    actions["ackAny"] = lambda s, a, t: a.startswith("ack")
    g = graph([0], step, {}, actions)
    p = {
        "roles": {k: "start" if k.startswith("issue") else "effect" for k in actions},
        "keys": {k: k[-1] if k in tests else "aggregate" for k in actions},
        "windows": [],
        "sources": ["One instance per key. A and B overlap. Only B is acknowledged."],
    }
    return g, p


if __name__ == "__main__":
    g, p = build()
    r = analysis(g, p)
    for c in r["cards"]:
        if c["query"]["family"] == "response" and c["query"]["args"][0].startswith(
            "issue"
        ):
            print(c["formula"], c["trials"]["none"]["verdict"], c["status"])
    print("Cross-key bindings removed", r["precheck"]["cross-key"])
