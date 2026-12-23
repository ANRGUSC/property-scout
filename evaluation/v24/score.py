"""Audit randomized assignment, exact answers and quality from recorded observations."""

from collections import Counter
import json
from pathlib import Path


def read(name):
    return json.loads(Path(__file__).with_name(name + ".json").read_text())


def score(results, reference, trials):
    if set(results) != set(reference) or len(results) != 10:
        raise ValueError("case mismatch")
    totals = {arm: Counter() for arm in ("baseline", "candidate")}
    effort = {arm: Counter() for arm in ("manual", "assisted")}
    for i, name in enumerate(sorted(results)):
        refs = [r[:4] for r in reference[name]]
        case = results[name]
        if len(refs) != 6 or case["references"] != [["Verified"] * 6] * 3:
            raise ValueError("unsupported reference")
        for arm, counts in totals.items():
            row = case[arm]
            offers = row["offers"]
            matches = [j for j, ref in enumerate(refs, 1) if ref in offers]
            if (matches != row["matches"] or len(offers) > 10 or
                    len(offers) != len(row["transfer"])):
                raise ValueError("invalid score")
            counts.update(row["transfer"])
            counts.update(matches=len(matches), offered=len(offers))
        offers = case["candidate"]["offers"]
        for arm, counts in effort.items():
            trial = trials[name][arm]
            worker_a = (i in (9, 2, 1, 4, 5)) == (arm == "assisted")
            elapsed = trial["end_ns"] - trial["start_ns"]
            if trial["worker"] != ("A" if worker_a else "B") or elapsed <= 0:
                raise ValueError("assignment or time mismatch")
            counts["seconds"] += elapsed / 1e9
            for ans, ref in zip(trial["answer"], refs, strict=True):
                if type(ans) is int:
                    if arm != "assisted" or not 1 <= ans <= len(offers):
                        raise ValueError("invalid selection")
                    counts["selected"] += 1
                    ans = offers[ans - 1]
                counts["correct"] += json.dumps(ans) == json.dumps(ref)
        effort["assisted"]["ranking_seconds"] += trials[name]["ranking_seconds"]
    return dict(quality=totals, editing=effort)


if __name__ == "__main__":
    print(json.dumps(score(read("results"), read("reference"), read("trials")), indent=2))
