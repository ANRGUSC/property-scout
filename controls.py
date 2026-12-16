"""Metamorphic negative controls and checks of exported frontend code."""

from pathlib import Path
from copy import deepcopy
import sys, tempfile, importlib.util, random
from evaluate import ROOT, SCENARIOS, read, save
from scout.engine import frontend
from scout.miner import requery
from scout.__main__ import emit_python


def shuffled(g):
    g = deepcopy(g)
    # Changing edge slots and action display names preserves all atom labels.
    # Duplicate a real successor with exactly the same proposition valuations.
    for r in g["rows"]:
        r["actions"].reverse()
        for i, a in enumerate(r["actions"]):
            a["name"] = "row action " + str(i)
        if r["actions"]:
            r["actions"].append(deepcopy(r["actions"][0]))
    return g


def emitted(g, r):
    frontend()
    import stateright as sr

    ids = [c["id"] for c in r["cards"] if c["rank"]][:10]
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "generated.py"
        path.write_text(emit_python(r, ids))
        spec = importlib.util.spec_from_file_location("generated", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        def transitions(s):
            return [(str(i), a["to"]) for i, a in enumerate(g["rows"][s]["actions"])]

        model = sr.Model(g["initial"], transitions)
        atoms = {
            k: (
                sr.atom(k, lambda i, k=k: k in g["rows"][i]["truth"])
                if v == "state"
                else sr.step(
                    k,
                    lambda s, a, t, k=k: k in g["rows"][s]["actions"][int(a)]["truth"],
                )
            )
            for k, v in g["atoms"].items()
        }
        results = model.check(
            *mod.properties(atoms), backend="stateright-tl", mode=g["mode"], timeout=60
        )
        assert results.complete and all(
            x.verdict == "Verified" for x in results.results
        )
        return len(ids)


def main(out):
    rows = {}
    for name in SCENARIOS:
        g, _ = read(out / "graphs" / (name + ".json.gz"))
        r = read(out / "typed" / (name + ".json.gz"))
        values = requery(shuffled(g), r, only_ranked=True)
        assert all(
            x["verdict"] == "Verified" and x["activation"] == "Violated"
            for x in values.values()
        )
        rows[name] = dict(stable=len(values), exported=emitted(g, r))
    print(rows)
    save(out / "controls.json", rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results")
