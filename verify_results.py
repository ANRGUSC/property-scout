"""Check that a clean rerun reproduces rankings, verdicts and study counts."""

import sys
from evaluate import ROOT, read, SCENARIOS, ALTS, KS


def verify(output):
    base = ROOT / "results"
    for f in [
        "freeze.json",
        "stress-freeze.json",
        "stress.json",
        "native-freeze.json",
        "controls.json",
    ]:
        assert read(output / f) == read(base / f), f
    for f in ["summary.json", "native.json", "relations.json"]:
        a, b = read(output / f), read(base / f)
        if f == "summary.json":
            assert a["aggregate"] == b["aggregate"] and a["faults"] == b["faults"]
        else:
            assert a["summary"] == b["summary"]
    for family in ["typed", "auto", "native"]:
        for path in (base / family).glob("*.json.gz"):
            a = read(path)
            b = read(output / family / path.name)
            if "cards" in a:

                def sig(obj):
                    return [
                        (x["id"], x["trials"], x["status"], x["rank"])
                        for x in obj["cards"]
                    ]

            else:

                def sig(obj):
                    return {k: (v["verdict"], v["activation"]) for k, v in obj.items()}

            assert sig(a) == sig(b), path.name
    print("Reproduced rankings, trials and mutation scores.")


if __name__ == "__main__":
    from pathlib import Path

    verify(Path(sys.argv[1]))
