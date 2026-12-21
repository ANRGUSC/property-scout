"""Review two explicit finite-model campaigns without re-running a checker."""

from .campaign import DIMENSIONS, HASH, IDENT, string, validate_digest


VERDICTS = ("Verified", "Violated", "Inconclusive")
ADEQUACY = ("trigger-reached", "unexercised", "no-trigger-declared",
            "fair-execution-exposure-unchecked")
MODEL = ("bounds", "termination_mode", "revision", "graph_sha256",
         "evidence_sha256", "graph_states")
CLAIM = ("requirement_sha256", "statement", "reference")
DETAILS = ("formula", "trigger", "fairness")
COVERAGE = ("sensitive", "vacuous", "inconclusive", "not-applicable")
ACTIONS = {
    "removed": "Restore coverage or review why this model or requirement was retired.",
    "checker-or-limits-changed": "Recheck both revisions with the same checker and limits.",
    "claim-or-model-scope-changed": "Review the edited contract and rerun a matched baseline.",
    "incomplete-evidence": "Regenerate the indicated ledger from approved evidence.",
    "exposure-lost": "Check the trigger binding and restore an exercise of the requirement.",
    "replay-counterexample": "Replay the candidate trace against the reviewed model.",
    "resolve-inconclusive": "Inspect the checker reason and recheck under matched limits.",
    "unexercised": "Provide a model in which the trigger is reachable.",
    "fair-execution-exposure-unchecked": "Check trigger reachability along fair executions.",
    "cross-check-inconclusive": "Inspect the independent check before accepting this result.",
    "coverage-vacuous": "Review insensitive formula occurrences and their bindings.",
    "coverage-inconclusive": "Resolve inconclusive coverage probes before relying on sensitivity.",
    "coverage-dropped": "Rerun the candidate with the baseline coverage probes enabled.",
    "conflicting-evidence": "Reproduce both runs and reconcile results on identical input.",
}


def _digest(value):
    return isinstance(value, str) and HASH.fullmatch(value) is not None


def _checker(report, cell, issues):
    # Before mixed campaigns, the only backend was LTL and its digest lived
    # at the top level. A recover query never uses that legacy digest.
    backend = cell.get("backend", report["backend"])
    kind = cell.get("kind", "recover" if backend == "stateright" else "ltl")
    if (kind not in ("ltl", "recover")
            or backend not in ("portable", "stateright-tl" if kind == "ltl" else "stateright")
            or report["backend"] not in ("mixed", backend)):
        raise ValueError("inconsistent campaign checker or query kind")
    engines = report.get("engines")
    if engines is None and "engines" not in report and backend == "stateright-tl":
        engines = {"ltl": report.get("engine_sha256")}
    if not isinstance(engines, dict):
        raise ValueError("expected campaign engines")
    digest = engines.get(kind)
    alias = report.get("engine_sha256") if kind == "ltl" else None
    if not _digest(digest) or (kind == "ltl" and alias != digest):
        issues.append("engine_sha256")
    extra = cell.get("cross_check")
    secondary = None
    if "cross_check" in cell:
        if (not isinstance(extra, dict) or extra.get("backend") != "portable"
                or extra.get("status") not in VERDICTS or backend == "portable"):
            raise ValueError("invalid independent check")
        secondary = extra.get("engine_sha256")
        if not _digest(secondary):
            issues.append("cross_check.engine_sha256")
        if extra["status"] != cell["status"] and "Inconclusive" not in (
                extra["status"], cell["status"]):
            issues.append("cross_check.status")
    return kind, backend, digest, alias, secondary


def _issues(cell):
    """Keep legacy rows visible even when they predate provenance fields."""
    issues = [k for k in ("requirement_sha256", "evidence_sha256", "graph_sha256")
              if not _digest(cell.get(k))]
    result = cell.get("result")
    if not isinstance(result, dict) or result.get("verdict") != cell["status"]:
        issues.append("result.verdict")
    elif cell["status"] == "Violated" and not isinstance(result.get("trace"), dict):
        issues.append("result.trace")
    exposure, adequacy = cell.get("exposure"), cell["adequacy"]
    if exposure is not None and (type(exposure) is not int or exposure < 0):
        raise ValueError("expected nonnegative exposure count or null")
    if ("exposure" not in cell
            or (exposure == 0) != (adequacy == "unexercised")
            or (adequacy == "trigger-reached" and not exposure)
            or (adequacy == "no-trigger-declared" and exposure is not None)
            or ("trigger" in cell and (cell["trigger"] is None) != (exposure is None))):
        issues.append("exposure")
    if "coverage" in cell:
        coverage = cell["coverage"]
        if (not isinstance(coverage, dict) or coverage.get("status") not in COVERAGE
                or not isinstance(coverage.get("probes"), list)):
            raise ValueError("invalid campaign coverage")
        if coverage["status"] == "sensitive" and not coverage["probes"]:
            issues.append("coverage.probes")
    return issues


def _coverage(cell):
    return cell.get("coverage", {}).get("status") if cell else None


def _index(report):
    if not isinstance(report, dict) or report.get("schema") != "scout-campaign-result/1":
        raise ValueError("expected two campaign result ledgers")
    string(report.get("component"))
    validate_digest(report.get("manifest_sha256"))
    string(report.get("backend"))
    limits = report.get("limits")
    if (not isinstance(limits, dict) or set(limits) not in (
            {"seconds_per_model", "product_nodes"},
            {"seconds_per_model_query_kind", "product_nodes"})
            or any(type(v) is not int or v <= 0 for v in limits.values())):
        raise ValueError("expected positive campaign limits")
    if not isinstance(report.get("cells"), list) or not report["cells"]:
        raise ValueError("expected nonempty campaign cells")
    models, claims, rows = {}, {}, {}
    for cell in report["cells"]:
        if not isinstance(cell, dict):
            raise ValueError("expected campaign cell")
        key = (string(cell.get("model")), string(cell.get("requirement")))
        if not all(IDENT.fullmatch(x) for x in key):
            raise ValueError("invalid model or requirement ID")
        if key in rows:
            raise ValueError("duplicate model/requirement pair in result")
        if (cell.get("status") not in VERDICTS or cell.get("adequacy") not in ADEQUACY
                or cell.get("termination_mode") not in ("Terminal", "Tlc")
                or type(cell.get("graph_states")) is not int or cell["graph_states"] <= 0):
            raise ValueError("invalid verdict, adequacy, termination mode or state count")
        for field in ("statement", "reference", "revision", "bounds"):
            string(cell.get(field))
        issues = _issues(cell)
        checker = _checker(report, cell, issues)
        model = tuple(cell.get(k) for k in (*MODEL, *DIMENSIONS))
        claim = tuple(cell.get(k) for k in (*CLAIM, *DETAILS)) + (checker[:2],)
        if (models.setdefault(key[0], model) != model
                or claims.setdefault(key[1], claim) != claim):
            raise ValueError("inconsistent model or requirement within campaign")
        rows[key] = cell, checker, issues
    if len(rows) != len(models) * len(claims):
        raise ValueError("missing model/requirement pair within campaign")
    return rows


def _change(a, b, reasons, issues):
    if a is None:
        return "added"
    if b is None:
        return "removed"
    for reason in ("checker-or-limits-changed", "claim-or-model-scope-changed"):
        if reason in reasons:
            return reason
    if any(k.endswith("sha256") for k in issues):
        return "incomplete-evidence"
    if a["status"] != b["status"]:
        if b["status"] == "Violated" and a["status"] == "Verified":
            return ("new-violation" if a["adequacy"] == "trigger-reached"
                    else "new-violation-baseline-exposure-unconfirmed")
        return "verdict-changed"
    if a["adequacy"] != b["adequacy"]:
        return "exposure-changed"
    if _coverage(a) != _coverage(b):
        return "coverage-changed"
    if a.get("graph_sha256") != b.get("graph_sha256"):
        return "graph-changed-same-verdict"
    if a.get("exposure") != b.get("exposure"):
        return "exposure-changed"
    if a["revision"] != b["revision"] or a.get("evidence_sha256") != b.get("evidence_sha256"):
        return "provenance-changed-same-graph"
    return "incomplete-evidence" if "incomplete-evidence" in reasons else "unchanged"


def compare(baseline, candidate):
    """The queue is derived from both ledgers, never copied from their summaries."""
    old, new = _index(baseline), _index(candidate)
    if baseline["component"] != candidate["component"]:
        raise ValueError("cannot diff different component scopes")
    rows, queue = [], []
    for model, requirement in sorted(old.keys() | new.keys()):
        key = model, requirement
        a, checker_a, issues_a = old.get(key, (None, None, []))
        b, checker_b, issues_b = new.get(key, (None, None, []))
        reasons = []
        if issues_a or issues_b:
            reasons.append("incomplete-evidence")
        if b is None:
            reasons.append("removed")
        elif a is not None:
            if checker_a != checker_b or baseline["limits"] != candidate["limits"]:
                reasons.append("checker-or-limits-changed")
            if (any(a.get(k) != b.get(k) for k in (*CLAIM, *DIMENSIONS, "bounds", "termination_mode"))
                    or any(a[k] != b[k] for k in DETAILS if k in a and k in b)):
                reasons.append("claim-or-model-scope-changed")
            if not reasons and a["graph_sha256"] == b["graph_sha256"] and (
                    {a["status"], b["status"]} == {"Verified", "Violated"}
                    or a["exposure"] != b["exposure"] or a["graph_states"] != b["graph_states"]):
                reasons.append("conflicting-evidence")
            if _coverage(a) and (_coverage(b) is None or (
                    _coverage(a) != "not-applicable" and _coverage(b) == "not-applicable"
                    and b["status"] == "Verified" and checker_b[0] == "ltl")):
                reasons.append("coverage-dropped")
            if a["adequacy"] == "trigger-reached" and b["adequacy"] != "trigger-reached":
                reasons.append("exposure-lost")
        if b is not None:
            if b["status"] == "Violated":
                reasons.append("replay-counterexample")
            if b["status"] == "Inconclusive":
                reasons.append("resolve-inconclusive")
            if b.get("cross_check", {}).get("status") == "Inconclusive":
                reasons.append("cross-check-inconclusive")
            if _coverage(b) in ("vacuous", "inconclusive"):
                reasons.append("coverage-" + _coverage(b))
            if b["adequacy"] in ("unexercised", "fair-execution-exposure-unchecked"):
                reasons.append(b["adequacy"])
        change = _change(a, b, reasons, issues_a + issues_b)
        rows.append(dict(model=model, requirement=requirement, change=change,
                         baseline_status=a["status"] if a else None,
                         candidate_status=b["status"] if b else None,
                         baseline_adequacy=a["adequacy"] if a else None,
                         candidate_adequacy=b["adequacy"] if b else None,
                         baseline_exposure=a.get("exposure") if a else None,
                         candidate_exposure=b.get("exposure") if b else None,
                         baseline_coverage=_coverage(a), candidate_coverage=_coverage(b),
                         baseline_issues=issues_a, candidate_issues=issues_b,
                         review_reasons=reasons))
        queue.extend(dict(model=model, requirement=requirement, change=change,
                          reason=r, action=ACTIONS[r]) for r in reasons)
    return dict(schema="scout-campaign-diff/1", component=baseline["component"],
                baseline_manifest=baseline["manifest_sha256"],
                candidate_manifest=candidate["manifest_sha256"],
                changes=rows, review_queue=queue,
                scope="Compares recorded evidence; it does not establish implementation equivalence.")
