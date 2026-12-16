"""Positive and negative controls for the measurement apparatus, independent of the CVE rows."""
import json
from dataclasses import asdict
from .corpus import ROOT, require
from scout import adapters, contrast, engine, miner
from scout.patterns import Query

# An abstract print job. One terminal trace, four independent single-edit controls.
ATOMS = {"submit": "step", "print": "step", "ready": "state", "done": "state"}
ROLES = {"submit": "start", "print": "effect", "ready": "evidence", "done": "outcome"}
GOOD = (("submit",), ("ready", "print"), ("done",), ("done",))
CONTROLS = [
    (Query("guard", ("print", "ready")), (("submit",), ("print",), ("done",), ("done",))),
    (Query("response", ("submit", "done")), (("submit",), ("ready", "print"), (), ())),
    (Query("bounded", ("print",)), (("submit",), ("ready", "print"), ("print", "ready"), ("done",))),
    (Query("stability", ("done",)), (("submit",), ("ready", "print"), ("done",), ())),
]


def chain(word):
    require(all(ATOMS[k] == "state" for k in word[-1]), "terminal event")
    states = {k: (lambda i, name=k: name in word[i]) for k, v in ATOMS.items() if v == "state"}
    steps = {k: (lambda i, a, j, name=k: name in word[i]) for k, v in ATOMS.items() if v == "step"}
    return adapters.graph([0], lambda i: [("tick", i+1)] if i+1 < len(word) else [], states, steps)


def controls(native=False):
    g = chain(GOOD)
    profile = {"roles": ROLES}
    pool, _, _ = miner.propose(g, profile)
    order = sorted(pool, key=lambda q: (-pool[q], adapters.fingerprint(asdict(q))))
    native_ranks = {}
    if native:
        report = miner.analysis(g, profile)
        native_ranks = {card["id"]: i+1 for i, card in enumerate(contrast.rank(g, report)[0])}
    results = {}
    for q, bad in CONTROLS:
        ast, exercise, _ = q.compile(ATOMS)
        words = contrast.parallel([GOOD, bad], ATOMS)
        require(words(ast)[0] == 1 and words(exercise)[0] & 1, "invalid controls")
        entry = {"proposal_rank": order.index(q)+1 if q in order else None,
                 "pool_size": len(order), "word_pair": ["pass", "fail"]}
        if native:
            job = (ast, ())
            for word, expected in [(GOOD, "Verified"), (bad, "Violated")]:
                require(engine.run(chain(word), [job])[job]["verdict"] == expected, "native")
            entry["native"] = ["Verified", "Violated"]
            entry["contrast_rank"] = next((native_ranks.get(c["id"]) for c in report["cards"]
                if c["query"]["family"] == q.family and tuple(c["query"]["args"]) == q.args
                and c["query"]["scope"] == "global"), None)
        results[q.family] = entry
    return results


def archive():
    scores = json.loads((ROOT.parent/"evaluation/scores/scores.json").read_text())
    out = {}
    for arm, data in scores.items():
        cases = [v for repo in data["cases"].values() for k, v in repo.items() if k != "equivalent"]
        negatives = [repo["equivalent"] for repo in data["cases"].values()]
        ranks = [min(v) if isinstance(v, list) and v else None for v in cases]
        hits = [sum(r is not None and r <= k for r in ranks) for k in (1, 3, 5, 10)]
        require(hits == data["top"], "archived ranks changed")
        out[arm] = {"hits_1_3_5_10": hits, "n": len(cases),
                    "false_alarms": sum(bool(v) for v in negatives), "controls": len(negatives),
                    "errors": cases.count("error")}
    return out


if __name__ == "__main__":
    print(json.dumps(controls(native=True), indent=2))
