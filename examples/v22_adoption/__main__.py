"""Replay the local scheduler, queue, and document adoption checks."""

import argparse
import json
import os
import subprocess
from pathlib import Path

from scout import engine, portable
from scout.adapters import fingerprint
from scout.witness import explain

from .models import CASES, HISTORY_DEPTH, HISTORY_PATHS, STATE_LIMIT, VARIANTS
from .oracles import document_reference, queue_reference, scheduler_reference


PRODUCT_LIMIT = 10000
SECONDS = 30
SCHEMA = "scout-v22-adoption/1"
REFERENCE = "Property Scout docs/v22-adoption.md"
QUEUE_CTLSTAR = ("forall", ("always", ("implies", "waiting",
                                     ("exists", ("eventually", "all_items_delivered")))))


def _write_json(path, data):
    with path.open("x", encoding="utf-8") as destination:
        json.dump(data, destination, indent=2, sort_keys=True)
        destination.write("\n")


def _matches(expected, answer, label):
    verdict = "Verified" if expected else "Violated"
    if answer["verdict"] != verdict:
        raise ValueError(f"{label}: expected {verdict}, received {answer['verdict']}")


def _temporal(scenario, reference, *, native):
    results = {}
    for kind in ("ltl", "recover"):
        claims = [claim for claim in scenario.checks if claim.kind == kind]
        jobs = [(claim.formula, ()) for claim in claims]
        backends = {"python-portable": portable.run}
        if native:
            backends["stateright-tl"] = engine.run
        for name, checker in backends.items():
            answers = checker(scenario.graph, jobs, limit=PRODUCT_LIMIT, seconds=SECONDS, kind=kind)
            for claim, job in zip(claims, jobs):
                answer = answers[job]
                expected = reference["claims"][claim.id]
                _matches(expected, answer, f"{scenario.case}/{scenario.variant}/{claim.id}/{name}")
                if answer["verdict"] == "Violated":
                    explain(scenario.graph, job, answer, kind=kind)
                results.setdefault(claim.id, {
                    "expected": "Verified" if expected else "Violated", "kind": kind,
                    "formula": claim.formula, "statement": claim.statement, "results": {},
                })["results"][name] = answer
    return results


def _native_histories(scenario, paths, destination):
    engine.frontend()
    from histories import run, status

    checker = os.environ.get("SCOUT_HISTORY", "stateright-history")
    with destination.open("x", encoding="utf-8") as output:
        summary = run(scenario.graph, scenario.history_mapping, HISTORY_DEPTH,
                      HISTORY_PATHS, output, checker)
    visited = set()
    with destination.open(encoding="utf-8") as output:
        for line in output:
            entry = json.loads(line)
            key = tuple((hop["slot"], hop["action"], hop["to"]) for hop in entry["steps"])
            if key in visited or key not in paths or entry["depth_cut"] or entry["start"] != 0:
                raise ValueError("history exporter produced an unexpected path")
            visited.add(key)
            operations, expected = paths[key]
            if entry["history"] != dict(kind="register", initial=0, operations=operations):
                raise ValueError("history exporter disagrees with independently decoded action labels")
            _matches(expected, entry["report"], f"document/{scenario.variant}/register")
    expected_violations = sum(not valid for _, valid in paths.values())
    if (len(visited) != len(paths) or summary["paths"] != len(paths)
            or summary["emitted"] != len(paths) or summary["violated"] != expected_violations
            or any(summary[key] for key in ("depth_cut", "path_cut", "pending", "empty", "inconclusive"))
            or status(summary) != bool(expected_violations)):
        raise ValueError("history summary disagrees with the independent schedule oracle")
    return summary


def _register(scenario, reference, paths, directory, *, native):
    expected = reference["claims"]["register-linearizable"]
    sample = next(({"steps": [dict(slot=slot, action=action, to=target) for slot, action, target in path],
                    "operations": operations}
                   for path, (operations, valid) in paths.items() if not valid), None)
    result = {
        "kind": "history", "expected": "Verified" if expected else "Violated",
        "statement": "Every complete history respects the live revision register contract.",
        "results": {}, "first_oracle_violation": sample,
        "mapping": f"{scenario.variant}.mapping.json",
    }
    _write_json(directory / result["mapping"], scenario.history_mapping)
    if native:
        evidence = f"{scenario.variant}.histories.jsonl"
        summary = _native_histories(scenario, paths, directory / evidence)
        result["results"]["stateright-history"] = {
            "verdict": "Violated" if summary["violated"] else "Verified",
            "summary": summary, "evidence": evidence,
        }
    return result


def _extended(scenario, reference):
    variant = scenario.variant
    claims = reference["claims"]
    if scenario.case == "scheduler":
        checks = [(dict(id=f"{variant}-capacity-ctlstar", model=variant, kind="ctlstar",
                        formula=("forall", ("always", "within_worker_limit"))),
                   claims["worker-limit"])]
    elif scenario.case == "queue":
        checks = [
            (dict(id=f"{variant}-drain-reachability", model=variant, kind="recover",
                  formula="all_items_delivered"), claims["delivery-remains-possible"]),
            (dict(id=f"{variant}-resume-ctlstar", model=variant, kind="ctlstar",
                  formula=QUEUE_CTLSTAR), not reference["details"]["waiting_trap_states"]),
        ]
    else:
        checks = [(dict(id=f"{variant}-revision-history", model=variant, kind="history",
                        mapping=scenario.history_mapping, max_depth=HISTORY_DEPTH,
                        max_paths=HISTORY_PATHS), claims["register-linearizable"])]
    expected = {}
    for check, verified in checks:
        status = "observed-pass" if verified else "violation-observed"
        if verified and scenario.case == "scheduler":
            status = "incomplete"  # Within-limit is true in every reachable row.
        expected[check["id"]] = {
            "verdict": "Verified" if verified else "Violated",
            "status": status,
        }
    return [check for check, _ in checks], expected


def _case(name, directory, *, native):
    build = CASES[name]
    directory.mkdir()
    models, checks, variants = [], [], []
    for variant in VARIANTS:
        scenario = build(variant)
        if name == "scheduler":
            reference = scheduler_reference(scenario.graph)
        elif name == "queue":
            reference = queue_reference(scenario.graph)
        else:
            reference, paths = document_reference(scenario.graph)
        results = _temporal(scenario, reference, native=native)
        if name == "document":
            results["register-linearizable"] = _register(scenario, reference, paths, directory,
                                                         native=native)
        artifact = f"{variant}.graph.json"
        _write_json(directory / artifact, scenario.graph)
        models.append(dict(id=variant, path=artifact, bounds=scenario.bounds,
                           revision=f"v22-adoption/1:{name}:{variant}",
                           sha256=fingerprint(scenario.graph)))
        model_checks, extended_expected = _extended(scenario, reference)
        checks.extend(model_checks)
        variants.append(dict(variant=variant, policy=scenario.policy, bounds=scenario.bounds,
                             graph=artifact, sha256=models[-1]["sha256"], mode=scenario.graph["mode"],
                             states=len(scenario.graph["rows"]),
                             edges=sum(len(row["actions"]) for row in scenario.graph["rows"]),
                             oracle=reference["details"], checks=results,
                             unified_expected=extended_expected))
    requirements = [
        dict(id=claim.id, kind=claim.kind, statement=claim.statement,
             formula=claim.formula, reference=REFERENCE)
        for claim in scenario.checks
    ]
    _write_json(directory / "campaign.json",
                dict(schema="scout-campaign/1", component=name, models=models,
                     requirements=requirements))
    _write_json(directory / "checks.json", dict(schema="scout-project-checks/1", checks=checks))
    return dict(name=name, manifest="campaign.json", unified_checks="checks.json", variants=variants)


def summarize(report):
    """Keep comparable bounded outcomes without backend-specific witness choices."""
    cases = {}
    for case in report["cases"]:
        cases[case["name"]] = {
            variant["variant"]: {
                "policy": variant["policy"], "sha256": variant["sha256"],
                "states": variant["states"], "edges": variant["edges"],
                "oracle": {key: value for key, value in variant["oracle"].items()
                           if type(value) is int},
                "verdicts": {key: check["expected"] for key, check in variant["checks"].items()},
                "unified_expected": variant["unified_expected"],
            }
            for variant in case["variants"]
        }
    return dict(schema="scout-v22-adoption-summary/1", cases=cases)


def reproduce(output, selected="all", *, native=True):
    output = Path(output)
    output.mkdir(parents=True)
    names = CASES if selected == "all" else [selected]
    report = dict(schema=SCHEMA, mode="native" if native else "portable", fairness="none",
                  limits=dict(model_states=STATE_LIMIT, product_nodes=PRODUCT_LIMIT,
                              temporal_seconds=SECONDS, history_depth=HISTORY_DEPTH,
                              history_paths=HISTORY_PATHS),
                  cases=[_case(name, output / name, native=native) for name in names])
    _write_json(output / "report.json", report)
    _write_json(output / "summary.json", summarize(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for graphs, specs, and evidence")
    parser.add_argument("--case", choices=["all", *CASES], default="all")
    parser.add_argument("--portable", action="store_true",
                        help="use Python temporal checks and reference history enumeration")
    parser.add_argument("--verify-reference", action="store_true",
                        help="compare selected case outcomes with the checked-in reference")
    args = parser.parse_args()
    try:
        report = reproduce(args.output, args.case, native=not args.portable)
        if args.verify_reference:
            path = Path(__file__).with_name("expected-outcomes.json")
            expected = json.loads(path.read_text(encoding="utf-8"))
            if args.case != "all":
                expected["cases"] = {args.case: expected["cases"][args.case]}
            if summarize(report) != expected:
                raise ValueError("local results differ from expected-outcomes.json")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(f"{report['mode']}: {len(report['cases'])} cases matched their reference checks. "
          f"Evidence in {args.output / 'report.json'}")


if __name__ == "__main__":
    main()
