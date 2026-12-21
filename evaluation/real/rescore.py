"""Measure the same full review on both workflows without rerunning workers."""
import argparse
from pathlib import Path
from statistics import median

from scout import batch, project
from . import adjudicate, score, timing, trials


def summarize(archive, samples):
    expected = sorted(k for k in timing.STUDIES if k != "initial")
    adjudicate.check("studies", sorted(samples), expected)
    outcomes = {}
    for key, pairs in samples.items():
        adjudicate.check("arms", sorted(pairs), sorted(timing.PAIR))
        rows = {}
        for arm in timing.PAIR:
            times, line = timing.replay(arm, archive["studies"][key][arm])
            costs = pairs[arm]
            timing.require(len(costs) == 3, "expected three full reviews")
            rows[arm] = (times["cpu"], line, median(map(timing.seconds, costs)))
        limit = min(cpu + review for cpu, _, review in rows.values())
        counts = {a: timing.count(line, limit - review) for a, (_, line, review) in rows.items()}
        outcomes[key] = dict(arms=counts, cpu_budget=limit,
                             effect=timing.effect(counts["project"], counts["batch"]))
    medians = {k: median(outcomes[f"optimized{i}"]["effect"][k] for i in (1, 2, 3))
               for k in ("coverage_gain", "duplicate_reduction")}
    return dict(samples=samples, outcomes=outcomes, optimized_medians=medians)


def measure(root, archive):
    manifest = root / "data" / "campaign.json"
    adjudicate.audit(manifest.parent)
    samples = {}
    for key, (folder, _) in timing.STUDIES.items():
        if key == "initial":
            continue
        expected = adjudicate.read(root / folder / "report.json")
        timing.verify_study(key, archive["studies"][key], expected)
        samples[key] = {arm: [] for arm in timing.PAIR}
        for i in range(3):
            for arm in timing.PAIR[::(-1)**i]:
                dbpath = root / folder / arm / "db"
                start = trials.cpu()
                result = score.score(dbpath, manifest, previous=arm == "project")
                if arm == "batch":
                    with project.connect(dbpath) as db:
                        batch.validate(db)
                        count = db.execute("SELECT COUNT(*) FROM scout_checkpoints").fetchone()[0]
                        adjudicate.check("checkpoints", count, len(result["models"]))
                samples[key][arm].append(trials.cpu()-start)
                order = result.pop("models")
                adjudicate.check("order", order, timing.MODELS[:len(order)])
                for field, value in result.items():
                    adjudicate.check(field, value, expected["arms"][arm][field])
        print(key, samples[key], flush=True)
    return summarize(archive, samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", type=Path, help="root with original data, retest and cold directories")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    archive = adjudicate.read(timing.RESULTS / "timing.json")
    timing.audit(archive, timing.RESULTS)
    if args.measure:
        trials.save(args.file, measure(args.measure, archive))
    else:
        report = adjudicate.read(args.file)
        adjudicate.check("review accounting", report, summarize(archive, report["samples"]))
        print("Review accounting verified.")
