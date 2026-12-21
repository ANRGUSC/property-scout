"""Final cache-isolated comparison with independent timing replay for each pair."""
import argparse
from pathlib import Path

from scout import campaign
from . import adjudicate, report, retest, timing, trials


def audit(obj):
    rounds = obj["rounds"]
    adjudicate.check("round count", len(rounds), 3)
    for i, result in enumerate(rounds):
        adjudicate.check("execution order", result["execution_order"], list(timing.PAIR[::(-1)**i]))
        timing.verify_study("cold", result["windows"], result)
        adjudicate.check("baseline", result["baseline"], trials.BASE)
        adjudicate.check("predictions", result["predictions_sha256"], trials.PREDICTIONS)
        adjudicate.check("campaign", result["campaign_sha256"], rounds[0]["campaign_sha256"])
    adjudicate.check("aggregate", obj["matched_cpu"], retest.aggregate(rounds))


def identities():
    files = sorted((trials.ROOT / "scout").glob("*.py")) + sorted(trials.HERE.glob("*.py"))
    return dict(sources={str(p.relative_to(trials.ROOT)): trials.digest(p) for p in files},
                portable=campaign.portable_identity(),
                native={k: campaign.engine_identity(k) for k in ("ltl", "recover")})


def run(data, root):
    root.mkdir(parents=True, exist_ok=False)
    before = identities()
    rounds = []
    for i in range(3):
        arms = timing.PAIR[::(-1)**i]
        out = root / str(i+1)
        trials.execute(data, out, arms=arms)
        result = report.summarize(data, out, selected=arms)
        result["execution_order"] = list(arms)
        result["windows"] = {a: [timing.compact(adjudicate.read(p))
                                 for p in sorted((out / a).glob("window-*.json"))] for a in arms}
        trials.save(out / "report.json", result)
        print(i+1, result["equal_cpu_with_review"], flush=True)
        rounds.append(result)
    adjudicate.check("code and engines", identities(), before)
    obj = dict(rounds=rounds, matched_cpu=retest.aggregate(rounds), **before)
    audit(obj)
    return obj


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--run", nargs=2, metavar=("DATA", "OUTPUT"), type=Path)
    args = parser.parse_args()
    if args.run:
        obj = run(*(p.resolve() for p in args.run))
        with args.file.open("x", encoding="utf-8") as f:
            print(adjudicate.canonical(obj), file=f)
    audit(adjudicate.read(args.file))
    print("Three cache-isolated comparisons verified.")
