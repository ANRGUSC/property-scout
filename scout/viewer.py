"""Portable, dependency-free HTML with selected cards and replayable lassos."""

from pathlib import Path
import json


def make_model(r, g, name, alts=()):
    ids = r.get("shortlist", [c["id"] for c in r["cards"] if c["rank"]])
    index = {c["id"]: c for c in r["cards"]}
    cards = []

    def encode(tr, graph):
        if not tr:
            return None
        s = tr["start"]
        rows = []
        for part in ("prefix", "cycle"):
            for h in tr[part]:
                edge = (
                    graph["rows"][s]["actions"][h["slot"]] if h["slot"] >= 0 else None
                )
                rows.append(
                    [
                        s,
                        h["action"] or "stutter",
                        h["to"],
                        part == "cycle",
                        graph["rows"][s]["truth"],
                        edge["truth"] if edge else [],
                    ]
                )
                s = h["to"]
        return rows

    subset = ids + ([c["id"] for c in r["cards"] if c["status"] == "challenge"][:8])
    if not subset:
        subset = [c["id"] for c in r["cards"][:8]]
    for i, k in enumerate(dict.fromkeys(subset)):
        c = index[k]
        traces = {}
        for label, graph, changes in alts:
            if changes.get(k, {}).get("trace"):
                traces[label] = encode(changes[k]["trace"], graph)
        if c["counter"]:
            traces["Baseline · " + c["counter_assumption"]] = encode(c["counter"], g)
        if c["witness"]:
            traces["Exercise · " + c["assumption"]] = encode(c["witness"], g)
        cards.append(
            dict(
                id=k,
                rank=i + 1 if k in ids else None,
                q=c["query"],
                formula=c["formula"],
                mode=c["assumption"],
                status=c["status"],
                trials=c["trials"],
                traces=traces,
                effects=[
                    label
                    for label, graph, changes in alts
                    if changes.get(k, {}).get("trace")
                ],
            )
        )
    return dict(
        name=name,
        cards=cards,
        states=r["states"],
        jobs=r["jobs"],
        mode=r["mode"],
        fair=r["profile"].get("fair", []),
        sources=r["profile"].get("sources", []),
        counts=r["counts"],
        checked=r["checked"],
        generated=r["generated"],
        schema=r["atoms"],
    )


def write_html(out, data):
    template = (Path(__file__).with_name("viewer.html")).read_text()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    out.write_text(template.replace("/*DATA*/null", payload))


def single(r, g, out, name):
    write_html(out, dict(models={"model": make_model(r, g, name)}))
