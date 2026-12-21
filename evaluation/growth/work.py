"""Execute one growth-study arm with its own Scout import path and empty root."""

from collections import defaultdict
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import sys


PILOT = Path(__file__).resolve().parents[1] / "v2/pilot/B/solve.py"


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _units(manifest):
    # Bind a single model's graph digest and all its metadata to the entire
    # contract. Sibling models are the only part excluded from this identity.
    return {spec["id"]: _canonical(dict(manifest, models=[spec])) for spec in manifest["models"]}


def _copy_packet(source, folder, spec):
    dest = folder / spec["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source.parent / spec["path"], dest)


def _pilot(script, out):
    argv = sys.argv
    try:
        sys.argv = [str(script), "--out", str(out)]
        with redirect_stdout(io.StringIO()):
            runpy.run_path(str(script), run_name="__main__")
    finally:
        sys.argv = argv
    return json.loads((out / "runs.json").read_bytes())


def _baseline(root, manifests, report, partition):
    script = root / "B/solve.py"
    script.parent.mkdir()
    shutil.copyfile(PILOT, script)
    previous = {}
    logged = 0
    for rev, source in enumerate(manifests, 1):
        manifest = json.loads(source.read_bytes())
        component = manifest["component"]
        units = _units(manifest)
        names = {f"{component}-{model}": model for model in units}
        if partition:
            out = root / "out"
            for spec in manifest["models"]:
                model = spec["id"]
                if previous.get(model) == units[model]:
                    # The pilot reads the retained packet. Also verify that the
                    # new revision actually supplied the graph it claims.
                    packet = json.loads((source.parent / spec["path"]).read_bytes())
                    if hashlib.sha256(_canonical(packet)).hexdigest() != spec["sha256"]:
                        raise ValueError("changed input under an unchanged digest")
                    continue
                folder = root / "inputs" / model
                _copy_packet(source, folder, spec)
                (folder / "campaign.json").write_bytes(units[model])
                if model in previous:
                    item = out / "evidence" / f"{component}-{model}.json"
                    item.rename(out / f"superseded-{rev}-{model}.json")
            previous = units
        else:
            out = root / f"out-{rev}"
            logged = 0
            folder = root / "inputs" / component
            for spec in manifest["models"]:
                _copy_packet(source, folder, spec)
            shutil.copyfile(source, folder / "campaign.json")

        runs = _pilot(script, out)
        if runs[-1]["completed"] < len(units):
            runs = _pilot(script, out)
        if runs[-1]["completed"] != len(units):
            raise ValueError("pilot did not cover this revision")
        submitted = [names[name] for entry in runs[logged:] for name in entry["submitted"]]
        logged = len(runs)
        answers = {}
        for name, model in names.items():
            item = json.loads((out / "evidence" / f"{name}.json").read_bytes())
            answers[model] = item["answers"]
        report(rev, submitted, answers)


def _replay(db, sources, units):
    """Audit both attempts on their original snapshots. Report the primary only."""
    from scout import assurance, project

    groups = defaultdict(list)
    for model in units:
        version, run_id = sources[model]
        groups[version].append((model, run_id))

    answers = {}
    for version, entries in groups.items():
        snapshot = project._Snapshot(project._version_row(db, version))
        frozen = _units(snapshot.manifest)
        with project._mount(db, snapshot, [m for m, _ in entries]) as path:
            for model, run_id in entries:
                run = project.get_run(db, run_id)
                if (run["version"] != version or run["audit"]["models"] != [model]
                        or frozen[model] != units[model]):
                    raise ValueError("checkpoint does not match the requested model")
                assurance._audit_run(path, run, _snapshot=snapshot)
                answers[model] = {cell["requirement"]: cell["result"]
                                  for cell in run["ledger"]["cells"]}
    return answers


def _candidate(root, manifests, report):
    from scout import batch, project

    database = root / "project.db"
    previous, sources = {}, {}
    for rev, source in enumerate(manifests, 1):
        manifest = json.loads(source.read_bytes())
        units = _units(manifest)
        approved = [spec["id"] for spec in manifest["models"]]
        with project.connect(database, create=rev == 1) as db:
            receipt = project.register(db, source, approved)
        changed = [model for model in approved if previous.get(model) != units[model]]
        submitted = []
        if changed:
            name = f"growth-{rev}"
            handoff = batch.start(database, name, models=changed, backend="portable",
                                  seconds=10, max_models=2)
            if handoff["pending"]:
                handoff = batch.resume(database, name)
            if handoff["status"] != "complete" or handoff["version"] != receipt["version"]:
                raise ValueError("incomplete or stale batch")
            for checkpoint in handoff["completed"]:
                model = checkpoint["model"]
                submitted.append(model)
                sources[model] = handoff["version"], checkpoint["run_id"]
        with project.connect(database) as db:
            db.execute("BEGIN")
            answers = _replay(db, sources, units)
        report(rev, submitted, answers)
        previous = units


def run(arm, root, manifests, report):
    """Report (1-based revision, submitted model IDs, raw answers by model and requirement)."""
    if arm == "candidate":
        _candidate(root, manifests, report)
    elif arm in ("original", "partition"):
        _baseline(root, manifests, report, partition=arm == "partition")
    else:
        raise ValueError(f"unknown arm: {arm}")
