"""Run from a fresh environment containing the supplied Property Scout wheel."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
import os
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent.parent
os.environ.setdefault("SR_HOME", str(BASE / "stateright-frontends"))
os.environ.setdefault("SCOUT_ENGINE", str(BASE / "native/stateright-engine"))
os.environ.setdefault("SCOUT_UPSTREAM", str(BASE / "native/stateright-upstream"))
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import sys
sys.dont_write_bytecode = True
from scout import project
from scout.audit import audit

def require(condition, message):
    if not condition:
        raise ValueError(message)

def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)

def read(path):
    return json.loads(path.read_bytes())

def review(path, machine, run, model, requirements):
    require(run["version"] == 1 and run["repeated"], "run changed between passes")
    for key, summary in (("ledger", "audit"), ("repeat", "repeat_audit")):
        ledger = run[key]
        require(audit(path, ledger, [model]) == run[summary], "audit mismatch")
        require(Counter(c["requirement"] for c in ledger["cells"]) == Counter(requirements),
                "wrong requirements")
        for c in ledger["cells"]:
            require(c["machine"] == machine and c["model"] == model, "wrong case")
            require(c["backend"] in ("stateright", "stateright-tl") and
                    c["cross_check"]["backend"] == "portable", "missing dual evidence")
            require(c["status"] == c["cross_check"]["status"], "cross-check mismatch")
    return [{k: c[k] for k in ("machine", "model", "requirement", "status")}
            for c in run["ledger"]["cells"]]

def main():
    start = monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pause", action="store_true", help="stop after two cases total")
    modes.add_argument("--resume", action="store_true", help="complete pending work")
    modes.add_argument("--audit-only", action="store_true", help="replay stored evidence only")
    parser.add_argument("--inputs", type=Path, default=ROOT.parent / "inputs")
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    require(version("property-scout") == "2.0.0rc1", "wheel version mismatch")
    out = args.out.resolve()
    evidence = out / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(evidence)
    paths = sorted(args.inputs.resolve().glob("*/campaign.json"))
    require(len(paths) == 4, "expected four manifests")
    rows, pending, submitted, previous = [], [], [], []
    for path in paths:
        manifest = read(path)
        machine = manifest["component"]
        models = [m["id"] for m in manifest["models"]]
        claims = [r["id"] for r in manifest["requirements"]]
        require(path.parent.name == machine and len(models) == 5 and len(claims) == 3,
                "unexpected campaign")
        file = evidence / (machine + ".db")
        if not file.exists() and args.audit_only:
            raise ValueError("missing database")
        if not file.exists():
            with project.connect(file, create=True) as db:
                project.register(db, path, models)
        with project.connect(file) as db:
            require(project.version(db) == (1, manifest), "manifest changed")
            completed = {}
            for run in project.history(db):
                model, = run["audit"]["models"]
                require(model in models and model not in completed, "duplicate or invalid case")
                completed[model] = run
        for model in models:
            name = machine + "-" + model
            marker = evidence / (name + ".submitted")
            if model in completed:
                require(marker.exists(), "missing submission marker")
                previous.append(name)
                run = completed[model]
            elif args.audit_only or (args.pause and len(rows) >= 6):
                pending.append(name)
                continue
            else:
                # A failed or interrupted submission requires manual investigation.
                # The marker prevents automatic retry beyond the two-pass budget.
                marker.touch(exist_ok=False)
                with project.connect(file) as db:
                    project.run(db, [model], backend="dual", reviews=[], expected_version=1,
                                seconds=90, product_limit=100000)
                with project.connect(file) as db:
                    run = project.get_run(db)
                submitted.append(name)
            decisions = review(path, machine, run, model, claims)
            packet = evidence / (name + ".json")
            if args.audit_only:
                require(read(packet) == run, "export differs from retained run")
            else:
                write_json(packet, run)
            rows.extend(decisions)
    require(len(rows) + 3 * len(pending) == 60, "incorrect scope")
    require(len(list(evidence.glob("*.submitted"))) == len(rows) // 3,
            "uncommitted submission")
    if args.pause:
        require(len(rows) == 6, "expected two cases")
    if args.resume:
        require(len(rows) == 60, "expected complete campaign")
    target = out / ("partial.json" if pending else "results.json")
    if args.audit_only:
        require(read(target) == rows, "results mismatch")
    else:
        write_json(target, rows)
    summary = dict(previous=previous, submitted=submitted, pending=pending,
                   completed=len(rows)//3, passes=len(rows)//3*2, resubmissions=0,
                   raw_decisions=len(rows), counts=Counter(r["status"] for r in rows),
                   seconds=round(monotonic()-start, 3))
    if not args.audit_only:
        with (out / "sessions.jsonl").open("a") as log:
            print(json.dumps(summary), file=log)
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
