"""Export compact worker logs or replay their CPU accounting without Scout.

Events are [worker CPU seconds, label]. Positive integers are one-based model
numbers for primary passes, negatives are repeats, and lists are atomic commits.
Times are preserved as recorded, including process overhead between windows.
Review times come from the published reports. This checks timing arithmetic
and scheduling, not the underlying clock readings, witnesses or databases.

    python -m evaluation.real.timing export ../b3 evaluation/real/results/timing.json
    python -m evaluation.real.timing audit evaluation/real/results/timing.json
"""
import argparse
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
from statistics import median

from .adjudicate import POLICIES, check, read

RESULTS = Path(__file__).resolve().parent / "results"
SCHEMA = "scout-real-timing/1"
PAIR = ("project", "batch")
ALL = (*PAIR, "single", "project-full", "batch-full")
STUDIES = {"initial": ("paired", ALL), "optimized1": ("retest/1", PAIR),
           "optimized2": ("retest/2", PAIR), "optimized3": ("retest/3", ALL),
           "cold": ("cold", PAIR)}
# The final window is truncated at 360 passes.
LIMITS = (19, 34, 22, 27, 31, 21, 29, 33, 25, 23, 30, 28, 24, 14)
MODELS = [f"{lang}_{policy}_{cap}"
          for policy in sorted(POLICIES, key=lambda p: sha256(p.encode()).digest())
          for lang, cap in product(("cpp", "py", "rust"), (1, 2, 3))]
INDEX = {name: i for i, name in enumerate(MODELS, 1)}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def compact(window):
    start, *middle, last = window["events"]
    check("first event", start["event"], "start")
    events = []
    for event in middle:
        if event["event"] == "pass":
            phase = event["phase"]
            require(type(phase) is int and phase in (1, 2), "invalid phase")
            label = INDEX[event["model"]] * (1 if phase == 1 else -1)
        else:
            check("event", event["event"], "commit")
            label = [INDEX[m] for m in event["models"]]
        events.append([event["cpu"], label])
    return dict(allocation=window["allocation"], cpu=window["cpu"], wall=window["seconds"],
                saved=start["saved"], start=start["cpu"], events=events, end=last["cpu"],
                status=last["event"], exit=window["exit"], checker_cpu=last["checker_cpu"],
                checker_wall=last["checker_wall"])


def export(root):
    studies = {}
    for key, (source, arms) in STUDIES.items():
        studies[key] = {}
        for arm in arms:
            files = sorted((root / source / arm).glob("window-*.json"))
            check(f"{key}/{arm} filenames", [p.name for p in files],
                  [f"window-{i:02}.json" for i in range(len(files))])
            studies[key][arm] = [compact(read(p)) for p in files]
    return dict(schema=SCHEMA, models=MODELS, studies=studies)


def seconds(value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
            "invalid time measurement")
    return value


def replay(arm, windows):
    """Check observed labels against an independent pass/commit cursor."""
    full = arm.endswith("-full")
    width = 9 if arm.startswith("project") else 1
    limits = (360,) if full else LIMITS
    check(f"{arm} windows", len(windows), len(limits))
    saved = 0
    timeline = []
    metrics = dict(cpu=0, wall=0, checker_cpu=0, checker_wall=0)
    for allocation, window in zip(limits, windows, strict=True):
        check("allocation", window["allocation"], allocation)
        check("resume cursor", window["saved"], saved)
        check("exit", [window["status"], window["exit"]],
              ["complete", 0] if full else ["preempt", 91])
        previous = seconds(window["start"])
        phase_offset = passes = 0
        for stamp, label in window["events"]:
            require(previous <= seconds(stamp), "CPU time moved backwards")
            previous = stamp
            if phase_offset == 2 * width:
                check("commit", label, list(range(saved + 1, saved + width + 1)))
                saved += width
                phase_offset = 0
            else:
                model = saved + phase_offset % width + 1
                check("pass", label, model if phase_offset < width else -model)
                phase_offset += 1
                passes += 1
            timeline.append((metrics["cpu"] + stamp, label))
        check("pass count", passes, allocation)
        require(phase_offset < 2 * width, "missing atomic commit")
        require(previous <= seconds(window["end"]) <= seconds(window["cpu"]) + .001,
                "invalid final CPU time")
        for field in metrics:
            metrics[field] += seconds(window[field])
    metrics["windows"] = len(limits)
    return metrics, timeline


def count(timeline, cutoff=math.inf):
    phases = set()
    passes = committed = 0
    for stamp, label in timeline:
        if stamp > cutoff:
            break
        if isinstance(label, list):
            committed += len(label)
        else:
            phases.add(label)
            passes += 1
    return dict(validated=5 * committed, passes=passes, duplicated=passes - len(phases),
                unique_uncommitted=len(phases) - 2 * committed)


def effect(old, new):
    def delta(key):
        return (new[key] - old[key]) / old[key] if old[key] else None

    growth = delta("validated")
    reduction = ((old["duplicated"] - new["duplicated"]) / old["duplicated"]
                 if old["duplicated"] else None)
    return dict(coverage_gain=growth, duplicate_reduction=reduction,
                both_met=growth is not None and growth >= .30
                and reduction is not None and reduction >= .50)


def verify_study(key, study, result):
    arms = STUDIES[key][1]
    check("archived arms", sorted(study), sorted(arms))
    check("reported arms", sorted(result["arms"]), sorted(arms))
    timings, timelines = {}, {}
    for arm in arms:
        timing, timeline = replay(arm, study[arm])
        reported = result["arms"][arm]
        timing.update(count(timeline))
        check(f"{key}/{arm}", {k: reported[k] for k in timing}, timing)
        timings[arm], timelines[arm] = timing, timeline
    for field, left, right in (("equal_pass", "project", "batch"),
                               ("external_control", "single", "batch"),
                               ("uninterrupted", "project-full", "batch-full")):
        expected = effect(timings[left], timings[right]) if left in arms else None
        check(f"{key}/{field}", result[field], expected)
    for field in ("equal_cpu", "equal_cpu_with_review"):
        review = {a: seconds(result["arms"][a]["review_cpu"]) if field.endswith("review") else 0
                  for a in arms}
        limit = min(timings[a]["cpu"] + review[a] for a in PAIR)
        rows = {a: count(timelines[a], limit - review[a]) for a in arms if not a.endswith("-full")}
        check(f"{key}/{field}", result[field], dict(cpu_budget=limit, arms=rows,
              effect=effect(rows["project"], rows["batch"])))


def audit(archive, results):
    check("schema", archive["schema"], SCHEMA)
    check("model order", archive["models"], MODELS)
    check("studies", sorted(archive["studies"]), sorted(STUDIES))
    optimized = read(results / "optimized.json")
    rounds = optimized["rounds"]
    check("optimized rounds", len(rounds), 3)
    reports = {f"optimized{i}": row for i, row in enumerate(rounds, 1)}
    reports.update(initial=read(results / "initial.json"), cold=read(results / "cold.json"))
    for key, study in archive["studies"].items():
        verify_study(key, study, reports[key])
    summary = {}
    for field in ("equal_cpu", "equal_cpu_with_review"):
        summary[field] = {}
        for metric in ("coverage_gain", "duplicate_reduction"):
            values = [r[field]["effect"][metric] for r in rounds]
            summary[field][metric] = dict(minimum=min(values), median=median(values), maximum=max(values))
    check("optimized aggregate", optimized["matched_cpu"], summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for action in ("export", "audit"):
        cmd = sub.add_parser(action)
        if action == "export":
            cmd.add_argument("root", type=Path)
        cmd.add_argument("archive", type=Path)
        cmd.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    try:
        obj = export(args.root) if args.command == "export" else read(args.archive)
        audit(obj, args.results)
        if args.command == "export":
            with args.archive.open("x", encoding="utf-8") as f:
                json.dump(obj, f, separators=(",", ":"), allow_nan=False)
                f.write("\n")
        print("Verified all five studies, worker schedules, CPU cutoffs and effects.")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
