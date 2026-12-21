"""Check the expected verdicts and execute the two reported cache counterexamples."""

import argparse
import json
from pathlib import Path

from scout.adapters import fingerprint

from .build import Experiment, REQUIREMENTS, build


def run(ledger):
    cases = {name: build(name == "lru") for name in ("lru", "fifo")}
    requirements = {r["id"]: fingerprint(r) for r in REQUIREMENTS}
    pending = {(model, req) for model in cases for req in requirements}
    evidence = {}
    for cell in ledger["cells"]:
        model, req = cell["model"], cell["requirement"]
        if (model, req) not in pending:
            raise ValueError("unexpected or repeated campaign cell")
        pending.remove((model, req))
        case = cases[model]
        if (fingerprint(case.graph) != cell["graph_sha256"]
                or requirements[req] != cell["requirement_sha256"]):
            raise ValueError("the graph or claim differs from the current example")
        expect_failure = model == "fifo" and req in ("eviction", "membership")
        expected = "Violated" if expect_failure else "Verified"
        if cell["status"] != expected or cell["result"]["verdict"] != expected:
            raise ValueError(f"unexpected verdict for {model}/{req}")
        if expect_failure:
            evidence[req] = replay(case, req, cell["result"]["trace"])
    if pending:
        raise ValueError(f"missing campaign cells: {sorted(pending)}")
    return evidence


def replay(case, req, trace):
    """Execute the prefix and two full loop iterations against a fresh FIFO."""
    obj = Experiment(refresh=False)
    current = trace["start"]
    if type(current) is not int or current != 0 or not trace["cycle"]:
        raise ValueError("expected an initialized cache and a nonempty cycle")
    history = []
    mismatch = None
    for index, segment in enumerate((trace["prefix"], trace["cycle"], trace["cycle"])):
        start = current
        for hop in segment:
            edges = case.graph["rows"][current]["actions"]
            slot = hop["slot"]
            if type(slot) is not int or not 0 <= slot < len(edges):
                raise ValueError("invalid action slot")
            edge = edges[slot]
            if (edge["name"] != hop["action"] or type(hop["to"]) is not int
                    or edge["to"] != hop["to"]):
                raise ValueError("counterexample hop differs from the rebuilt graph")
            history.append(edge["name"])
            event = obj.step(edge["name"])
            current = edge["to"]
            if obj.snapshot() != case.snapshots[current]:
                raise ValueError("executable snapshot differs from the rebuilt state")
            if mismatch is None and event is not None:
                if (req == "eviction" and event["expected"] is not None
                        and event["victim"] != event["expected"]):
                    mismatch = dict(actions=history.copy(), expected=event["expected"],
                                    actual=event["victim"])
                if req == "membership" and set(obj.cache.data) != obj.ages.keys():
                    mismatch = dict(actions=history.copy(), expected=sorted(obj.ages),
                                    actual=sorted(obj.cache.data))
        if index and current != start:
            raise ValueError("counterexample cycle failed to close")
    if mismatch is None:
        raise ValueError(f"could not reproduce {req} mismatch")
    return mismatch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    print(json.dumps(run(json.loads(parser.parse_args().ledger.read_bytes())), indent=2))
