"""Plan whole-model checks from chronological, local campaign history."""

from collections import Counter, defaultdict

from .adapters import fingerprint
from .campaign import string, validate_digest


AXES = ("machine", "representation", "configuration")
VERDICTS = ("Verified", "Violated", "Inconclusive")
GATE_ACTIONS = {
    "fidelity": "Review the mapping from the implementation to the bounded model.",
    "determinism": "Rebuild the graph twice and compare snapshots and actions.",
    "reachability": "Supply a workload that reaches the declared trigger.",
    "non_vacuity": "Check occurrence sensitivity and review insensitive subformulas.",
    "negative_control": "Check a matched control that should violate this requirement.",
    "backend_agreement": "Run an independent checker on the same graph and claim.",
    "reproducibility": "Reproduce the experiment with pinned inputs and tools.",
    "assumptions": "Review scope, scheduler assumptions and bounds.",
}
ACTIONS = {
    "missing": "Run this model against the current requirements.",
    "stale": "Review the changed claim or model and run the current version.",
    "review-outdated": "Renew evidence reviews for the current manifest.",
    "review-missing": "Assess the evidence gates for this result.",
    "inconclusive": "Review the checker reason and adjust limits or checker support.",
    "violated": "Replay the reported counterexample on the intended implementation.",
    "conflict": "Resolve opposing verdicts on matching inputs before relying on either.",
    "unexercised": GATE_ACTIONS["reachability"],
    "fair-execution-exposure-unchecked": "Check exposure on a fair execution.",
    "coverage-vacuous": GATE_ACTIONS["non_vacuity"],
    "coverage-inconclusive": "Resolve inconclusive coverage probes.",
    "cross-check-inconclusive": GATE_ACTIONS["backend_agreement"],
}


def _index(rows, fields):
    indexed = {}
    for row in rows:
        key = tuple(string(row[f]) for f in fields)
        if key in indexed:
            raise ValueError(f"duplicate planner identity {key}")
        indexed[key] = row
    return indexed


def _history(history):
    records = defaultdict(list)
    previous = -1
    for run in history:
        number, ledger = run["run_id"], run["ledger"]
        if type(number) is not int or number <= previous:
            raise ValueError("expected chronological unique nonnegative integer run IDs")
        previous = number
        if ledger.get("schema") != "scout-campaign-result/1":
            raise ValueError("expected campaign result history")
        cells = _index(ledger["cells"], ("model", "requirement"))
        gates = _index(run.get("gates", []), ("model", "requirement"))
        if gates.keys() - cells.keys():
            raise ValueError("orphan gate assessment")
        for pair, cell in cells.items():
            gate = gates.get(pair)
            if cell["status"] not in VERDICTS:
                raise ValueError("unknown verdict")
            if gate is not None:
                for f, key in (("status", "raw_status"), ("evidence_sha256", "evidence_sha256"),
                               ("requirement_sha256", "requirement_sha256")):
                    if key in gate and cell.get(f) != gate[key]:
                        raise ValueError("gate assessment differs from recorded result")
            records[pair].append((number, ledger, cell, gate))
    return records


def _changes(ledger, cell, component, digest, spec, claim):
    changed = []
    if ledger.get("component") != component:
        changed.append("component")
    if cell.get("requirement_sha256") != claim:
        changed.append("requirement")
    for key in ("revision", "bounds", "sha256"):
        if cell.get("evidence_sha256" if key == "sha256" else key) != spec[key]:
            changed.append(key)
    for axis in AXES:
        if axis not in cell and ledger.get("manifest_sha256") == digest:
            continue  # Legacy cells can inherit labels from this exact manifest.
        if cell.get(axis) != spec.get(axis):
            changed.append(axis)
    return changed


def _review(ledger, cell, gate, digest):
    reasons = []
    if cell["status"] != "Verified":
        reasons.append(cell["status"].lower())
    if cell.get("adequacy") in ("unexercised", "fair-execution-exposure-unchecked"):
        reasons.append(cell["adequacy"])
    coverage = cell.get("coverage", {}).get("status")
    if coverage in ("vacuous", "inconclusive"):
        reasons.append("coverage-" + coverage)
    if cell.get("cross_check", {}).get("status") == "Inconclusive":
        reasons.append("cross-check-inconclusive")
    if ledger.get("manifest_sha256") != digest:
        return reasons + ["review-outdated"], {}
    if gate is None:
        return reasons + ["review-missing"], {}
    checks = gate["gates"]
    if checks.keys() - GATE_ACTIONS.keys():
        raise ValueError("unrecognized evidence gate")
    outcomes = {}
    for name in GATE_ACTIONS:
        outcome = checks.get(name, {}).get("status", "unknown")
        if outcome not in ("pass", "fail", "unknown"):
            raise ValueError("invalid gate status")
        outcomes[name] = outcome
        if outcome != "pass":
            reasons.append(f"{name}:{outcome}")
    return reasons, outcomes


def _assess(records, component, digest, spec, req):
    row = dict(model=spec["id"], requirement=req["id"], run_id=None,
               state="missing", status=None, gated_status=None, reasons=["missing"], paused=False)
    if not records:
        return row
    claim = fingerprint(req)
    number, ledger, cell, gate = records[-1]
    row["run_id"] = number
    changed = _changes(ledger, cell, component, digest, spec, claim)
    if changed:
        return dict(row, state="stale", reasons=["stale"], changed=changed)
    reasons, outcomes = _review(ledger, cell, gate, digest)
    # Count equal unresolved outcomes on the current inputs. Changing prose in
    # an assessment or alternating between two failed gates cannot defeat this.
    matching = 0
    verdicts = set()
    for _, prior, old, review in records:
        if _changes(prior, old, component, digest, spec, claim):
            continue
        if old["status"] != "Inconclusive":
            verdicts.add(old["status"])
        if (prior.get("manifest_sha256") == digest and old["status"] == cell["status"]
                and _review(prior, old, review, digest) == (reasons, outcomes)):
            matching += 1
    if len(verdicts) > 1:
        reasons.append("conflict")
    gated = cell["status"] if set(outcomes.values()) == {"pass"} else "Inconclusive"
    return dict(row, state="current", status=cell["status"], gated_status=gated, reasons=reasons,
                gate_outcomes=outcomes, matching_runs=matching, paused=bool(reasons and matching >= 2))


def _counts(rows):
    states = Counter(row["state"] for row in rows)
    statuses = Counter(row["status"] for row in rows)
    gated = Counter(row["gated_status"] for row in rows)
    return dict(declared=len(rows), current=states["current"], stale=states["stale"],
                missing=states["missing"], verified=statuses["Verified"],
                violated=statuses["Violated"], inconclusive=statuses["Inconclusive"],
                gated_verified=gated["Verified"], gated_violated=gated["Violated"],
                gated_inconclusive=gated["Inconclusive"],
                all_gates_pass=sum(bool(r.get("gate_outcomes")) and
                                   set(r["gate_outcomes"].values()) == {"pass"} for r in rows),
                needs_attention=sum(bool(r["reasons"]) for r in rows))


def summarize(manifest, history):
    """Assess only declared model/requirement pairs using the latest record of each."""
    if manifest.get("schema") != "scout-campaign/1":
        raise ValueError("expected a campaign manifest")
    component = string(manifest["component"])
    digest = fingerprint(manifest)
    models = {k: v for (k,), v in _index(manifest["models"], ("id",)).items()}
    requirements = _index(manifest["requirements"], ("id",))
    if not models or not requirements:
        raise ValueError("expected models and requirements")
    records = _history(history)
    cells = []
    for name, spec in sorted(models.items()):
        validate_digest(spec["sha256"])
        for field in ("revision", "bounds", *(axis for axis in AXES if axis in spec)):
            string(spec[field])
        for (key,), req in sorted(requirements.items()):
            cells.append(_assess(records[name, key], component, digest, spec, req))
    dimensions = {}
    for axis in (*AXES, "requirement"):
        groups = defaultdict(list)
        for row in cells:
            label = row["requirement"] if axis == "requirement" else models[row["model"]].get(axis)
            groups[label].append(row)
        dimensions[axis] = [dict(value=label, **_counts(rows)) for label, rows in groups.items()]
    next_experiments = []
    for row in cells:
        if row["reasons"]:
            actions = [GATE_ACTIONS[r.split(":")[0]] if ":" in r else ACTIONS[r]
                       for r in row["reasons"]]
            next_experiments.append(dict(model=row["model"], requirement=row["requirement"],
                                         paused=row["paused"], actions=list(dict.fromkeys(actions))))
    return dict(schema="scout-assessment/1", component=component, manifest_sha256=digest,
                coverage=_counts(cells), dimensions=dimensions, cells=cells,
                next_experiments=next_experiments,
                scope="Counts cover declared pairs only. Current means matching inputs. "
                      "Raw verdicts, gate outcomes and implementation fidelity are distinct.")


def prioritize(manifest, history, budget):
    """Choose whole models greedily. The plan itself grants no execution approval."""
    if type(budget) is not int or budget <= 0:
        raise ValueError("budget must be a positive whole number of models")
    summary = summarize(manifest, history)
    groups = defaultdict(list)
    for row in summary["cells"]:
        groups[row["model"]].append(row)
    features = {s["id"]: {(k, s[k]) for k in AXES if k in s} for s in manifest["models"]}
    covered = set()
    candidates = {}
    for model, rows in groups.items():
        pending = [r for r in rows if r["reasons"] and not r["paused"]]
        if any(r["state"] == "current" for r in rows):
            covered.update(features[model])
        reasons = sorted({reason for r in pending for reason in r["reasons"]})
        if not reasons:
            reasons = ["intervention-needed" if any(r["paused"] for r in rows) else "up-to-date"]
        diagnostics = ("negative_control:", "reachability:", "non_vacuity:",
                       "unexercised", "coverage-", "fair-execution-")
        candidates[model] = dict(model=model, reasons=reasons, eligible=bool(pending),
                                 diagnostic_gaps=sum(any(s.startswith(diagnostics) for s in r["reasons"])
                                                     for r in pending),
                                 pending=len(pending), untested=sum(r["state"] != "current" for r in rows),
                                 last_run_id=max((r["run_id"] for r in rows if r["run_id"] is not None),
                                                 default=None))
    selected, ranking, batch = [], [], set()

    def order(name):
        c = candidates[name]
        return (-c["untested"], -len(features[name] - covered), -len(features[name] - batch),
                -c["diagnostic_gaps"], -c["pending"], c["last_run_id"] if c["last_run_id"] is not None else -1, name)

    eligible = {k for k, v in candidates.items() if v["eligible"]}
    while eligible and len(selected) < budget:
        name = min(eligible, key=order)
        eligible.remove(name)
        selected.append(name)
        ranking.append(dict(candidates.pop(name), selected=True,
                            new_dimensions=dict(sorted(features[name] - covered))))
        batch.update(features[name])
        covered.update(features[name])
    for name in sorted(candidates, key=order):
        ranking.append(dict(candidates[name], selected=False))
    return dict(schema="scout-plan/1", component=summary["component"], budget=budget,
                manifest_sha256=summary["manifest_sha256"], selected=selected, ranking=ranking,
                scope="Review prerequisites before spending the budget. A paused pair may "
                      "run incidentally with another requirement on the same model.")
