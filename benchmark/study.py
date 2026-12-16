"""Offline evidence audit and blinded, document-only classification task."""
import argparse
import hashlib
import json
import platform
import re
import resource
import statistics
import time
from collections import Counter
from pathlib import Path

from .calibration import archive, controls
from .corpus import DOMAINS, ROOT, load, require

BUDGET = {"max_input_tokens": 8192, "max_output_tokens": 2048, "max_seconds": 300}
OUT = ROOT / "results.json"


def summarize(rows):
    detailed = [r for r in rows if r["domain"]]
    domains = Counter(r["domain"] for r in detailed)
    return {"records": len(rows), "cwe_present": sum(bool(r["cwe"]) for r in rows),
            "detailed": len(detailed), "domain": dict(domains),
            "test_paths": sum(bool(r["test"]) for r in detailed),
            "named_tests": sum(bool(r["symbol"]) for r in detailed),
            "finite_candidates": domains["F"] + domains["H"],
            "finite_with_test": sum(r["domain"] in ("F", "H") and bool(r["test"]) for r in detailed),
            "additional_semantics": len(detailed)-domains["F"]-domains["H"]}


def packet(rows):
    def key(r):
        return hashlib.sha256(("doc-1:" + r["id"]).encode()).hexdigest()[:16]
    return {key(r): r["obligation"] for r in sorted(rows, key=key)
            if r["split"] == "eval" and r["domain"]}


def labels(rows):
    codes = {r["obligation"]: r["domain"] for r in rows if r["domain"]}
    require(all(codes[r["obligation"]] == r["domain"] for r in rows if r["domain"]), "conflict")
    return {key: codes[phrase] for key, phrase in packet(rows).items()}


def score(rows, predictions):
    truth = labels(rows)
    require(truth and truth.keys() == predictions.keys(), "missing or extra cases")
    positions = []
    for key, domain in truth.items():
        order = predictions[key]
        require(type(order) is list and len(order) == 3 and len(set(order)) == 3
                and set(order) <= DOMAINS.keys(), "three distinct labels required")
        positions.append(order.index(domain)+1 if domain in order else 0)
    return {"n": len(positions), "top1": positions.count(1),
            "top3": len(positions)-positions.count(0),
            "mrr3": round(sum(1/p for p in positions if p)/len(positions), 4)}


def submission(rows, entry):
    for field in ("model", "runner", "prompt_sha256"):
        require(isinstance(entry.get(field), str) and entry[field].strip(), "identity")
    require(re.fullmatch("[0-9a-f]{64}", entry["prompt_sha256"]), "prompt hash")
    for field, cap in BUDGET.items():
        value = entry[field.removeprefix("max_")]
        require(type(value) in (int, float) and 0 < value <= cap, "invalid cost or budget exceeded")
    return score(rows, entry["predictions"])


def documentary(rows):
    dev = [r for r in rows if r["split"] == "dev" and r["domain"]]
    freq = Counter(r["domain"] for r in dev)
    def words(s):
        return set(re.findall("[a-z]+", s.lower()))
    guesses, prior = {}, {}
    for key, text in packet(rows).items():
        bag = words(text)
        highest = Counter()
        for r in dev:
            other = words(r["obligation"])
            d = r["domain"]
            highest[d] = max(highest[d], len(bag & other) / len(bag | other))
        prior[key] = sorted(DOMAINS, key=lambda d: (-freq[d], d))[:3]
        guesses[key] = sorted(DOMAINS, key=lambda d: (-highest[d], -freq[d], d))[:3]
    return {"frequency": score(rows, prior), "token_overlap": score(rows, guesses)}


def study():
    rows = load()
    groups = {"all": summarize(rows)}
    for group in ("dev", "eval", "django", "curl", "mozilla", "jenkins"):
        groups[group] = summarize([r for r in rows if group in (r["split"], r["project"])])
    return {"groups": groups, "document_ranking": documentary(rows),
            "print_controls": controls(), "archived_agents": archive(),
            "historical": {"observation_bindings": 0, "validated_models": 0,
                           "validated_formulas": 0, "generation_recall": None,
                           "ranking_recall": None, "false_alarm_rate": None,
                           "kernel_checked": 0, "llm_comparisons": 0}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--packet", action="store_true")
    mode.add_argument("--score", type=Path)
    mode.add_argument("--profile", action="store_true")
    args = ap.parse_args()
    if args.packet:
        print(json.dumps(dict(domains=DOMAINS, limits=BUDGET, phrases=packet(load())), indent=2))
    elif args.score:
        print(json.dumps(submission(load(), json.loads(args.score.read_text())), indent=2))
    elif args.profile:
        runs = []
        for _ in range(31):
            t = time.perf_counter()
            study()
            runs.append((time.perf_counter()-t)*1000)
        print(json.dumps(dict(n=31, median_ms=round(statistics.median(runs), 3),
                              p95_ms=round(sorted(runs)[29], 3),
                              max_rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                              environment=platform.system()+" "+platform.machine(),
                              python=platform.python_version()), indent=2))
    else:
        s = json.dumps(study(), sort_keys=True, indent=2)+"\n"
        if args.check:
            require(s == OUT.read_text(), "results changed")
            from .dashboard import render
            require(render() == (ROOT/"dashboard.html").read_text(), "dashboard changed")
        elif args.write:
            OUT.write_text(s)
            from .dashboard import render
            (ROOT/"dashboard.html").write_text(render())
        else:
            print(s, end="")


if __name__ == "__main__":
    main()
