"""Prepare fresh authoring packets with the same vocabulary and review workload."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from scout.induction import suggest
from .study import CASES, load


def prepare(folder):
    folder.mkdir(parents=True, exist_ok=False)
    refs = load("reference")
    frozen = load("results")
    elapsed = {}
    for name, build in CASES.items():
        graph = build(False)
        start = perf_counter()
        ranked = suggest(graph)
        elapsed[name] = perf_counter() - start
        offers = [[r["trigger"], r["phase"], r["atom"], r["value"]] for r in ranked]
        if offers != frozen[name]["offers"]:
            raise ValueError(f"candidate drift for {name}")
        packet = dict(atoms=graph["atoms"], tasks=[r[-1] for r in refs[name]])
        for arm in ("manual", "assisted"):
            if arm == "assisted":
                packet["offers"] = offers
            (folder / f"{name}-{arm}.json").write_text(json.dumps(packet), encoding="utf8")
    return elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(prepare(parser.parse_args().folder)))
