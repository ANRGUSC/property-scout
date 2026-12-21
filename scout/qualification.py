"""Qualify bounded pairs against a pinned charter without changing reviews."""
from collections import defaultdict
import json
from pathlib import Path
import sqlite3

from . import assurance, campaign, charter, project
from .adapters import fingerprint

COMMANDS = {"qualify": "Recheck every scoped claim with matched controls and human decisions"}


def assess(db, inventory, receipts, *, charter_sha256):
    """Read one SQLite snapshot. Never fall back to an earlier successful run."""
    campaign.validate_digest(charter_sha256)
    if fingerprint(inventory) != charter_sha256:
        raise ValueError("charter changed since review")
    if not db.in_transaction:
        db.execute("BEGIN")
    version, manifest = project.version(db)
    report = charter.compare(manifest, project.history(db), inventory)
    groups = defaultdict(lambda: {"Verified": [], "Violated": []})
    blockers, pairs = [], []
    root = Path(receipts).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("expected a directory of history receipts")

    def receipt(model):
        name = model + ".json"
        if not (root / name).exists():
            return None
        return campaign.read_local(root, name)

    for row in report["cells"]:
        key = tuple(row[k] for k in ("machine", "representation", "requirement"))
        groups[key][row["expected"]].append(row)
        if not row["satisfied"]:
            blockers.append(dict(target=list(charter._coordinates(row)), reasons=row["reasons"]))
        if row.get("labels_from_charter"):
            blockers.append(dict(target=list(charter._coordinates(row)), reasons=["unbound-labels"]))

    for key, sides in groups.items():
        if not sides["Verified"] or not sides["Violated"]:
            blockers.append(dict(group=list(key), reasons=["missing-counterpart"]))
            continue
        for baseline in sides["Verified"]:
            for control in sides["Violated"]:
                if any(r["state"] != "current" for r in (baseline, control)):
                    continue  # Recorded as a target blocker above.
                pair = dict(model=baseline["model"], control=control["model"], requirement=key[2])
                if any(project.get_run(db, r["run_id"])["version"] != version
                       for r in (baseline, control)):
                    blockers.append(dict(pair=pair, reasons=["superseded-run"]))
                    continue
                check = assurance.assess(
                    db, baseline["run_id"], pair["model"], key[2], pair["control"],
                    control_run_id=control["run_id"], fidelity=receipt(pair["model"]),
                    control_fidelity=receipt(pair["control"]))
                if check["status"] != "pass":
                    blockers.append(dict(pair=pair, reasons=["mechanical-" + check["status"]]))
                pairs.append(check)
    return dict(schema="scout-qualification/1", version=version,
                status="qualified" if pairs and not blockers else "review",
                inventory=report, pairs=pairs, blockers=blockers,
                scope="Only the pinned in-scope pairs at this snapshot and recorded bounds. "
                      "Review identities and input provenance require external confirmation.")


def register(sub):
    cmd = sub.add_parser("qualify", help=COMMANDS["qualify"])
    cmd.add_argument("database", type=Path)
    cmd.add_argument("charter", type=Path)
    cmd.add_argument("--charter-sha256", required=True, help="reviewed canonical charter digest")
    cmd.add_argument("--receipts", required=True, type=Path, help="directory of MODEL.json histories")
    cmd.add_argument("-o", "--output", type=Path, help="new JSON report")


def dispatch(a, parser):
    try:
        path = a.charter.resolve()
        inventory = campaign.read_local(path.parent, path.name)
        with project.connect(a.database) as db:
            result = assess(db, inventory, a.receipts, charter_sha256=a.charter_sha256)
        body = json.dumps(result, indent=2, allow_nan=False)
        if a.output:
            charter._guard_output(a.output, a.database, path)
            a.output.parent.mkdir(exist_ok=True, parents=True)
            with a.output.open("x", encoding="utf-8") as f:
                print(body, file=f)
        else:
            print(body)
        if result["status"] != "qualified":
            parser.exit(1, "qualify: review required\n")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError,
            AttributeError, RecursionError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, f"qualify: {exc}\n")
