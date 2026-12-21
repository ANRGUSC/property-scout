"""Reconcile the request log, phase accounting and independent evidence audit."""

import argparse
from collections import Counter
from pathlib import Path
import time

from scout import batch, project
from . import adjudicate, score, trials
from .worker import orders


ARMS = ("project", "batch", "single", "project-full", "batch-full")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expected_window(groups, saved, width, allocation):
    # Simulate only the order and atomicity. No predictions are used here.
    events = []
    pending = [m for g in groups for m in g][saved:]
    while allocation:
        names = pending[:width]
        require(len(names) == width, "allocation beyond campaign")
        for phase in (1, 2):
            for model in names:
                if allocation == 0:
                    return events
                events.append(("pass", model, phase))
                allocation -= 1
        events.append(("commit", names))
        pending = pending[width:]
    return events


def reconcile(groups, arm, windows):
    limits = (trials.BUDGET,) if arm.endswith("-full") else trials.WINDOWS
    available = trials.BUDGET
    cpu = elapsed = checker = checker_wall = 0
    width = 9 if arm.startswith("project") else 1
    commits, timeline = [], []
    for limit, window in zip(limits, windows):
        allocation = min(limit, available)
        require(allocation > 0 and allocation == window["allocation"], "changed budget")
        available -= allocation
        events = window["events"]
        require(events[0]["event"] == "start" and events[0]["saved"] == len(commits),
                "resume cursor mismatch")
        observed = []
        for e in events[1:-1]:
            if e["event"] == "pass":
                observed.append(("pass", e["model"], e["phase"]))
            else:
                require(e["event"] == "commit", "unexpected event")
                observed.append(("commit", e["models"]))
        require(expected_window(groups, len(commits), width, allocation) == observed,
                "unexpected pass order or commit boundary")
        last = events[-1]
        end = ("complete", 0) if arm.endswith("-full") else ("preempt", 91)
        require((last["event"], window["exit"]) == end, "worker exit mismatch")
        for earlier, later in zip(events, events[1:]):
            require(0 <= earlier["cpu"] <= later["cpu"] <= window["cpu"] + .001,
                    "inconsistent CPU record")
        for e, event in zip(events[1:-1], observed, strict=True):
            timeline.append((cpu + e["cpu"], event))
            if e["event"] == "commit":
                commits.extend(e["models"])
        cpu += window["cpu"]
        elapsed += window["seconds"]
        checker += last["checker_cpu"]
        checker_wall += last["checker_wall"]
    require(not available and len(windows) <= len(limits), "missing window or unexpected worker")
    return commits, timeline, dict(cpu=cpu, wall=elapsed, checker_cpu=checker,
                                   checker_wall=checker_wall, windows=len(windows))


def totals(timeline, cutoff=float("inf")):
    # Charge every pass when it starts. No credit before a successful commit.
    passes = Counter()
    commits = []
    for timestamp, event in timeline:
        if timestamp > cutoff:
            break
        if event[0] == "pass":
            passes[event[1:]] += 1
        else:
            commits.extend(event[1])
    require(all(passes[m, phase] for m in commits for phase in (1, 2)), "commit lacks two passes")
    return dict(validated=len(commits)*5, passes=passes.total(), duplicated=passes.total()-len(passes),
                unique_uncommitted=len(passes)-2*len(commits))


def effect(before, after):
    n, d = before["validated"], before["duplicated"]
    coverage = (after["validated"]-n) / n if n else None
    reduction = (d-after["duplicated"]) / d if d else None
    return dict(coverage_gain=coverage, duplicate_reduction=reduction,
                both_met=coverage is not None and coverage >= .30 and reduction is not None and reduction >= .50)


def summarize(data, root, *, selected=ARMS):
    require(trials.digest(trials.HERE / "predictions.json") == trials.PREDICTIONS, "prediction drift")
    audited = adjudicate.audit(data)
    start_audit = adjudicate.read(root / "audit.json")
    require(all(start_audit[k] == v for k, v in audited.items()), "changed audit")
    manifest_path = data / "campaign.json"
    groups = orders(adjudicate.read(manifest_path))
    arms, timelines = {}, {}
    for arm in selected:
        directory = root / arm
        database = directory / "db"
        logs = sorted(directory.glob("window-*.json"))
        windows = list(map(adjudicate.read, logs))
        committed, timeline, timing = reconcile(groups, arm, windows)
        start = time.monotonic(), trials.cpu()
        result = score.score(database, manifest_path, previous=not arm.startswith("batch"))
        if arm.startswith("batch"):
            with project.connect(database) as db:
                batch.validate(db)
                require(db.execute("SELECT COUNT(*) FROM scout_checkpoints").fetchone()[0] ==
                        len(committed), "checkpoint count mismatch")
        timing.update(review_seconds=time.monotonic()-start[0], review_cpu=trials.cpu()-start[1])
        require(result.pop("models") == committed, "durable coverage differs from event log")
        metrics = totals(timeline)
        require(metrics["passes"] == trials.BUDGET and metrics["validated"] == result["validated"],
                "score mismatch")
        if arm.endswith("-full"):
            require(metrics["validated"] == 900 and not metrics["duplicated"], "uninterrupted loss")
        arms[arm] = {**result, **metrics, **timing}
        timelines[arm] = timeline

    def sensitivity(include_review):
        # Conservative accounting: reserve each arm's entire measured audit,
        # even when the CPU cutoff would stop that arm early.
        audit = {a: arms[a]["review_cpu"] if include_review else 0 for a in selected}
        budget = min(arms[a]["cpu"] + audit[a] for a in ("project", "batch"))
        rows = {a: totals(timelines[a], budget-audit[a]) for a in ("project", "batch", "single") if a in selected}
        return dict(cpu_budget=budget, arms=rows, effect=effect(rows["project"], rows["batch"]))

    return dict(schema="scout-real-results/1", baseline=trials.BASE,
                predictions_sha256=trials.PREDICTIONS, campaign_sha256=trials.digest(manifest_path),
                audit=start_audit, arms=arms, equal_pass=effect(arms["project"], arms["batch"]),
                external_control=effect(arms["single"], arms["batch"]) if "single" in arms else None,
                uninterrupted=(effect(arms["project-full"], arms["batch-full"])
                               if "project-full" in arms else None),
                equal_cpu=sensitivity(False), equal_cpu_with_review=sensitivity(True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("-o", "--file", type=Path, required=True)
    args = parser.parse_args()
    trials.save(args.file, summarize(args.data, args.output))
