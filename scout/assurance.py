"""Assess paired finite-model evidence without granting human approvals."""

import json
from pathlib import Path
import sqlite3

from . import audit, campaign, gates, portable, project
from .adapters import fingerprint
from .witness import explain


COMMANDS = {"assure": "Audit a matched baseline and behavior control for one contract"}


def _combine(results):
    values = set(results)
    if not values or values - {"pass", "unknown", "fail"}:
        raise ValueError("invalid assessment status")
    return "fail" if "fail" in values else "unknown" if "unknown" in values else "pass"


def _expected(verdict, target):
    if verdict == "Inconclusive":
        return "unknown"
    return "pass" if verdict == target else "fail"


def _current_ledger(ledger):
    """Project runs always include coverage, typed cells and current limits."""
    campaign.obj(ledger, ("schema", "component", "manifest_sha256", "backend",
                          "engine_sha256", "engines", "limits", "cells", "comparisons",
                          "review_queue", "scope"))
    campaign.obj(ledger["limits"], ("seconds_per_model_query_kind", "product_nodes"))
    for cell in ledger["cells"]:
        campaign.obj(cell, (
            "requirement", "model", "reference", "statement", "requirement_sha256",
            "kind", "formula", "trigger", "fairness", "backend", "revision", "bounds",
            "termination_mode", "evidence_sha256", "graph_sha256", "graph_states",
            "status", "exposure", "adequacy", "result", "coverage",
        ), (*campaign.DIMENSIONS, "trace", "fair_exposure", "cross_check"))
        if cell["fairness"] and cell["exposure"] and "fair_exposure" not in cell:
            raise ValueError("missing fair exposure evidence")


def _audit_run(path, run, *, _snapshot=None):
    """Reconstruct both assessments from audited ledgers and the exact snapshot."""
    campaign.obj(run, ("version", "run_id", "created", "ledger", "audit", "repeat",
                       "repeat_audit", "repeated", "reviews", "gates"), ("checks",))
    approved = run["audit"]["models"]
    if not isinstance(approved, list):
        raise ValueError("missing approved models")
    for key, summary in (("ledger", "audit"), ("repeat", "repeat_audit")):
        ledger = run[key]
        _current_ledger(ledger)
        fresh = audit.audit(path, ledger, approved, _snapshot=_snapshot)
        if fingerprint(run[summary]) != fingerprint(fresh):
            raise ValueError(f"stored {summary} does not match replay")
    if "checks" in run:
        from . import project_checks

        manifest, planned = campaign.plan(path, approved, _snapshot=_snapshot)
        snapshot = _snapshot or project._Snapshot((run["version"], *project._record(manifest)))
        graphs = {model: graph for model, _, _, _, graph, _ in planned}
        project_checks.validate(run["checks"], run["ledger"], snapshot, graphs)
    repeated = project._observations(run["ledger"]) == project._observations(run["repeat"])
    if run["repeated"] is not repeated:
        raise ValueError("stored repeat outcome does not match replay")
    attempts = []
    for key in ("ledger", "repeat"):
        rows = gates.assess(run[key], reviews=run["reviews"], repeated=repeated, audited=True)
        if key == "ledger":
            repeats = project._repeat_status(run)
            for row in rows:
                row["repeat_status"] = repeats[row["model"], row["requirement"]]
            if fingerprint(rows) != fingerprint(run["gates"]):
                raise ValueError("stored gates do not match replay")
        attempts.append({(r["model"], r["requirement"]): r for r in rows})
    return attempts


def _fidelity(receipt, digest):
    if receipt is None:
        return dict(status="unknown", reason="Missing bounded history receipt.")
    from .fidelity import verify

    summary = verify(receipt, graph_sha256=digest)
    result = dict(summary, receipt_sha256=fingerprint(receipt))
    if summary["status"] == "pass" and not (
            summary["all_states"] is True and summary["all_edges"] is True):
        result.update(status="unknown", reason="The histories omit graph states or edges.")
    return result


def _difference(left, right):
    """Find a shortest shared history with different observable behavior."""
    if left is None or right is None:
        return None
    right_rows = {tuple(row["path"]): row for row in right["histories"]}
    for row in left["histories"]:  # verify() requires breadth-first order
        other = right_rows.get(tuple(row["path"]))
        if other is None:
            continue
        changes = {field: dict(baseline=row[field], control=other[field])
                   for field in ("event", "enabled", "states", "steps")
                   if fingerprint(row[field]) != fingerprint(other[field])}
        if changes:
            return dict(path=row["path"], changes=changes)
    return None


def _witness(graph, job, limits):
    result = portable.run(graph, [job], **limits)[job]
    status = _expected(result["verdict"], "Violated")
    if status != "pass":
        return dict(status=status, reason=result.get("reason", "No matching execution."))
    return dict(status=status, trace=explain(graph, job, result))


def _side(run, attempts, plan, requirement, target, receipt):
    model, spec, bounds, revision, graph, jobs = plan
    key = model, requirement
    if key not in attempts[0]:
        raise ValueError(f"no {model}/{requirement} cell in run {run['run_id']}")
    first, repeat = (rows[key] for rows in attempts)
    _, req, kind, job, exposure, _ = next(j for j in jobs if j[0] == requirement)
    limits = run["ledger"]["limits"]
    # Stored budgets can narrow, never expand, a local recheck.
    budget = dict(limit=min(100000, limits["product_nodes"]),
                  seconds=min(90, limits["seconds_per_model_query_kind"]))
    result = portable.run(graph, [job], kind=kind, **budget)[job]
    if result["verdict"] == "Violated":
        explain(graph, job, result, kind=kind)

    trigger = req.get("trigger")
    if trigger:
        query = campaign.absence_query(trigger, job[1])
    else:
        # A witness against a contradiction establishes a fair execution.
        atom = next(iter(graph["atoms"]))
        query = ("and", atom, ("not", atom)), job[1]
    witness = _witness(graph, query, budget)
    digest = fingerprint(graph)
    fidelity = _fidelity(receipt, digest)
    checks = {
        name: _combine(row["gates"][name]["status"] for row in (first, repeat))
        for name in gates.GATE_NAMES if name not in gates.HUMAN
    }
    expected = _combine(_expected(v, target) for v in (
        first["raw_status"], repeat["raw_status"], result["verdict"]))
    checks.update(expected_verdict=expected, history=fidelity["status"],
                  execution=witness["status"])
    # A control must be able to exercise the declared trigger on a violating
    # execution. A separate execution showing only the trigger is insufficient.
    paired = None
    if target == "Violated" and trigger:
        if kind == "ltl":
            paired = _witness(graph, (("or", job[0], query[0]), job[1]), budget)
        else:
            # A finite path to a trap has no fairness cycle. Check the actual
            # recorded prefix, including its final state, without extrapolation.
            path = first.get("trace")
            if path and (trigger in path["end_truth"] or any(
                    trigger in hop["step_truth"] or trigger in hop["state_truth"]
                    for hop in path["prefix"])):
                paired = dict(status="pass", trace=path)
            else:
                paired = dict(status="unknown", reason="Need a triggered path to a trap.")
        checks["trigger_on_violation"] = paired["status"]
    return dict(run_id=run["run_id"], model=model, revision=revision, bounds=bounds,
                graph_sha256=digest, evidence_sha256=spec["sha256"],
                ledger_sha256=run["audit"]["ledger_sha256"],
                repeat_sha256=run["repeat_audit"]["ledger_sha256"],
                raw_status=first["raw_status"], repeat_status=repeat["raw_status"],
                portable_recheck=result, expected=target, checks=checks,
                trigger=trigger, exposure=exposure, trigger_witness=witness,
                counterexample=first.get("trace"), triggered_violation=paired,
                fidelity=fidelity, status=_combine(checks.values()))


def assess(db, run_id, model, requirement, control, *, control_run_id=None,
           fidelity=None, control_fidelity=None):
    """Return mechanical evidence for one requirement, never a review decision."""
    if control_run_id is None:
        control_run_id = run_id
    if any(type(n) is not int or n < 1 for n in (run_id, control_run_id)):
        raise ValueError("expected positive run IDs")
    if any(not campaign.IDENT.fullmatch(campaign.string(x)) for x in (model, requirement, control)):
        raise ValueError("invalid model or requirement ID")
    if model == control:
        raise ValueError("choose a distinct control model")
    runs = {n: project.get_run(db, n) for n in dict.fromkeys((run_id, control_run_id))}
    version = runs[run_id]["version"]
    if runs[control_run_id]["version"] != version:
        raise ValueError("control and baseline must use the same snapshot version")
    with project.mounted(db, version) as (_, path, manifest):
        attempts = {n: _audit_run(path, r) for n, r in runs.items()}
        _, (base, other) = campaign.plan(path, [model, control])
        for field in ("bounds", "machine", "representation"):
            if base[1].get(field) != other[1].get(field):
                raise ValueError(f"control has different {field}")
        for field in ("mode", "atoms"):
            if base[4][field] != other[4][field]:
                raise ValueError(f"control has different {field}")
        if fingerprint(base[4]) == fingerprint(other[4]):
            raise ValueError("control graph is identical to baseline")
        for field in ("backend", "engines", "limits"):
            if runs[run_id]["ledger"][field] != runs[control_run_id]["ledger"][field]:
                raise ValueError(f"control has different {field}")
        if len({r["ledger"]["cells"][0].get("cross_check", {}).get("engine_sha256")
                for r in runs.values()}) != 1:
            raise ValueError("control has different cross-check engine")
        baseline = _side(runs[run_id], attempts[run_id], base, requirement, "Verified", fidelity)
        alternative = _side(runs[control_run_id], attempts[control_run_id], other,
                            requirement, "Violated", control_fidelity)
        claim = next(r for r in manifest["requirements"] if r["id"] == requirement)
    sides = baseline, alternative
    difference = None
    if all(side["fidelity"]["status"] == "pass" for side in sides):
        difference = _difference(fidelity, control_fidelity)
    return dict(schema="scout-assurance/1", version=version, manifest_sha256=fingerprint(manifest),
                requirement=requirement, requirement_sha256=fingerprint(claim), claim=claim,
                baseline=baseline, control=alternative, portable_sha256=campaign.portable_identity(),
                flip=_combine(side["checks"]["expected_verdict"] for side in sides),
                status=_combine(side["status"] for side in sides), observed_difference=difference,
                scope="Mechanical evidence on two bounded models. Human review of fidelity, "
                      "control relevance and assumptions remains separate.")


def register(sub):
    description = COMMANDS["assure"]
    cmd = sub.add_parser("assure", help=description, description=description)
    cmd.add_argument("database", type=Path)
    cmd.add_argument("--run-id", type=int, required=True)
    cmd.add_argument("--model", required=True)
    cmd.add_argument("--requirement", required=True)
    cmd.add_argument("--control", required=True)
    cmd.add_argument("--control-run-id", type=int, help="defaults to the baseline run")
    cmd.add_argument("--fidelity", type=Path, help="baseline history receipt")
    cmd.add_argument("--control-fidelity", type=Path, help="control history receipt")
    cmd.add_argument("--fail-on-review", action="store_true")
    cmd.add_argument("-o", "--output", type=Path, help="new JSON file")


def _read(path):
    if path is None:
        return None
    path = path.resolve()
    value = campaign.read_local(path.parent, path.name)
    if not isinstance(value, dict):
        raise ValueError("expected a fidelity receipt object")
    return value


def dispatch(a, parser):
    try:
        with project.connect(a.database) as db:
            data = assess(db, a.run_id, a.model, a.requirement, a.control,
                          control_run_id=a.control_run_id, fidelity=_read(a.fidelity),
                          control_fidelity=_read(a.control_fidelity))
        content = json.dumps(data, indent=2, allow_nan=False)
        if a.output:
            a.output.parent.mkdir(exist_ok=True, parents=True)
            with a.output.open("x", encoding="utf-8") as stream:
                print(content, file=stream)
        else:
            print(content)
        if a.fail_on_review and data["status"] != "pass":
            parser.exit(1, "assure: mechanical checks did not pass\n")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError,
            AttributeError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, f"assure: {exc}\n")
