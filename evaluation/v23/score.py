"""Audit complete task pairs and the frozen agent decisions, without API dependencies."""

from collections import Counter
import json
from pathlib import Path


def read(name):
    return json.loads(Path(__file__).with_name(name + ".json").read_text(encoding="utf8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def score(refs, results, reviews, trials):
    require(refs.keys() == results.keys() == reviews.keys() and len(refs) == 5, "case mismatch")
    summary = {}
    for name, data in results.items():
        offers = data["offers"]
        require(len(refs[name]) == 6 and len(offers) == 10, "wrong cutoff")
        seen = set()
        counts = Counter()
        for offer, (decision, reason), base, target in zip(
                offers, reviews[name], data["base"]["suggestions"],
                data["target"]["suggestions"], strict=True):
            require(reason and base["hits"] and not base["misses"], "unsupported offer")
            if type(decision) is int:
                require(1 <= decision <= 6 and decision not in seen, "invalid credit")
                require(offer == refs[name][decision - 1][:4], "reference mismatch")
                seen.add(decision)
                decision = "match"
            else:
                require(decision in ("additional", "incidental", "duplicate"), "bad review")
            counts[decision] += 1
            if target["hits"] and not target["misses"]:
                counts["transfer"] += 1
        for arm in ("base", "target"):
            checks = data[arm]["reference"]
            require(len(checks) == 6 and all(c["hits"] and not c["misses"] for c in checks),
                    "reference failed or absent")
        summary[name] = dict(counts, missed=sorted(set(range(1, 7)) - seen))

    elapsed = Counter()
    used = set()
    selected = 0
    workers = {}
    for trial in trials:
        name, arm = trial["case"], trial["arm"]
        require(arm in ("manual", "assisted") and (name, arm) not in used, "invalid pair")
        used.add((name, arm))
        workers.setdefault(name, set()).add(trial["worker"])
        delta = trial["end_ns"] - trial["start_ns"]
        require(delta > 0, "invalid clock")
        elapsed[arm] += delta
        summary[name][arm] = delta / 1e9
        for answer, reference in zip(trial["answer"], refs[name], strict=True):
            if type(answer) is int:
                require(arm == "assisted" and 1 <= answer <= 10, "invalid reuse")
                answer = results[name]["offers"][answer - 1]
                selected += 1
            require(json.dumps(answer) == json.dumps(reference[:4]), "incorrect authoring")
    require(len(used) == 10 and all(len(w) == 2 for w in workers.values()), "incomplete pairs")
    return dict(cases=summary, selected=selected, manual_s=elapsed["manual"] / 1e9,
                assisted_s=elapsed["assisted"] / 1e9,
                reduction_percent=100 * (1 - elapsed["assisted"] / elapsed["manual"]))


if __name__ == "__main__":
    print(json.dumps(score(*(read(n) for n in ("reference", "results", "review", "trials"))),
                     indent=2))
