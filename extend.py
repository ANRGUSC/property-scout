"""Exploratory second pass. Never merge these scores into the transfer run."""

from native import observe
from evaluate import ROOT, read, save, Counter
from scout.relations import infer, verify
from scout.adapters import fingerprint
from pathlib import Path
import sys


def experiment(out):
    data = read(out / "native-raw.json.gz")
    old = read(out / "native.json")
    suite = {}
    summary = {}
    results = {}
    for group in ("delivery", "decision", "election", "commit"):
        ref = data[group + "-Clean"][0]
        g = observe(ref, ref, group)
        cards = infer(g)
        clean = verify(g, cards)
        assert all(
            x["verdict"] == "Verified" and x["cover"] == "Violated"
            for x in clean.values()
        )
        suite[group] = dict(cards=cards, confirmation=clean, hash=fingerprint(cards))
        print(group, len(cards), [x["formula"] for x in cards])
    save(out / "relations-freeze.json", suite)
    for n, (raw, _) in data.items():
        if n.endswith("-Clean"):
            continue
        group = n.split("-")[0]
        ref = data[group + "-Clean"][0]
        g = observe(raw, ref, group)
        cards = suite[group]["cards"]
        compare = verify(g, cards)
        if any(r["verdict"] == "Inconclusive" for r in compare.values()):
            raise RuntimeError("unresolved")
        hit = [c for c in cards if compare[c["id"]]["verdict"] == "Violated"]
        prev = old["results"][n]
        ranked = (prev["first"] or 100) > 10
        results[n] = dict(
            old_top10=not ranked,
            reference=any(prev["original"][:2]),
            hits=[x["id"] for x in hit],
            kinds=sorted(set(x["kind"] for x in hit)),
            trace=compare[hit[0]["id"]]["trace"] if hit else None,
        )
    for k in ("reference", "silent", "all"):
        subset = [
            x
            for x in results.values()
            if k == "all" or x["reference"] == (k == "reference")
        ]
        summary[k] = dict(
            n=len(subset),
            dependencies=sum("dependency" in r["kinds"] for r in subset),
            choices=sum("choice" in r["kinds"] for r in subset),
            combined=sum(bool(r["old_top10"] or r["hits"]) for r in subset),
        )
    save(out / "relations.json", dict(summary=summary, results=results))
    print(summary)


if __name__ == "__main__":
    experiment(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results")
