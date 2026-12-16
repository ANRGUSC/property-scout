"""Additional label-independent ranking signals, learned on clean graphs only."""

from pathlib import Path
from evaluate import read, save, ROOT, SCENARIOS, KS
from scout.contrast import rank
from scout.adapters import fingerprint


def main(out):
    frozen = {}
    for name in SCENARIOS:
        g, _ = read(out / "graphs" / (name + ".json.gz"))
        r = read(out / "auto" / (name + ".json.gz"))
        order, sizes = rank(g, r)
        frozen[name] = dict(order=order, sizes=sizes, digest=fingerprint(order))
    save(out / "stress-freeze.json", frozen)
    summary = read(out / "summary.json")
    rows = []
    for f in summary["faults"]:
        if f["kind"] not in ("provided", "seeded"):
            continue
        m = f["model"]
        v = f["variant"]
        data = read(out / "auto" / (m + "-" + v + ".json.gz"))
        positions = [
            i
            for i, c in enumerate(frozen[m]["order"], 1)
            if data[c["id"]]["verdict"] == "Violated"
        ]
        rows.append(dict(model=m, variant=v, first=min(positions, default=None)))
    totals = {k: sum((r["first"] or 10000) <= k for r in rows) for k in KS}
    save(out / "stress.json", dict(rows=rows, counts=totals))
    print(rows, totals)


if __name__ == "__main__":
    import sys

    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results")
