"""Measure a campaign against an independently reviewed inventory of intended checks."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from . import planner, project
from .adapters import fingerprint
from .campaign import DIMENSIONS, IDENT, obj, read_local, string, validate_digest


AXES = (*DIMENSIONS, "requirement")
EXPECTED = ("Verified", "Violated")


def _coordinates(row):
    return tuple(row[axis] for axis in AXES)


def _validate(charter, component):
    obj(charter, ("schema", "component", "reference", "targets"))
    if charter["schema"] != "scout-charter/1" or charter["component"] != component:
        raise ValueError("expected a scout-charter/1 for this component")
    string(charter["reference"])
    targets = charter["targets"]
    if not isinstance(targets, list) or not targets:
        raise ValueError("expected a nonempty charter inventory")
    seen, labels, mappings, pins = set(), {}, {}, {}
    for target in targets:
        obj(target, (*AXES, "model", "in_scope"), ("expected", "reason", "requirement_sha256"))
        coord = _coordinates(target)
        for value in coord:
            if string(value) != value.strip():
                raise ValueError("remove surrounding whitespace in charter labels")
        if coord in seen:
            raise ValueError("duplicate charter target")
        seen.add(coord)
        if type(target["in_scope"]) is not bool:
            raise ValueError("in_scope must be a boolean")
        if not target["in_scope"] or target.get("expected") == "Violated" or "reason" in target:
            string(target.get("reason"))
        if target.get("expected", "Verified") not in EXPECTED:
            raise ValueError("expected must be Verified or Violated")
        req, model = target["requirement"], target["model"]
        if not IDENT.fullmatch(req):
            raise ValueError("invalid charter requirement ID")
        if mappings.setdefault(coord[:3], model) != model:
            raise ValueError("one declared configuration cannot map to multiple models")
        if model is not None:
            if not IDENT.fullmatch(string(model)):
                raise ValueError("invalid charter model ID")
            if labels.setdefault(model, coord[:3]) != coord[:3]:
                raise ValueError("one model cannot represent multiple declared configurations")
        if "requirement_sha256" in target:
            digest = target["requirement_sha256"]
            validate_digest(digest)
            if pins.setdefault(req, digest) != digest:
                raise ValueError("conflicting charter digests for the same requirement")
    if not any(t["in_scope"] for t in targets):
        raise ValueError("no in-scope targets")


def _assess(target, models, requirements, observations, recommendations):
    """Keep intended scope, observed outcome and reviewed status independent."""
    row = dict(target, expected=target.get("expected", "Verified"),
               state="missing", raw_status=None, gated_status=None, run_id=None,
               satisfied=False, reasons=[], actions=[])
    model, requirement = row["model"], row["requirement"]
    key = model, requirement
    spec = models.get(model)

    def issue(reason, action):
        row["reasons"].append(reason)
        row["actions"].append(action)

    if model is None:
        issue("unmapped-model", "Identify or build a model of this combination and review the mapping.")
    elif spec is None:
        issue("missing-model", "Provide reviewed evidence and register this model in the manifest.")
    if requirement not in requirements:
        issue("missing-requirement", "Bind the intended requirement to a reviewed formula and reference.")
    if spec is not None:
        row["labels_from_charter"] = [axis for axis in DIMENSIONS if axis not in spec]
        mismatches = [k for k in DIMENSIONS if k in spec and spec[k] != row[k]]
        if mismatches:
            row["changed"] = mismatches
            issue("mapping-mismatch", "Resolve conflicting model labels before counting this evidence.")
    digest = target.get("requirement_sha256")
    if digest and requirement in requirements and requirements[requirement] != digest:
        issue("claim-mismatch", "Review the changed contract against the charter before updating the pin.")
    if row["reasons"]:
        if key in observations and observations[key]["run_id"] is not None:
            row.update(state="stale", run_id=observations[key]["run_id"])
        return row

    observed = observations[key]
    row.update(state=observed["state"], run_id=observed["run_id"],
               raw_status=observed["status"], gated_status=observed["gated_status"],
               repeat_status=observed.get("repeat_status"), paused=observed["paused"],
               reasons=list(observed["reasons"]), actions=list(recommendations.get(key, [])))
    if "changed" in observed:
        row["changed"] = observed["changed"]
    if row["state"] != "current":
        return row
    row.update(gate_outcomes=observed["gate_outcomes"], matching_runs=observed["matching_runs"])
    if row["repeat_status"] is None:
        issue("repeat-missing", "Record an audited repeat on the same inputs.")
    if not digest:
        issue("unpinned-claim", "Bind this target to a reviewed requirement digest.")
    if row["raw_status"] in EXPECTED and row["raw_status"] != row["expected"]:
        issue("unexpected-verdict", "Compare the observed behavior with the intended outcome.")
    # An explicitly intended negative control may be satisfied by a reviewed
    # violation. A raw violation alone is never credited as a passing control.
    if row["expected"] == row["gated_status"] == "Violated":
        row["reasons"] = [reason for reason in row["reasons"] if reason != "violated"]
        row["actions"] = [action for action in row["actions"] if action != planner.ACTIONS["violated"]]
    row["satisfied"] = row["expected"] == row["gated_status"] and not row["reasons"]
    return row


def _counts(rows):
    states = Counter(r["state"] for r in rows)
    return dict(total=len(rows), current=states["current"], missing=states["missing"],
                stale=states["stale"],
                unexercised=sum("unexercised" in r["reasons"] for r in rows),
                raw_verified=sum(r["raw_status"] == "Verified" for r in rows),
                raw_violated=sum(r["raw_status"] == "Violated" for r in rows),
                raw_inconclusive=sum(r["raw_status"] == "Inconclusive" for r in rows),
                verified=sum(r["satisfied"] and r["expected"] == "Verified" for r in rows),
                controls_confirmed=sum(r["satisfied"] and r["expected"] == "Violated" for r in rows),
                satisfied=sum(r["satisfied"] for r in rows),
                needs_review=sum(not r["satisfied"] for r in rows))


def _suggest(rows):
    """Look for a current neighbor differing on exactly one declared axis."""
    neighbors = {}
    for row in rows:
        if row["state"] != "current":
            continue
        coords = _coordinates(row)
        for i in range(len(AXES)):
            neighbors.setdefault((i, coords[:i] + coords[i+1:]), row)
    for row in rows:
        if row["state"] == "current":
            continue
        coords = _coordinates(row)
        for i, axis in enumerate(AXES):
            source = neighbors.get((i, coords[:i] + coords[i+1:]))
            if source is not None:
                row["proposed_comparison"] = dict(
                    axis=axis, before=source[axis], after=row[axis],
                    model=source["model"], requirement=source["requirement"],
                    run_id=source["run_id"], source_satisfied=source["satisfied"])
                break


def compare(manifest, history, charter):
    """Summarize trusted chronological run records against a fixed external denominator."""
    _validate(charter, manifest["component"])
    summary = planner.summarize(manifest, history)
    models = {item["id"]: item for item in manifest["models"]}
    requirements = {req["id"]: fingerprint(req) for req in manifest["requirements"]}
    observations = {(r["model"], r["requirement"]): r for r in summary["cells"]}
    recommendations = {(r["model"], r["requirement"]): r["actions"]
                       for r in summary["next_experiments"]}
    targets = sorted(charter["targets"], key=_coordinates)
    rows = [_assess(t, models, requirements, observations, recommendations)
            for t in targets if t["in_scope"]]
    _suggest(rows)
    dimensions = {}
    for axis in AXES:
        groups = defaultdict(list)
        for row in rows:
            groups[row[axis]].append(row)
        dimensions[axis] = [dict(value=k, **_counts(groups[k])) for k in sorted(groups)]
    listed = {(t["model"], t["requirement"]) for t in targets}
    # Changing a model mapping or reordering targets leaves the intended checks stable.
    scope = [{key: row.get(key) for key in (*AXES, "expected", "requirement_sha256")} for row in rows]
    return dict(schema="scout-charter-assessment/1", component=manifest["component"],
                scope_sha256=fingerprint(dict(component=manifest["component"], targets=scope)),
                reference=charter["reference"], manifest_sha256=summary["manifest_sha256"],
                charter_sha256=fingerprint(charter), coverage=_counts(rows), dimensions=dimensions,
                cells=rows, excluded=[t for t in targets if not t["in_scope"]],
                unlisted=[observations[key] for key in sorted(observations.keys() - listed)],
                scope="Counts concern the explicit in-scope inventory only. A proposed comparison "
                      "matches labels and does not establish equivalence or implementation fidelity.")


COMMANDS = {"charter": "Compare a project against an independent scope inventory"}


def register(sub):
    cmd = sub.add_parser("charter", help=COMMANDS["charter"])
    cmd.add_argument("database", type=Path)
    cmd.add_argument("charter", type=Path)
    cmd.add_argument("-o", "--output", type=Path)
    cmd.add_argument("--fail-on-review", action="store_true",
                     help="write the report and exit 1 if an in-scope target needs review")


def _guard_output(output, database, charter):
    if output.is_symlink() or (output.exists() and not output.is_file()):
        raise ValueError("choose a regular output file")
    database = database.resolve()
    protected = [charter, database]
    protected.extend(Path(str(database) + suffix) for suffix in ("-wal", "-shm", "-journal"))
    for path in protected:
        if output.resolve() == path.resolve() or (output.exists() and path.exists()
                                                  and output.samefile(path)):
            raise ValueError("choose distinct input and output paths")


def _write_report(output, body):
    output.parent.mkdir(parents=True, exist_ok=True)
    f = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    staged = Path(f.name)
    try:
        with f:
            f.write(body + "\n")
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def dispatch(a, parser):
    try:
        path = a.charter.resolve()
        if a.output:
            _guard_output(a.output, a.database, path)
        charter = read_local(path.parent, path.name)
        with project.connect(a.database) as db:
            if not db.in_transaction:
                db.execute("BEGIN")
            version, manifest = project.version(db)
            result = compare(manifest, project.history(db), charter)
        result["version"] = version
        body = json.dumps(result, ensure_ascii=False, indent=2)
        if a.output:
            _write_report(a.output, body)
        else:
            print(body)
        if a.fail_on_review and result["coverage"]["needs_review"]:
            parser.exit(1, "charter: in-scope targets require review\n")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(2, f"charter: {exc}\n")
