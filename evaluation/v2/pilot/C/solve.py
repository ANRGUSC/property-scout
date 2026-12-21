"""Bounded classroom campaign. Run with Python from the installed 2.0 RC.
Default: run a first process and a second process, or audit an existing run.
Explicit modes: pause, resume, replay. Relative defaults follow this file.
Set SR_HOME, SCOUT_ENGINE and SCOUT_UPSTREAM for other installations.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from scout import audit, batch, project

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "pilotC"
sys.dont_write_bytecode = True
os.environ.setdefault("SR_HOME", str(ROOT / "stateright-frontends"))
for var, exe in (("SCOUT_ENGINE", "stateright-engine"), ("SCOUT_UPSTREAM", "stateright-upstream")):
    os.environ.setdefault(var, shutil.which(exe) or str(ROOT / "native" / exe))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def write(dest, content):
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(content, indent=2) + "\n", encoding="utf8")
    tmp.replace(dest)


def check(output, campaigns):
    rows, count = [], Counter()
    replayed = Counter()
    for manifest, dbpath, models in campaigns:
        data = json.loads(manifest.read_bytes())
        component = data["component"]
        handoff = batch.handoff(dbpath, NAME)
        require(handoff["status"] == "complete" and handoff["backend"] == "dual"
                and handoff["selected"] == models and not handoff["stale"], "unfinished batch")
        with project.connect(dbpath) as db:
            require(project.version(db)[1] == data, "manifest changed")
            runs = list(project.history(db))
        require(len(runs) == len(handoff["completed"]), "uncheckpointed run")
        for mark, run in zip(handoff["completed"], runs, strict=True):
            model = mark["model"]
            count[component, model] += 1
            require(mark["run_id"] == run["run_id"] and run["repeated"], "repeat mismatch")
            for field, report in [("ledger", "audit"), ("repeat", "repeat_audit")]:
                ledger = run[field]
                result = audit.audit(manifest, ledger, [model])
                require(result == run[report], "audit mismatch")
                for key in ("violations_replayed", "cross_check_violations_replayed",
                            "coverage_violations_replayed"):
                    replayed[key] += result[key]
                for cell in ledger["cells"]:
                    require(cell["cross_check"]["status"] == cell["status"], "backend mismatch")
                    require(cell["model"] == model and cell["machine"] == component, "wrong cell")
                    if field == "ledger":
                        rows.append({k: cell[k] for k in ("machine", "model", "requirement", "status")})
    expected = {(p.parent.name, model, req["id"]) for p, _, models in campaigns
                for model in models for req in json.loads(p.read_bytes())["requirements"]}
    require(len(rows) == len(expected) == 60 and expected == {
        (r["machine"], r["model"], r["requirement"]) for r in rows}, "missing or duplicate result")
    require(len(count) == 20 and max(count.values()) == 1, "resubmission")
    report = dict(version=version("property-scout"), configurations=len(count),
                  submissions=count.total(), unnecessary_resubmissions=count.total()-len(count),
                  passes=2*count.total(), raw_verdicts=Counter(r["status"] for r in rows),
                  replayed_both_passes=replayed)
    return rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="auto", choices=["auto", "pause", "resume", "replay"])
    parser.add_argument("--inputs", type=Path, default=HERE.parent/"inputs")
    parser.add_argument("--output", type=Path, default=HERE)
    a = parser.parse_args()
    require(version("property-scout") == "2.0.0rc1", "expected 2.0.0rc1")
    ev = a.output / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    pause = ev / "pause.json"
    results = a.output / "results.json"
    campaigns = [(p, ev / (p.parent.name+".db"), [s["id"] for s in json.loads(p.read_bytes())["models"]])
                 for p in sorted(a.inputs.glob("*/campaign.json"))]
    require(len(campaigns) == 4 and all(len(c[2]) == 5 for c in campaigns), "expected four campaigns")
    if a.mode == "auto":
        start = time.monotonic()
        modes = ["replay"] if results.exists() else (["resume"] if pause.exists() else ["pause", "resume"])
        for mode in modes:
            subprocess.run([sys.executable, "-B", __file__, mode, "--inputs", a.inputs, "--output", a.output],
                           check=True)
        print(f"Elapsed {time.monotonic()-start:.3f}s", flush=True)
        return
    if a.mode == "pause":
        require(not pause.exists() and not results.exists() and not any(c[1].exists() for c in campaigns),
                "use a fresh output directory")
        for index, (manifest, dbpath, models) in enumerate(campaigns):
            with project.connect(dbpath, create=True) as db:
                project.register(db, manifest, models)
            batch.start(dbpath, NAME, models=models, backend="dual", seconds=10, plan_only=True)
        handoff = batch.resume(campaigns[0][1], NAME, max_models=2)
        require(handoff["status"] == "paused" and len(handoff["completed"]) == 2, "pause failed")
        write(pause, dict(pid=os.getpid(), timestamp=time.time(), handoff=handoff))
        print("Paused after two committed configurations", os.getpid(), flush=True)
        return
    before = json.loads(pause.read_bytes())
    pinned = before["handoff"]["completed"]
    require(len(pinned) == 2, "wrong number of initial checkpoints")
    if a.mode == "resume":
        for manifest, dbpath, models in campaigns:
            handoff = batch.handoff(dbpath, NAME)
            if dbpath == campaigns[0][1]:
                require(handoff["completed"][:2] == pinned, "lost checkpoint")
            if handoff["pending"]:
                handoff = batch.resume(dbpath, NAME)
            write(ev / (dbpath.stem + "-handoff.json"), handoff)
        write(ev / "restart.json", dict(pid=os.getpid(), earlier_pid=before["pid"], timestamp=time.time()))
    require(batch.handoff(campaigns[0][1], NAME)["completed"][:2] == pinned, "checkpoint changed")
    rows, summary = check(a.output, campaigns)
    if a.mode == "resume":
        write(ev / "summary.json", summary)
        write(results, rows)
    else:
        require(rows == json.loads(results.read_bytes()), "results changed")
        require(summary == json.loads((ev/"summary.json").read_bytes()), "summary changed")
    print(a.mode, json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
