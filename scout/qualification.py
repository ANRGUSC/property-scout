"""Qualify bounded pairs against a pinned charter without changing reviews."""
from collections import defaultdict
import json
from pathlib import Path
import sqlite3

from . import assurance, campaign, charter, project
from .adapters import fingerprint

COMMANDS = {"qualify": "Recheck every scoped claim with matched controls and human decisions"}


def _reviews(items):
    if not isinstance(items, list):
        raise ValueError("expected an array of pair reviews")
    result = {}
    for item in items:
        campaign.obj(item, ("pair_sha256", "reviewer", "decision", "evidence"))
        digest = item["pair_sha256"]
        campaign.validate_digest(digest)
        if digest in result or item["decision"] not in ("accept", "reject"):
            raise ValueError("duplicate review or invalid pair decision")
        campaign.string(item["reviewer"])
        campaign.string(item["evidence"])
        result[digest] = item
    return result


def assess(db, inventory, receipts, *, charter_sha256, reviews=None):
    """Read one SQLite snapshot. Never fall back to an earlier successful run."""
    from .paired_history import check as compare_histories
    decisions = _reviews([] if reviews is None else reviews)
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
        if any(len(rows) != 1 for rows in sides.values()):
            blockers.append(dict(group=list(key), reasons=["ambiguous-counterpart"]))
            continue
        baseline, control = sides["Verified"][0], sides["Violated"][0]
        if any(r["state"] != "current" for r in (baseline, control)):
            continue  # Recorded as a target blocker above.
        pair = dict(model=baseline["model"], control=control["model"], requirement=key[2])
        runs = [project.get_run(db, r["run_id"]) for r in (baseline, control)]
        if any(r["version"] != version for r in runs):
            blockers.append(dict(pair=pair, reasons=["superseded-run"]))
            continue
        left, right = receipt(pair["model"]), receipt(pair["control"])
        check = assurance.assess(db, baseline["run_id"], pair["model"], key[2], pair["control"],
                                 control_run_id=control["run_id"], fidelity=left, control_fidelity=right)
        check["shared_history"] = compare_histories(check, left, right)
        if check["shared_history"]["status"] != "pass":
            blockers.append(dict(pair=pair, reasons=["missing-shared-witness"]))
        if check["status"] != "pass":
            blockers.append(dict(pair=pair, reasons=["mechanical-" + check["status"]]))

        # An independent decision must cover these exact histories, both
        # reviewed runs, the full inventory, and the new witness comparison.
        digest = fingerprint(dict(charter_sha256=charter_sha256, check=check,
                                  runs=[fingerprint(r) for r in runs]))
        check["pair_sha256"] = digest
        note = decisions.pop(digest, None)
        original = {r["reviewer"].strip().casefold() for run in runs for r in run["reviews"]}
        if note is None:
            blockers.append(dict(pair=pair, reasons=["pair-review-missing"]))
        elif note["decision"] != "accept":
            blockers.append(dict(pair=pair, reasons=["pair-review-rejected"]))
        elif note["reviewer"].strip().casefold() in original:
            blockers.append(dict(pair=pair, reasons=["independent-review-required"]))
        check["pair_review"] = note
        pairs.append(check)
    if decisions:
        blockers.append(dict(group=["pair reviews"], reasons=["stale-or-unmatched-review"]))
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
    cmd.add_argument("--pair-reviews", type=Path, help="independent decisions on paired evidence")
    cmd.add_argument("--html", type=Path, help="new standalone HTML report")
    cmd.add_argument("-o", "--output", type=Path, help="new JSON report")


def dispatch(a, parser):
    try:
        path = a.charter.resolve()
        inventory = campaign.read_local(path.parent, path.name)
        reviews = []
        if a.pair_reviews:
            source = a.pair_reviews.resolve()
            reviews = campaign.read_local(source.parent, source.name)
            _reviews(reviews)
        with project.connect(a.database) as db:
            result = assess(db, inventory, a.receipts, charter_sha256=a.charter_sha256, reviews=reviews)
        body = json.dumps(result, indent=2, allow_nan=False)
        for output in (a.output, a.html):
            if output:
                charter._guard_output(output, a.database, path)
                if output.exists():
                    raise ValueError("choose new report filenames")
        if a.html and a.output and a.html.resolve() == a.output.resolve():
            raise ValueError("choose distinct JSON and HTML files")
        if a.html:
            from .qualification_report import render
            html = render(result)
            a.html.parent.mkdir(exist_ok=True, parents=True)
            with a.html.open("x", encoding="utf-8") as f:
                print(html, file=f)
        if a.output:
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
