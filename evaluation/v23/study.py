"""Capture both configurations, freeze suggestions and cross-check all obligations."""

import argparse
import json
from pathlib import Path

from scout import engine, portable, witness
from scout.adapters import fingerprint
from scout.induction import suggest
from scout.patterns import G, I, N, X

from .protocols import h11_case, websocket_case
from .storage import queue_case, sqlite_case, stream_case


ROOT = Path(__file__).parent
CASES = dict(sqlite=sqlite_case, queue=queue_case, stream=stream_case,
             h11=h11_case, websocket=websocket_case)


def load(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf8"))


def job(row):
    step, phase, atom, value = row[:4]
    if phase not in ("pre", "next") or type(value) is not bool:
        raise ValueError("invalid obligation")
    literal = atom if value else N(atom)
    return G(I(step, X(literal) if phase == "next" else literal)), ()


def check(graph, rows, native):
    jobs = list(dict.fromkeys(map(job, rows)))
    answers = portable.run(graph, jobs, limit=1000000)
    other = engine.run(graph, jobs, limit=1000000) if native else None
    results = []
    for row in rows:
        key = job(row)
        step, phase, atom, value = row[:4]
        if graph["atoms"][step] != "step" or graph["atoms"][atom] != "state":
            raise ValueError("incorrect atom kind")
        hits = misses = 0
        for source in graph["rows"]:
            for edge in source["actions"]:
                if step in edge["truth"]:
                    hits += 1
                    state = source if phase == "pre" else graph["rows"][edge["to"]]
                    misses += (atom in state["truth"]) != value
        expected = "Violated" if misses else "Verified"
        for answer in ([answers[key], other[key]] if native else [answers[key]]):
            if answer["verdict"] != expected:
                raise ValueError((row, expected, answer))
            if misses:
                witness.explain(graph, key, answer)
        result = dict(hits=hits, misses=misses)
        if misses:
            trace = answers[key]["trace"]
            result["path"] = [s["action"] for s in trace["prefix"] if s["slot"] >= 0]
        results.append(result)
    return results


def study(native):
    refs = load("reference")
    output = {}
    for name, build in CASES.items():
        base = build(False)
        ranked = suggest(base)
        offers = [[r["trigger"], r["phase"], r["atom"], r["value"]] for r in ranked]
        if [job(row)[0] for row in offers] != [r["formula"] for r in ranked]:
            raise ValueError("formula mismatch")
        target = build(True)
        if base["atoms"] != target["atoms"]:
            raise ValueError("vocabulary drift")
        rows = offers + refs[name]
        data = dict(offers=offers, unique_jobs=len(set(map(job, rows))))
        for key, graph in (("base", base), ("target", target)):
            checks = check(graph, rows, native)
            data[key] = dict(digest=fingerprint(graph), states=len(graph["rows"]),
                             suggestions=checks[:len(offers)], reference=checks[len(offers):])
        output[name] = data
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = study(args.native)
    if args.verify:
        if data != load("results"):
            raise SystemExit("study drift")
        print("Matched all recorded observations")
    else:
        print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
