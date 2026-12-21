"""Compare contract observations along a replayed control counterexample."""

from . import campaign
from .adapters import fingerprint
from .witness import explain


def _atoms(formula):
    if isinstance(formula, str):
        yield formula
    else:
        for child in formula[1:]:
            yield from _atoms(child)


def _replay(claim, graph, control):
    """Recheck the path without trusting derived annotations."""
    paired = control["triggered_violation"]
    if paired is not None:
        if paired["status"] != "pass":
            return None
        path = paired["trace"]
    else:
        result = control["portable_recheck"]
        if result["verdict"] != "Violated":
            return None
        path = result["trace"]
    raw = {"start": path["start"]}
    for part in ("prefix", "cycle"):
        raw[part] = [{k: hop[k] for k in ("slot", "action", "to")} for hop in path[part]]
    formula = campaign.formula(claim["formula"], graph["atoms"])
    fairness = tuple((term["step"], term["strong"]) for term in claim.get("fairness", []))
    kind = claim.get("kind", "ltl")
    if paired is not None and kind == "ltl":
        formula = ("or", formula, ("always", ("not", claim["trigger"])))
    return explain(graph, (formula, fairness), dict(verdict="Violated", trace=raw), kind=kind)


def check(assessment, baseline_receipt, control_receipt):
    """Use only the exact histories previously verified by assurance.assess."""
    def missing(reason, status="unknown"):
        return dict(status=status, reason=reason, path=[])

    if assessment["flip"] != "pass":
        return missing("No verified baseline and violated control.", assessment["flip"])
    for name, receipt in (("baseline", baseline_receipt), ("control", control_receipt)):
        summary = assessment[name]["fidelity"]
        if summary["status"] != "pass":
            return missing(f"{name} history did not pass.", summary["status"])
        if receipt is None:
            return missing(f"Missing {name} receipt.")
        if fingerprint(receipt) != summary["receipt_sha256"]:
            return missing(f"Changed {name} receipt.", "fail")
    depth = baseline_receipt["depth"]
    if depth != control_receipt["depth"]:
        return missing("History depths differ.")
    claim = assessment["claim"]
    if fingerprint(claim) != assessment["requirement_sha256"]:
        return missing("Changed contract.", "fail")
    try:
        trace = _replay(claim, control_receipt["graph"], assessment["control"])
    except (ValueError, KeyError, TypeError, IndexError):
        return missing("Invalid control counterexample.", "fail")
    if trace is None:
        return missing("No matching control counterexample.")
    relevant = set(_atoms(claim["formula"]))
    left, right = ({tuple(r["path"]): r for r in receipt["histories"]}
                   for receipt in (baseline_receipt, control_receipt))
    path = ()
    hops = [h for h in trace["prefix"] + trace["cycle"] if h["slot"] != -1]
    for i in range(min(len(hops), depth) + 1):
        if i:
            path += (hops[i - 1]["action"],)
        if path not in left or path not in right:
            break
        for field in ("states", "steps"):
            a, b = set(left[path][field]), set(right[path][field])
            changed = sorted((a ^ b) & relevant)
            if changed:
                return dict(status="pass", reason="Contract observation differs on the control path.",
                            path=list(path), field=field, depth=depth,
                            changes={atom: dict(baseline=atom in a, control=atom in b)
                                     for atom in changed})
    return missing("No common measured prefix distinguishes a formula atom on this path.")
