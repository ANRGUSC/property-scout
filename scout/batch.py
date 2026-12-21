"""Persistent whole-model batches for approved local campaign snapshots."""

from functools import lru_cache
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
import time

from . import campaign, gates, planner, project
from .adapters import fingerprint


COMMANDS = {
    "batch": "Freeze a named plan and checkpoint each approved model",
    "resume": "Continue an existing plan from its first uncommitted model",
    "handoff": "Inspect a stored plan, exact run IDs and pending reviews",
}


def _install(db):
    # Additive tables for both existing and new projects. executescript would
    # implicitly end the writer transaction between planning and insertion.
    db.execute("""CREATE TABLE IF NOT EXISTS scout_batches(
        name TEXT PRIMARY KEY, version INTEGER NOT NULL REFERENCES versions(id),
        digest TEXT NOT NULL, plan TEXT NOT NULL,
        completed INTEGER NOT NULL DEFAULT 0 CHECK(completed >= 0))""")
    db.execute("""CREATE TABLE IF NOT EXISTS scout_checkpoints(
        name TEXT NOT NULL REFERENCES scout_batches(name),
        ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
        run_id INTEGER NOT NULL UNIQUE REFERENCES runs(id),
        digest TEXT NOT NULL, PRIMARY KEY(name, ordinal))""")


def _identities(manifest, backend):
    portable = campaign.portable_identity()
    kinds = {r.get("kind", "ltl") for r in manifest["requirements"]}
    engines = {k: portable if backend == "portable" else campaign.engine_identity(k)
               for k in sorted(kinds)}
    return dict(engines=engines, portable_sha256=portable)


def _positive(**options):
    for key, value in options.items():
        if value is not None and (type(value) is not int or value <= 0):
            raise ValueError(f"{key} must be a positive integer")


def _selection(approved, selected):
    if not selected or len(selected) != len(set(selected)) or any(k not in approved for k in selected):
        raise ValueError("select unique approved models or inspect coverage for pending work")


def _exists(db):
    tables = db.execute("""SELECT name FROM sqlite_master WHERE type='table'
                           AND name IN ('scout_batches','scout_checkpoints')""").fetchall()
    if len(tables) == 1:
        raise ValueError("incomplete batch schema")
    return bool(tables)


def _load(db, name, snapshot_for=project._Snapshot):
    row = _exists(db) and db.execute(
        "SELECT version,digest,plan,completed FROM scout_batches WHERE name=?", (name,)).fetchone()
    if not row:
        raise ValueError("unknown batch name")
    version, digest, data, completed = row
    plan = project._decode(digest, data)
    snapshot = snapshot_for(project._version_row(db, version))
    if (plan["schema"] != "scout-batch/1" or plan["name"] != name
            or plan["version"] != version or plan["manifest_sha256"] != snapshot.digest
            or not 0 <= completed <= len(plan["selected"])):
        raise ValueError("invalid batch plan or cursor")
    _selection(snapshot.models, plan["selected"])
    gates._reviews(plan["reviews"])
    return plan, snapshot, completed, digest


def _check_run(plan, manifest, ordinal, run):
    model = plan["selected"][ordinal]
    if run["version"] != plan["version"] or run["reviews"] != plan["reviews"]:
        raise ValueError("checkpoint has different version or reviews")
    expected = {(model, r["id"]) for r in manifest["requirements"]}
    for rows in (run["gates"], run["ledger"]["cells"], run["repeat"]["cells"]):
        if len(rows) != len(expected) or {(c["model"], c["requirement"]) for c in rows} != expected:
            raise ValueError("checkpoint must cover exactly one model and all requirements")
    for ledger in (run["ledger"], run["repeat"]):
        if (ledger["manifest_sha256"] != plan["manifest_sha256"]
                or ledger["engines"] != plan["engines"]
                or ledger["limits"] != dict(seconds_per_model_query_kind=plan["seconds"],
                                            product_nodes=plan["product_limit"])):
            raise ValueError("checkpoint differs from frozen model, limits or checker")
        if plan["backend"] == "dual" and any(
                c["cross_check"]["engine_sha256"] != plan["portable_sha256"]
                for c in ledger["cells"]):
            raise ValueError("checkpoint portable checker differs from frozen plan")


def _report(db, name, snapshot_for=project._Snapshot):
    plan, snapshot, count, plan_digest = _load(db, name, snapshot_for)
    manifest = snapshot.manifest
    completed, queue = [], []
    # Stream one row at a time. A dangling checkpoint must remain visible.
    for index, run_id, digest, version, run_digest, payload in db.execute(
            """SELECT c.ordinal,c.run_id,c.digest,r.version,r.digest,r.payload
               FROM scout_checkpoints AS c LEFT JOIN runs AS r ON r.id=c.run_id
               WHERE c.name=? ORDER BY c.ordinal""", (name,)):
        if index != len(completed) or index >= count:
            raise ValueError("invalid batch checkpoint order")
        if payload is None:
            raise ValueError("no such run")
        run = dict(project._decode(run_digest, payload), version=version)
        if run_digest != digest:
            raise ValueError("checkpoint run digest mismatch")
        _check_run(plan, manifest, index, run)
        decisions = []
        for row in run["gates"]:
            decision = {k: row[k] for k in ("requirement", "raw_status", "repeat_status", "status")}
            decisions.append(decision)
            if row["status"] != "Verified":
                queue.append(dict(run_id=run_id, model=row["model"], **decision,
                                  gates=[k for k, v in row["gates"].items() if v["status"] != "pass"]))
        completed.append(dict(model=plan["selected"][index], run_id=run_id, run_sha256=digest,
                              repeated=run["repeated"], decisions=decisions))
    if len(completed) != count:
        raise ValueError("missing batch checkpoint")
    pending = plan["selected"][count:]
    latest = project._version_row(db)
    if latest != snapshot.row:
        project._decode(*latest[1:])
    current = latest[0]
    return dict({k: v for k, v in plan.items() if k not in ("schema", "reviews")},
                schema="scout-handoff/1", plan_sha256=plan_digest,
                reviews_sha256=fingerprint(plan["reviews"]), current_version=current,
                stale=current != plan["version"], completed=completed, pending=pending,
                progress=dict(completed=count, total=len(plan["selected"]), reviews=len(queue)),
                next_model=pending[0] if pending else None, review_queue=queue,
                status="complete" if not pending else "stale" if current != plan["version"] else "paused",
                scope="Checkpoint completion records execution only. Verdicts concern supplied graphs only.")


def validate(db):
    """Check all retained batch references offline, including old versions."""
    if _exists(db):
        snapshot_for = lru_cache(maxsize=1)(project._Snapshot)
        for name, in db.execute("SELECT name FROM scout_batches"):
            _report(db, name, snapshot_for)


def handoff(database, name=None):
    with project.connect(database) as db:
        db.execute("BEGIN")
        if name is not None:
            return _report(db, name)
        batches = []
        if _exists(db):
            snapshot_for = lru_cache(maxsize=1)(project._Snapshot)
            for key, in db.execute("SELECT name FROM scout_batches ORDER BY name"):
                report = _report(db, key, snapshot_for)
                batches.append({k: report[k] for k in ("name", "version", "plan_sha256", "stale",
                                                       "status", "progress", "next_model")})
        return dict(schema="scout-batches/1", batches=batches)


def _step(database, name, deadline, snapshot_for=project._Snapshot):
    # Select, execute and checkpoint under the same lock. A crash rolls back
    # BOTH rows or preserves BOTH even when the caller missed the response.
    with project.connect(database) as db:
        db.execute("BEGIN IMMEDIATE")
        plan, snapshot, index, _ = _load(db, name, snapshot_for)
        manifest = snapshot.manifest
        if index == len(plan["selected"]):
            return "complete"
        if project._version_row(db) != snapshot.row:
            raise ValueError("stale batch after expansion, freeze a new plan")
        identities = _identities(manifest, plan["backend"])
        if any(plan[key] != value for key, value in identities.items()):
            raise ValueError("checker changed, restore it or freeze a new plan")
        if deadline is not None and time.monotonic() >= deadline:
            return "deadline"
        run = project.run(db, [plan["selected"][index]], expected_version=plan["version"],
                          _snapshot=snapshot,
                          **{key: plan[key] for key in ("reviews", "backend", "seconds", "product_limit")})
        _check_run(plan, manifest, index, run)
        digest = db.execute("SELECT digest FROM runs WHERE id=?", (run["run_id"],)).fetchone()[0]
        db.execute("INSERT INTO scout_checkpoints VALUES(?,?,?,?)",
                   (name, index, run["run_id"], digest))
        db.execute("UPDATE scout_batches SET completed=completed+1 WHERE name=?", (name,))


def _drive(database, name, max_models, deadline):
    # Bound reuse to one invocation and the exact (version, digest, JSON)
    # re-read under each writer lock. Never memoize the cursor or evidence.
    snapshot_for = lru_cache(maxsize=1)(project._Snapshot)
    processed = 0
    while max_models is None or processed < max_models:
        reason = _step(database, name, deadline, snapshot_for)
        if reason:
            break
        processed += 1
    else:
        reason = "max-models"
    report = handoff(database, name)
    report["stop_reason"] = "complete" if not report["pending"] else reason
    return report


def resume(database, name, *, max_models=None, deadline=None):
    _positive(max_models=max_models, deadline=deadline)
    end = time.monotonic() + deadline if deadline else None
    handoff(database, name)  # Validate existing checkpoints before scheduling more work.
    return _drive(database, name, max_models, end)


def start(database, name, *, models=None, budget=None, reviews=None, backend="portable",
          seconds=90, product_limit=100000, max_models=None, deadline=None, plan_only=False):
    _positive(budget=budget, seconds=seconds, product_limit=product_limit,
              max_models=max_models, deadline=deadline)
    end = time.monotonic() + deadline if deadline else None
    if not campaign.IDENT.fullmatch(name):
        raise ValueError("use a short identifier for --name")
    if (models is None) == (budget is None) or backend not in ("portable", "dual"):
        raise ValueError("choose models or budget, and portable or dual")
    reviews = [] if reviews is None else reviews
    gates._reviews(reviews)
    with project.connect(database) as db:
        db.execute("BEGIN IMMEDIATE")
        _install(db)
        if db.execute("SELECT 1 FROM scout_batches WHERE name=?", (name,)).fetchone():
            raise ValueError("batch name exists, use resume")
        revision, manifest_digest, data = project._version_row(db)
        manifest = project._decode(manifest_digest, data)
        selected = (planner.prioritize(manifest, project.history(db), budget)["selected"]
                    if budget is not None else list(models))
        _selection({s["id"] for s in manifest["models"]}, selected)
        plan = dict(schema="scout-batch/1", name=name, version=revision,
                    manifest_sha256=manifest_digest, selected=selected, budget=budget,
                    reviews=reviews, backend=backend, seconds=seconds, product_limit=product_limit,
                    **_identities(manifest, backend))
        db.execute("INSERT INTO scout_batches(name,version,digest,plan) VALUES(?,?,?,?)",
                   (name, revision, *project._record(plan)))
    if plan_only:
        return handoff(database, name)
    return _drive(database, name, max_models, end)


def register(sub):
    for name, help_text in COMMANDS.items():
        cmd = sub.add_parser(name, help=help_text, description=help_text)
        cmd.add_argument("database", type=Path)
        cmd.add_argument("--name", required=name != "handoff",
                         help="batch identifier within this project (omit on handoff to list plans)")
        if name == "batch":
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument("--model", action="append", help="repeat in desired order")
            choice.add_argument("--budget", type=int, help="freeze up to this many planner choices")
            cmd.add_argument("--backend", choices=("portable", "dual"), default="portable")
            cmd.add_argument("--reviews", type=Path)
            cmd.add_argument("--seconds", type=int, default=90)
            cmd.add_argument("--product-limit", type=int, default=100000)
            cmd.add_argument("--plan-only", action="store_true")
        if name != "handoff":
            cmd.add_argument("--max-models", type=int, help="maximum new models this invocation")
            cmd.add_argument("--deadline", type=int, help="seconds before stopping new model starts")
        cmd.add_argument("--fail-on-review", action="store_true")
        cmd.add_argument("-o", "--output", type=Path)


def _write(path, content):
    # The database is authoritative. A reader should only see complete JSON.
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(content + "\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def dispatch(a, parser):
    try:
        if a.output:
            inputs = [a.database, *(Path(str(a.database.resolve()) + suffix)
                                    for suffix in ("-journal", "-wal", "-shm"))]
            if getattr(a, "reviews", None):
                inputs.append(a.reviews)
            if any(a.output.resolve() == path.resolve() or (
                    a.output.exists() and path.exists() and a.output.samefile(path)) for path in inputs):
                raise ValueError("choose separate input and output paths")
        if a.task == "batch":
            reviews = (json.loads(a.reviews.read_bytes(), object_pairs_hook=campaign.without_duplicates)
                       if a.reviews else [])
            if reviews is None:
                raise ValueError("expected a JSON array of reviews")
            data = start(a.database, a.name, models=a.model, budget=a.budget, backend=a.backend,
                         reviews=reviews, seconds=a.seconds, product_limit=a.product_limit,
                         max_models=a.max_models, deadline=a.deadline, plan_only=a.plan_only)
        elif a.task == "resume":
            data = resume(a.database, a.name, max_models=a.max_models, deadline=a.deadline)
        else:
            data = handoff(a.database, a.name)
        content = json.dumps(data, ensure_ascii=False, indent=2)
        if a.output:
            _write(a.output, content)
        else:
            print(content)
        if a.fail_on_review and any(
                r["progress"]["reviews"] or r["status"] != "complete" or r["stale"]
                for r in data.get("batches", [data])):
            parser.exit(1, f"{a.task}: incomplete or review required\n")
    except KeyboardInterrupt:
        parser.exit(130, f"{a.task}: interrupted, inspect handoff before resuming\n")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError,
            AttributeError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, f"{a.task}: {exc}\n")
