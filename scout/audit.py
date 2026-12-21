"""Rebind a saved campaign to its approved inputs and replay its violations."""

import json
from collections import Counter

from . import campaign, coverage
from .adapters import fingerprint
from .campaign_diff import VERDICTS, _index
from .witness import explain


_encode = json.JSONEncoder(sort_keys=True, allow_nan=False).encode


def _expect(label, obj, **fields):
    for key, expected in fields.items():
        if key not in obj:
            raise ValueError(f"{label}: missing or mismatched {key}")
        value = obj[key]
        # Most fields are scalar. Require exact types (True == 1 in Python).
        # Keep canonical comparison for nested data and non-finite rejection.
        if type(value) is type(expected) and type(value) in (str, int, bool, type(None)):
            if value == expected:
                continue
        if _encode(value) != _encode(expected):
            raise ValueError(f"{label}: missing or mismatched {key}")


def _outcome(label, result, *, recovery=False):
    if not isinstance(result, dict) or result.get("verdict") not in VERDICTS:
        raise ValueError(f"{label}: invalid result")
    verdict = result["verdict"]
    fields = {"verdict"}
    if recovery:
        fields.add("trap_states")
    if verdict == "Violated":
        fields.add("trace")
    if verdict == "Inconclusive":
        fields.add("reason")
        campaign.string(result.get("reason"))
    if set(result) != fields:
        raise ValueError(f"{label}: unexpected result fields")
    return verdict


def _check_result(label, graph, job, kind, cell, legacy):
    result = cell["result"]
    verdict = _outcome(label, result, recovery=kind == "recover")
    if kind == "recover":
        traps = campaign.recovery_oracle(graph, job[0])
        _expect(label, result, trap_states=traps)
        expected = "Violated" if traps else "Verified"
        if verdict not in ("Inconclusive", expected):
            raise ValueError(f"{label}: inconsistent recovery verdict")

    if verdict == "Violated":
        annotated = explain(graph, job, result, kind=kind)
        if not legacy:
            _expect(label, cell, trace=annotated)
    elif "trace" in cell:
        raise ValueError(f"{label}: unexpected trace")

    if "cross_check" in cell:
        extra = cell["cross_check"]
        second = dict(verdict=extra["status"],
                      **{k: extra[k] for k in ("trace", "reason") if k in extra})
        other = _outcome(label, second)
        if kind == "recover" and other not in ("Inconclusive", expected):
            raise ValueError(f"{label}: inconsistent cross-check recovery verdict")
        checked = campaign.independent_result(graph, kind, job, result, second,
                                              extra["engine_sha256"])
        _expect(label, cell, cross_check=checked)
        return int(other == "Violated")
    return 0


def _check_coverage(label, graph, job, kind, cell):
    if kind != "ltl" or cell["status"] != "Verified":
        _expect(label, cell, coverage=dict(status="not-applicable", probes=[]))
        return 0
    probes = cell["coverage"]["probes"]

    def recorded(_, queries):
        # For one job, changing different leaf positions produces distinct
        # queries in occurrence order. Bind each answer once, then let measure
        # replay it and reconstruct all metadata for the exact comparison below.
        if len(probes) != len(queries):
            raise ValueError(f"{label}: coverage probes changed")
        answers = {}
        for probe, query in zip(probes, queries, strict=True):
            if not isinstance(probe, dict):
                raise ValueError(f"{label}: invalid coverage probes")
            _outcome(label, probe.get("result"))
            answers[query] = probe["result"]
        return answers

    checked = coverage.measure(graph, [job], recorded)
    _expect(label, cell, coverage=checked[job])
    return sum(probe["result"]["verdict"] == "Violated" for probe in probes)


def audit(manifest_path, ledger, approved, *, _snapshot=None):
    """Check primary evidence consistency without invoking a model checker."""
    manifest, planned = campaign.plan(manifest_path, approved, _snapshot=_snapshot)
    rows = _index(ledger)
    _expect("campaign", ledger, component=manifest["component"],
            manifest_sha256=_snapshot.digest if _snapshot is not None else fingerprint(manifest))
    expected = {(name, check[0]) for name, *_, checks in planned for check in checks}
    if rows.keys() != expected:
        raise ValueError("ledger must cover exactly the approved model/requirement pairs")

    cells = ledger["cells"]
    # Older native campaigns recorded the claim digest but omitted the AST
    # and the reconstructed trace. Never accept a mix of old and new cells.
    details = {"kind", "formula", "trigger", "fairness", "trace", "coverage", "cross_check"}
    legacy = ledger["backend"] != "portable" and all(details.isdisjoint(c) for c in cells)
    for option in ("coverage", "cross_check"):
        if len({option in c for c in cells}) != 1:
            raise ValueError(f"incomplete {option} evidence")
    if len({checker[4] for _, checker, _ in rows.values()}) != 1:
        raise ValueError("inconsistent portable cross-check digest")
    labels = {checker[1] for _, checker, _ in rows.values()}
    if "portable" in labels and len(labels) > 1:
        raise ValueError("inconsistent primary checker")
    _expect("campaign", ledger, backend=next(iter(labels)) if len(labels) == 1 else "mixed")
    kinds = {checker[0] for _, checker, _ in rows.values()}
    if "engines" in ledger:
        if ledger["engines"].keys() != kinds:
            raise ValueError("inconsistent engine kinds")
        _expect("campaign", ledger, engine_sha256=ledger["engines"].get("ltl"))
    elif not legacy:
        raise ValueError("missing checker fingerprints")

    cross_replays = probe_replays = exposure_replays = 0
    for model, spec, bounds, revision, graph, checks in planned:
        graph_sha = fingerprint(graph)
        for key, req, kind, job, exposure, adequacy in checks:
            label = f"{model}/{key}"
            cell, checker, issues = rows[model, key]
            if issues:
                raise ValueError(f"{label}: inconsistent evidence in {', '.join(issues)}")
            if checker[0] != kind:
                raise ValueError(f"{label}: wrong query kind")
            # Earlier ledgers marked even untriggered fair claims as unchecked.
            if (job[1] and exposure is None
                    and cell["adequacy"] == "fair-execution-exposure-unchecked"):
                adequacy = cell["adequacy"]
            if "fair_exposure" in cell:
                if not (job[1] and exposure and "coverage" in cell):
                    raise ValueError(f"{label}: unexpected fair exposure check")
                evidence = cell["fair_exposure"]
                outcome = _outcome(label, evidence)
                if outcome == "Violated":
                    explain(graph, campaign.absence_query(req["trigger"], job[1]), evidence)
                    adequacy = "trigger-reached"
                    exposure_replays += 1
                elif outcome != "Inconclusive":
                    raise ValueError(f"{label}: inconsistent fair exposure verdict")
            _expect(label, cell, requirement_sha256=fingerprint(req), reference=req["reference"],
                    statement=req["statement"], revision=revision, bounds=bounds,
                    termination_mode=graph["mode"], graph_sha256=graph_sha,
                    graph_states=len(graph["rows"]), evidence_sha256=spec["sha256"],
                    exposure=exposure, adequacy=adequacy)
            dimensions = {axis: spec[axis] for axis in campaign.DIMENSIONS if axis in spec}
            if {axis: cell[axis] for axis in campaign.DIMENSIONS if axis in cell} != dimensions:
                raise ValueError(f"{label}: inconsistent model dimensions")
            if not legacy:
                _expect(label, cell, backend=checker[1], kind=kind, formula=req["formula"],
                        trigger=req.get("trigger"), fairness=req.get("fairness", []))
            cross_replays += _check_result(label, graph, job, kind, cell, legacy)
            if "coverage" in cell:
                probe_replays += _check_coverage(label, graph, job, kind, cell)

    _expect("campaign", ledger, comparisons=list(campaign.compare_models(cells)),
            review_queue=campaign.review_queue(cells))
    counts = Counter(c["status"] for c in cells)
    return dict(schema="scout-campaign-audit/1", component=manifest["component"],
                manifest_sha256=ledger["manifest_sha256"], ledger_sha256=fingerprint(ledger),
                legacy=legacy, fair_exposures_replayed=exposure_replays, models=[m[0] for m in planned], cells=len(cells),
                verdicts={v: counts[v] for v in VERDICTS}, violations_replayed=counts["Violated"],
                coverage_violations_replayed=probe_replays,
                cross_check_violations_replayed=cross_replays,
                scope="Checked input digests, claims, exposure, recovery counts, summaries "
                      "and recorded counterexamples, including any probes and cross-checks. "
                      "No checker was run. This does not authenticate positive verdicts, "
                      "engine identity, execution limits or source fidelity.")
