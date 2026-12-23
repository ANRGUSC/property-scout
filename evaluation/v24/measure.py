"""Evaluate frozen predictions independently of the training graphs."""

import json
from pathlib import Path
from time import perf_counter
from scout import generalize, induction, portable, witness
from scout.adapters import fingerprint
from scout.patterns import G, I, N, X
from .cases import CASES


def formula(row):
    trigger, phase, atom, value = row[:4]
    if phase not in ("pre", "next") or type(value) is not bool:
        raise ValueError(row)
    lit = atom if value else N(atom)
    return G(I(trigger, X(lit) if phase == "next" else lit))


def assess(graph, rows):
    jobs = [(formula(r), ()) for r in rows]
    answers = portable.run(graph, jobs)
    result = []
    for row, job in zip(rows, jobs, strict=True):
        trigger, phase, atom, value = row[:4]
        hits = misses = 0
        for source in graph["rows"]:
            for edge in source["actions"]:
                if trigger in edge["truth"]:
                    state = source if phase == "pre" else graph["rows"][edge["to"]]
                    hits += 1
                    misses += (atom in state["truth"]) != value
        verdict = answers[job]["verdict"]
        if verdict == "Violated":
            witness.explain(graph, job, answers[job])
        if verdict != "Inconclusive" and verdict != ("Violated" if misses else "Verified"):
            raise ValueError("endpoint disagreement")
        result.append(verdict if hits else "Unexercised")
    return result


def measure(folder=None):
    refs = json.loads(Path(__file__).with_name("reference.json").read_text())
    if len(CASES) != 10 or set(CASES) != set(refs):
        raise ValueError("case mismatch")
    results = {}
    for name, build in CASES.items():
        graphs = [build(i) for i in range(3)]
        ref = refs[name]
        if len(set(map(formula, ref))) != 6 or len(ref) != 6:
            raise ValueError("invalid reference count")
        item = results[name] = dict(graphs=list(map(fingerprint, graphs)),
                                    sizes=[len(g["rows"]) for g in graphs])
        for key, method, arg in [("baseline", induction.suggest, graphs[0]),
                                 ("candidate", generalize.suggest, graphs[:2])]:
            start = perf_counter()
            ranked = method(arg, limit=10)
            seconds = perf_counter() - start
            offers = [[r["trigger"], r["phase"], r["atom"], r["value"]] for r in ranked]
            if [formula(r) for r in offers] != [r["formula"] for r in ranked]:
                raise ValueError("invalid metadata")
            if len(offers) > 10:
                raise ValueError("cutoff exceeded")
            for g in graphs[:1 if key == "baseline" else 2]:
                if any(v != "Verified" for v in assess(g, offers)):
                    raise ValueError("unsupported training candidate")
            item[key] = dict(offers=offers, transfer=assess(graphs[2], offers),
                             matches=[i for i, r in enumerate(ref, 1) if r[:4] in offers])
            if folder and key == "candidate":
                packet = dict(atoms=graphs[0]["atoms"], tasks=[r[4] for r in ref])
                for arm in ("manual", "assisted"):
                    if arm == "assisted":
                        packet["offers"] = offers
                    (folder / f"{name}-{arm}.json").write_text(json.dumps(packet))
                (folder / f"{name}.seconds").write_text(str(seconds))
        item["references"] = [assess(g, ref) for g in graphs]
    return results


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--packets", type=Path)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.packets:
        args.packets.mkdir()
    data = measure(args.packets)
    if args.verify:
        if data != json.loads(Path(__file__).with_name("results.json").read_text()):
            raise SystemExit("study drift")
    else:
        print(json.dumps(data, indent=2))
