from evaluate import ROOT, SCENARIOS, read, KS
from scout.viewer import make_model, write_html
from pathlib import Path
import sys

TITLES = dict(
    raft="Raft · Rolling upgrade",
    commit="Two-phase commit · Recovery",
    reliable="ESP-NOW · Two-phase commit",
    base="Escrow · Approval",
    deadline="Escrow · Deadline",
    counter="Bounded counter",
    mutex="Mutual exclusion",
    delivery="Reliable delivery",
    election="Leader election",
    consensus="Two-ballot consensus",
    framing="CRC and retry",
    repair="Idempotent write",
)


def build(folder, dest):
    s = read(folder / "summary.json")
    stress = read(folder / "stress.json")
    native = read(folder / "native.json")
    ext = read(folder / "relations.json")
    models = {}
    table = []
    for name, title in TITLES.items():
        g, _ = read(folder / "graphs" / (name + ".json.gz"))
        r = read(folder / "typed" / (name + ".json.gz"))
        alts = []
        for f in s["faults"]:
            if f["model"] != name:
                continue
            stem = name + "-" + f["variant"] + ".json.gz"
            changes = read(folder / "typed" / stem)
            target, _ = read(folder / "graphs" / stem)
            alts.append((f["label"], target, changes))
            sr = next(
                (x["first"] for x in stress["rows"] if x["variant"] == f["variant"]),
                None,
            )
            table.append(
                [
                    name,
                    f["label"],
                    f["kind"],
                    f["typed"]["first"],
                    f["auto"]["first"],
                    sr,
                    f["typed"]["first_id"],
                ]
            )
        models[name] = make_model(r, g, title, alts)
    curves = {
        str(k): [
            s["aggregate"]["typed"]["curves"][str(k)]["ranked"],
            stress["counts"][str(k)],
            s["aggregate"]["auto"]["curves"][str(k)]["ranked"],
            s["aggregate"]["typed"]["curves"][str(k)]["random"],
            s["aggregate"]["typed"]["curves"][str(k)]["score"],
        ]
        for k in KS
    }
    write_html(
        dest,
        dict(
            models=models,
            table=table,
            curves=curves,
            validation=read(folder / "validation.json"),
            native=native["summary"],
            extension=ext["summary"],
            pins=s["pins"],
        ),
    )


if __name__ == "__main__":
    build(
        Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results",
        Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "Property-Scout.html",
    )
