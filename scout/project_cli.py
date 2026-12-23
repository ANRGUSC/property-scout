"""CLI for immutable project snapshots, budgeted runs and revision review."""

import json
from pathlib import Path
import sqlite3

from . import campaign, project, project_checks
from .campaign import without_duplicates
from .discovery import inventory


COMMANDS = {
    "stage": "Reconstruct reviewed analyze outputs as a fresh set of campaign inputs",
    "init": "Freeze approved graphs and claims in a new local campaign database",
    "discover": "Inventory selected machines, configurations and observable gaps",
    "expand": "Append a reviewed manifest revision to an existing database",
    "plan": "Rank experiments within a whole-model budget",
    "run": "Check, repeat, audit and retain the next experiments",
    "coverage": "Show current, stale and missing evidence with next steps",
    "review-template": "Prepare pending human review entries with the exact evidence hashes",
    "history": "List retained runs and their evidence digests",
    "regress": "Compare two retained runs and their gate decisions",
    "report": "Render a retained run with all eight gates",
    "export": "Export a retained run as JSON with both ledgers and reviews",
}


def register(sub):
    for name, description in COMMANDS.items():
        cmd = sub.add_parser(name, help=description, description=description)
        if name == "stage":
            cmd.add_argument("recipe", type=Path)
            cmd.add_argument("-o", "--output", type=Path, required=True, help="new directory")
            continue
        if name != "discover":
            cmd.add_argument("database", type=Path)
        if name in ("init", "expand", "discover"):
            cmd.add_argument("manifest", type=Path)
            cmd.add_argument("--model", required=True, action="append", help="repeat for each approval")
        if name == "plan":
            cmd.add_argument("--budget", type=int, required=True, help="number of whole models")
        if name == "run":
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument("--budget", type=int, help="let the planner select this many models")
            choice.add_argument("--model", action="append", help="select an approved model explicitly")
            cmd.add_argument("--backend", choices=("portable", "dual"), default="portable",
                             help="dual compares native primary checks with independent Python checks")
            cmd.add_argument("--reviews", type=Path, help="digest-bound JSON review array")
            cmd.add_argument("--checks", type=Path, help="explicit supplemental checks JSON")
            cmd.add_argument("--seconds", type=int, default=90)
            cmd.add_argument("--product-limit", type=int, default=100000)
        if name in ("run", "regress"):
            cmd.add_argument("--fail-on-review", action="store_true")
        if name == "regress":
            cmd.add_argument("--baseline", required=True, type=int)
        if name in ("regress", "export", "report", "review-template"):
            cmd.add_argument("--run-id", type=int, help="defaults to the latest run")
        cmd.add_argument("-o", "--output", type=Path, required=name=="report")


def _perform(a, db):
    from .planner import prioritize, summarize

    if a.task in ("init", "expand"):
        return project.register(db, a.manifest, a.model)
    if a.task == "history":
        return [dict(run_id=r["run_id"], version=r["version"], created=r["created"],
                     manifest_sha256=r["ledger"]["manifest_sha256"],
                     ledger_sha256=r["audit"]["ledger_sha256"], models=r["audit"]["models"],
                     verdicts=r["audit"]["verdicts"], repeated=r["repeated"],
                     **({"checks": project_checks.summary(r["checks"])} if "checks" in r else {}))
                for r in project.history(db)]
    if a.task in ("export", "regress", "report", "review-template"):
        current = project.get_run(db, a.run_id)
        if a.task == "review-template":
            from .gates import HUMAN

            return [dict(model=c["model"], requirement=c["requirement"], reviewer="",
                         manifest_sha256=current["ledger"]["manifest_sha256"],
                         evidence_sha256=c["evidence_sha256"],
                         requirement_sha256=c["requirement_sha256"],
                         **{key: dict(decision="pending", evidence="") for key in HUMAN})
                    for c in current["ledger"]["cells"]]
        if a.task == "export":
            return current
        if a.task == "report":
            from .campaign_report import render

            return render(current["ledger"], gates=current["gates"], run_id=current["run_id"],
                          supplemental=current.get("checks"))
        return project.regress(project.get_run(db, a.baseline), current)

    revision, manifest = project.version(db)
    if a.task == "coverage":
        return summarize(manifest, project.history(db))
    if a.task == "plan" or a.budget is not None:
        plan = prioritize(manifest, project.history(db), a.budget)
        if a.task == "plan":
            return plan
        selected = plan["selected"]
        if not selected:
            raise ValueError("no pending experiments, inspect coverage or select --model explicitly")
    else:
        selected = a.model
    reviews = (json.loads(a.reviews.read_bytes(), object_pairs_hook=without_duplicates)
               if a.reviews else [])
    checks = None
    if a.checks:
        checks = campaign.read_local(a.checks.parent.resolve(), a.checks.name)
        if not isinstance(checks, dict):
            raise ValueError("expected a supplemental checks JSON object")
    result = project.run(db, selected, reviews=reviews, backend=a.backend, expected_version=revision,
                         seconds=a.seconds, product_limit=a.product_limit, checks=checks)
    response = dict(run_id=result["run_id"], version=result["version"], selected=selected,
                repeated=result["repeated"], audit=result["audit"], repeat_audit=result["repeat_audit"],
                decisions=[{k: row[k] for k in ("model", "requirement", "raw_status", "repeat_status", "status")}
                           for row in result["gates"]],
                review_queue=[dict(model=row["model"], requirement=row["requirement"],
                                   status=row["status"],
                                   gates=[k for k, v in row["gates"].items() if v["status"] != "pass"])
                              for row in result["gates"] if row["status"] != "Verified"])
    if "checks" in result:
        response["checks"] = project_checks.summary(result["checks"])
        response["review_queue"].extend(
            dict(check=row["id"], model=row["model"], status=row["status"],
                 reasons=["human-review-required", *row["reasons"]])
            for row in result["checks"]["results"]
        )
    return response


def dispatch(a, parser):
    try:
        if a.task == "stage":
            from .bridge import stage

            print(json.dumps(stage(a.recipe, a.output), indent=2))
            return
        if a.output and any(path and a.output.resolve() == path.resolve()
                            for path in (getattr(a, field, None)
                                         for field in ("database", "manifest", "reviews", "checks"))):
            raise ValueError("choose separate input and output paths")
        if a.output and hasattr(a, "manifest"):
            from .campaign import guard_outputs

            guard_outputs(a.manifest, [a.output])
        if a.task == "discover":
            data = inventory(a.manifest, a.model)
        else:
            with project.connect(a.database, create=a.task == "init") as db:
                data = _perform(a, db)
        content = data if a.task == "report" else json.dumps(data, ensure_ascii=False, indent=2)
        if a.output:
            a.output.parent.mkdir(exist_ok=True, parents=True)
            a.output.write_text(content + "\n", encoding="utf-8")
        else:
            print(content)
        if getattr(a, "fail_on_review", False) and data["review_queue"]:
            parser.exit(1, f"{a.task}: review required\n")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError,
            AttributeError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, f"{a.task}: {exc}\n")
