"""One-command end-to-end rehearsal using the two OrderedDict policies."""

import argparse
import json
from pathlib import Path

from scout import batch, campaign_report, charter, maintenance, project, qualification
from scout.adapters import fingerprint
from scout.fidelity import verify
from scout.qualification_report import render
from . import build, fidelity, oracle, replay


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def inventory():
    targets = []
    for name in ("lru", "fifo"):
        for req in build.REQUIREMENTS:
            if req["id"] in ("eviction", "membership"):
                row = dict(machine="cache", representation="OrderedDict", configuration=name,
                           requirement=req["id"], requirement_sha256=fingerprint(req),
                           model=name, in_scope=True)
                if name == "fifo":
                    row.update(expected="Violated", reason="A hit leaves insertion order unchanged.")
                targets.append(row)
    return dict(schema="scout-charter/1", component="OrderedDict cache",
                reference="models/README.md#cache-contract", targets=targets)


def run(root, backend):
    root.mkdir(parents=True, exist_ok=False)
    scope = inventory()
    pin = fingerprint(scope)
    save(root / "charter.json", scope)
    (root / "charter.sha256").write_text(pin + "\n", encoding="utf-8")
    models = root / "models"
    build.write(models)
    manifest = json.loads((models / "campaign.json").read_bytes())
    for spec in manifest["models"]:
        spec.update(machine="cache", representation="OrderedDict", configuration=spec["id"])
    save(models / "campaign.json", manifest)
    first = dict(manifest, models=manifest["models"][:1])
    save(models / "first.json", first)
    original = root / "original.db"
    with project.connect(original, create=True) as db:
        project.register(db, models / "first.json", ["lru"])
        before = charter.compare(first, project.history(db), scope)
        save(root / "gaps.json", before)
        project.register(db, models / "campaign.json", ["lru", "fifo"])

    paused = batch.start(original, "cache", models=["lru", "fifo"], max_models=1, backend=backend)
    save(root / "handoff.json", paused)
    snapshot = root / "snapshot.db"
    backup = maintenance.backup(original, snapshot)
    database = root / "resumed.db"
    maintenance.restore(snapshot, database, sha256=backup["sha256"])
    final = batch.resume(database, "cache")
    save(root / "complete.json", final)
    if (paused["pending"] != ["fifo"] or final["status"] != "complete"
            or final["completed"][:1] != paused["completed"]):
        raise RuntimeError("checkpoint did not survive restoration")
    health = maintenance.doctor(database, require_native=backend == "dual")
    save(root / "doctor.json", health)
    if health["database"]["runs"] != 2:
        raise RuntimeError("wrong number of recorded runs")
    receipts = root / "receipts"
    receipts.mkdir()
    prefixes = {}
    for name in ("lru", "fifo"):
        receipt = fidelity.cache(name == "lru")
        prefixes[name] = oracle.verify(receipt, name == "lru")
        save(receipts / f"{name}.json", receipt)
    bad = verify(fidelity.incomplete())
    if bad["status"] != "fail":
        raise RuntimeError("incomplete key went undetected")
    save(root / "incomplete-key.json", bad)
    with project.connect(database) as db:
        report = qualification.assess(db, scope, receipts, charter_sha256=pin)
        save(root / "qualification.json", report)
        (root / "index.html").write_text(render(report), encoding="utf-8")
        ledgers = []
        for completed in final["completed"]:
            record = project.get_run(db, completed["run_id"])
            ledgers.append(record["ledger"])
            html = campaign_report.render(record["ledger"], gates=record["gates"],
                                          run_id=record["run_id"])
            (root / (completed["model"] + ".html")).write_text(html, encoding="utf-8")
        reproduced = replay.run({"cells": [c for ledger in ledgers for c in ledger["cells"]]})
    checks = {p["requirement"]: p["status"] for p in report["pairs"]}
    expected = "pass" if backend == "dual" else "unknown"
    if (any(p["shared_history"]["status"] != "pass" for p in report["pairs"])
            or checks != {"membership": expected, "eviction": expected}
            or any(p["flip"] != "pass" for p in report["pairs"])
            or report["status"] != "review" or report["inventory"]["coverage"]["satisfied"]):
        raise RuntimeError("unexpected evidence or unreviewed promotion")
    result = dict(backend=backend, resumed_without_repetition=True, qualification=report["status"],
                  independently_checked_prefixes=prefixes,
                  mechanical=checks, replay=reproduced, coverage=report["inventory"]["coverage"],
                  pending="Independent fidelity, control and assumption review required.")
    save(root / "summary.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--backend", choices=["dual", "portable"], default="portable")
    options = parser.parse_args()
    print(json.dumps(run(options.directory, options.backend), indent=2))
