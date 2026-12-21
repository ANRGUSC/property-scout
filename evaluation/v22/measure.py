"""Run fresh paired process trials and emit a complete machine-readable score."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import inspect
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

from . import manual, oracle
from .fixtures import MODELS, PRODUCT_LIMIT, SECONDS, fingerprint, load, prepare, save


ORDERS = (("scout", "manual"), ("manual", "scout"), ("scout", "manual"))
COMMON_REVIEW = ("fidelity", "negative_control", "assumptions")


def worker(arm, fixture_root, output):
    if arm == "scout":
        from . import scout_arm
        implementation = scout_arm
    else:
        implementation = manual
    implementation.run(output, fixture_root)
    result = implementation.review(output, fixture_root)
    open_items = dict.fromkeys(COMMON_REVIEW, len(MODELS))
    result.update(common_review_items_open=open_items, explicit_reviewer_decisions=0)
    save(output / "observations.json", result)


def preflight():
    from scout import campaign, engine, project

    if "checks" not in inspect.signature(project.run).parameters:
        raise RuntimeError("this checkout does not provide opt-in project checks")
    frontend = engine.frontend()
    revision = subprocess.run(["git", "-C", str(frontend), "rev-parse", "HEAD"], text=True,
                              capture_output=True, check=False)
    return dict(stateright_tl_sha256=campaign.engine_identity("ctlstar"),
                frontend_revision=revision.stdout.strip() if revision.returncode == 0 else None,
                portable=campaign.portable_identity())


def run_trial(arm, fixture_root, output, answer_key):
    output.mkdir()
    command = [sys.executable, "-m", "evaluation.v22.measure", "--worker", arm,
               str(fixture_root), str(output)]
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = perf_counter_ns()
    with (output / "process.log").open("wb") as log:
        process = subprocess.run(command, check=False, stdout=log, stderr=subprocess.STDOUT)
    wall = (perf_counter_ns() - start) / 1e9
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    user, system = after.ru_utime - before.ru_utime, after.ru_stime - before.ru_stime
    observations = output / "observations.json"
    result = load(observations) if observations.is_file() and process.returncode == 0 else dict(decisions=[])
    # Adjudication happens after timing and in a process separate from either workflow.
    assessment = oracle.score(answer_key, result["decisions"])
    return dict(arm=arm, exit_code=process.returncode, wall_seconds=wall, cpu_seconds=user + system,
                user_cpu_seconds=user, system_cpu_seconds=system, score=assessment, observations=result)


def summary(trials):
    arms = {}
    for arm in ("scout", "manual"):
        rows = [row for row in trials if row["arm"] == arm and "exit_code" in row]
        if not rows:
            arms[arm] = dict(trials=0)
            continue
        successful = [row for row in rows if row["exit_code"] == 0]
        arms[arm] = dict(trials=len(rows), completed=len(successful),
                         possible_per_trial=rows[0]["score"]["possible"],
                         points_by_trial=[r["score"]["points"] for r in rows],
                         expected_dispositions=dict(Counter(
                             row["expected"] for row in rows[0]["score"]["rows"])),
                         correct_dispositions_by_trial=[
                             dict(Counter(cell["expected"] for cell in row["score"]["rows"] if cell["point"]))
                             for row in rows])
        if successful:
            timing = {key: median(r[key] for r in successful) for key in ("wall_seconds", "cpu_seconds")}
            arms[arm]["median_completed"] = timing
    return arms


def measure(output):
    output.mkdir()
    fixture_root = output / "fixtures"
    prepare(fixture_root)
    answer_key = oracle.adjudication(fixture_root)
    try:
        engines, unavailable = preflight(), None
    except (OSError, RuntimeError, ValueError) as exc:
        engines, unavailable = {}, str(exc)
    supplied = {path.name: fingerprint(load(path)) for path in sorted(fixture_root.glob("*.json"))}
    checkout = subprocess.run(["git", "rev-parse", "HEAD"], text=True, capture_output=True, check=True)
    trials = []
    for pair, order in enumerate(ORDERS, 1):
        for arm in order:
            if arm == "scout" and unavailable:
                trials.append(dict(pair=pair, arm=arm, unavailable=unavailable))
                continue
            result = run_trial(arm, fixture_root, output / f"pair-{pair}-{arm}", answer_key)
            trials.append(dict(pair=pair, **result))
    report = dict(schema="scout-v22-local-comparison/1", observed_utc=datetime.now(timezone.utc).isoformat(),
                  checkout=checkout.stdout.strip(), python=platform.python_version(), platform=platform.platform(),
                  cpu_logical_available=len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                  limits=dict(seconds=SECONDS, product_nodes=PRODUCT_LIMIT),
                  cost_observations=dict(human_review_seconds=None, authoring_seconds=None, ai_requests=None,
                                         ai_tokens=None, ai_cost=None),
                  commands=dict(worker="python -m evaluation.v22.measure --worker ARM FIXTURES OUTPUT"),
                  engines=engines, fixture_files=supplied, answer_key=answer_key, trials=trials, summary=summary(trials))
    save(output / "results.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for raw evidence and scores")
    parser.add_argument("worker_output", type=Path, nargs="?", help=argparse.SUPPRESS)
    parser.add_argument("--worker", choices=("scout", "manual"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        if args.worker_output is None:
            parser.error("worker output required")
        worker(args.worker, args.output, args.worker_output)
        return 0
    if args.worker_output is not None:
        parser.error("choose one output directory")
    report = measure(args.output.resolve())
    print(f"Results: {args.output / 'results.json'}")
    for arm, result in report["summary"].items():
        if not result["trials"]:
            print(f"{arm}: unavailable")
        else:
            print(f"{arm}: {result['points_by_trial']} / {result['possible_per_trial']} per trial")
    return int(any(result.get("points_by_trial") != [len(MODELS)] * len(ORDERS)
                   for result in report["summary"].values())
               or any(row.get("score", {}).get("unexpected_rows") for row in report["trials"]))


if __name__ == "__main__":
    raise SystemExit(main())
