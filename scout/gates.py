"""Conservative promotion of bounded evidence after explicit human review."""

from copy import deepcopy

from .campaign import IDENT, formula, obj, string, validate_digest
from .campaign_diff import _index
from .coverage import variants, structural_warnings


GATE_NAMES = ("fidelity", "determinism", "reachability", "non_vacuity",
              "negative_control", "backend_agreement", "reproducibility", "assumptions")
HUMAN = ("fidelity", "negative_control", "assumptions")
DIGESTS = ("manifest_sha256", "evidence_sha256", "requirement_sha256")


def _reviews(reviews):
    if not isinstance(reviews, list):
        raise ValueError("expected a JSON array of reviews")
    indexed = {}
    for item in reviews:
        obj(item, ("model", "requirement", *DIGESTS, "reviewer", *HUMAN))
        key = string(item["model"]), string(item["requirement"])
        if not all(IDENT.fullmatch(k) for k in key) or key in indexed:
            raise ValueError("invalid or repeated model/requirement pair in reviews")
        for digest in DIGESTS:
            validate_digest(item[digest])
        string(item["reviewer"])
        for gate in HUMAN:
            note = obj(item[gate], ("decision", "evidence"))
            if note["decision"] not in ("accept", "reject"):
                raise ValueError(f"expected accept or reject for {gate}")
            string(note["evidence"])
        indexed[key] = item
    return indexed


def _gate(status, reason):
    return {"status": status, "reason": reason}


def _reachability(cell, audited):
    if not audited:
        return _gate("unknown", "Graph and trigger counts need an evidence audit.")
    if cell["adequacy"] == "unexercised":
        return _gate("fail", "No reachable state or step exercises the trigger.")
    if cell["adequacy"] == "fair-execution-exposure-unchecked" and cell.get("trigger"):
        return _gate("unknown", "Graph exposure does not establish fair-path exposure.")
    if cell["adequacy"] == "trigger-reached" and cell.get("exposure") and cell.get("fairness"):
        result = cell.get("fair_exposure", {})
        if result.get("verdict") == "Violated" and result.get("trace"):
            return _gate("pass", "A replayed fair execution exercises the declared trigger.")
        return _gate("unknown", "A fair trigger witness is required.")
    if cell["adequacy"] == "trigger-reached" and cell.get("exposure"):
        return _gate("pass", "The declared trigger occurs on the reachable graph.")
    if cell.get("trigger") is None and cell.get("exposure") is None:
        return _gate("pass", "Audited nonempty reachable graph. No trigger was declared.")
    return _gate("unknown", "Trigger metadata is incomplete.")


def _sensitivity(cell):
    coverage = cell.get("coverage", {})
    if coverage.get("status") == "vacuous":
        return _gate("fail", "A stronger formula still held after replacing an occurrence.")
    if coverage.get("status") != "sensitive":
        return _gate("unknown", "Run occurrence coverage and resolve inconclusive probes.")
    probes = coverage["probes"]
    # A summary cannot stand in for missing probes. Check paths, polarity
    # and occurrence multiplicity, including repeated uses of the same atom.
    try:
        atoms = {string(p["atom"]) for p in probes}
        ast = formula(cell["formula"], atoms)
        expected = variants(ast)
        for probe, (info, _) in zip(probes, expected, strict=True):
            if (any(probe.get(k) != v for k, v in info.items())
                    or probe["status"] != "sensitive"
                    or probe["result"]["verdict"] != "Violated"
                    or not probe["result"]["trace"]["cycle"]):
                raise ValueError("inconsistent probe")
    except (ValueError, TypeError, KeyError):
        return _gate("fail", "Coverage probes do not support the sensitivity summary.")
    return _gate("pass", "Each single-occurrence strengthening has a counterexample.")


def _non_vacuity(cell, audited):
    if cell["status"] == "Inconclusive" or not audited:
        return _gate("unknown", "A conclusive recorded outcome and audited evidence are needed.")
    result = cell.get("result")
    if not isinstance(result, dict) or result.get("verdict") != cell["status"]:
        return _gate("fail", "The reported verdict is inconsistent with its recorded result.")
    if cell["status"] == "Violated":
        if not cell.get("trace") or not result.get("trace"):
            return _gate("unknown", "Missing replayed counterexample.")
        return _gate("pass", "A replayed counterexample refutes the claim on this model.")
    if cell.get("kind") == "recover":
        # On a nonempty graph, replacing the single goal by false makes
        # AG EF goal false. The independent reverse search must find no traps.
        traps = result.get("trap_states")
        if type(traps) is not int or traps != 0:
            return _gate("unknown", "Recovery needs an independent zero-trap count.")
        return _gate("pass", "Every state can reach the goal. No state could reach false.")
    if cell.get("formula"):
        warning = next(structural_warnings(cell["formula"]), None)
        if warning:
            return _gate("fail", f"Review {warning['issue']} at formula path {warning['path']}.")
    return _sensitivity(cell)


def _agreement(cell, checker):
    _, _, primary, _, secondary = checker
    check = cell.get("cross_check")
    if not check or not secondary or not primary or primary == secondary:
        return _gate("unknown", "Run native and portable checkers with distinct recorded identities.")
    if "Inconclusive" in (cell["status"], check["status"]):
        return _gate("unknown", "One or both checkers are inconclusive.")
    if check["status"] != cell["status"]:
        return _gate("fail", "The recorded checker verdicts disagree.")
    return _gate("pass", "Both checkers returned the same conclusive verdict.")


def assess(ledger, *, reviews, repeated, audited):
    """Return one assessment per cell in input order, leaving raw evidence intact.

    The caller supplies observed rerun and audit outcomes. These booleans are
    trusted observations, never taken from a review file or the ledger itself.
    """
    if type(repeated) is not bool or type(audited) is not bool:
        raise ValueError("expected boolean rerun and audit outcomes")
    reviewed = _reviews(reviews)
    assessments = []
    for key, (cell, checker, issues) in _index(ledger).items():
        review = reviewed.get(key)
        missing = "No human review for this model and requirement."
        if review and (review["manifest_sha256"] != ledger["manifest_sha256"]
                       or any(review[k] != cell.get(k) for k in DIGESTS[1:])):
            review = None
            missing = "Review belongs to a different manifest, evidence or requirement."
        gates = {}
        for name in HUMAN:
            if review is None:
                gates[name] = _gate("unknown", missing)
            else:
                note = review[name]
                gates[name] = _gate("pass" if note["decision"] == "accept" else "fail",
                                    note["evidence"])
        gates["determinism"] = (
            _gate("pass", "A second bounded run reproduced the checked observations.")
            if repeated else _gate("unknown", "No matching rerun was established."))
        gates["reachability"] = _reachability(cell, audited)
        gates["non_vacuity"] = _non_vacuity(cell, audited)
        gates["backend_agreement"] = _agreement(cell, checker)
        if issues:
            gates["reproducibility"] = _gate("fail", "Inconsistent evidence: " + ", ".join(issues))
        elif audited:
            gates["reproducibility"] = _gate("pass", "The evidence audit succeeded.")
        else:
            gates["reproducibility"] = _gate("unknown", "A successful evidence audit is required.")
        passed = all(gates[k]["status"] == "pass" for k in GATE_NAMES)
        row = dict(model=key[0], requirement=key[1], raw_status=cell["status"],
                   status=cell["status"] if passed else "Inconclusive",
                   gates={k: gates[k] for k in GATE_NAMES},
                   evidence_sha256=cell.get("evidence_sha256"),
                   requirement_sha256=cell.get("requirement_sha256"),
                   result=deepcopy(cell.get("result")))
        if review:
            row["reviewer"] = review["reviewer"]
        if "trace" in cell:
            row["trace"] = deepcopy(cell["trace"])
        assessments.append(row)
    return assessments
