"""Bounded recoverability hypotheses and frozen branching-time regression checks."""

from collections import deque
from .adapters import auto_profile, fingerprint
from .engine import check_graph, run


def recoverable(g, atom):
    """Independent reverse reachability oracle for AG EF atom."""
    if g["atoms"].get(atom) != "state":
        raise ValueError("recovery requires a state observable")
    rows = g["rows"]
    pred = [[] for _ in rows]
    for i, row in enumerate(rows):
        for edge in row["actions"]:
            pred[edge["to"]].append(i)
    good = {i for i, row in enumerate(rows) if atom in row["truth"]}
    queue = deque(good)
    while queue:
        for p in pred[queue.popleft()]:
            if p not in good:
                good.add(p)
                queue.append(p)
    return good


def evaluate(g, cards, limit):
    if limit < 1:
        raise ValueError("positive product limit required")
    check_graph(g)
    out = []
    for kind in ("recover", "ctlstar"):
        selected = [c for c in cards if c["kind"] == kind]
        jobs = [(c["ast"], ()) for c in selected]
        answers = run(g, jobs, limit=limit, kind=kind)
        for c in selected:
            res = answers[c["ast"], ()]
            if kind == "recover":
                good = recoverable(g, c["ast"])
                expected = "Verified" if len(good) == len(g["rows"]) else "Violated"
                if res["verdict"] not in (expected, "Inconclusive"):
                    raise ValueError("recoverability oracle disagreement")
                res = dict(res, trap_states=len(g["rows"]) - len(good))
            hits = {
                atom: sum(atom in row["truth"] for row in g["rows"])
                for atom in c["observables"]
            }
            out.append(dict(c, result=res, exposure=hits,
                            exercised=all(0 < n < len(g["rows"]) for n in hits.values())))
    return out


def discover(g, profile=None, budget=30, limit=100000):
    """Rank lexically or explicitly identified outcomes, not inferred requirements."""
    check_graph(g)
    if budget < 1:
        raise ValueError("positive branching budget required")
    roles = (profile or auto_profile(g))["roles"]
    active = [
        a for a, k in sorted(g["atoms"].items())
        if k == "state" and 0 < sum(a in r["truth"] for r in g["rows"]) < len(g["rows"])
    ]
    goals = [a for a in active if roles.get(a) in ("outcome", "restore", "durable")]
    guards = [a for a in active if roles.get(a) in ("restore", "start")]
    cards = []

    def add(kind, ast, label, atoms):
        cards.append(dict(id=fingerprint([kind, ast])[:16], kind=kind, ast=ast,
                          formula=label, observables=atoms))

    for a in goals:
        add("recover", a, f"AG EF ({a})", [a])
    for a in guards:
        for b in goals:
            if a != b:
                add("ctlstar", ("forall", ("always", ("implies", a,
                    ("exists", ("eventually", b))))), f"AG ({a} => EF {b})", [a, b])
    # Shared-path eventualities exercise CTL* syntax; this template also has a CTL equivalent.
    for i, a in enumerate(goals):
        for b in goals[i + 1:]:
            add("ctlstar", ("exists", ("and", ("eventually", a), ("eventually", b))),
                f"E(F {a} & F {b})", [a, b])
    return dict(format="scout-branching/1", graph=fingerprint(g), mode=g["mode"],
                atoms=g["atoms"], fairness="none", candidates=len(cards),
                cards=evaluate(g, cards[:budget], limit))


def recheck(g, report, limit=100000):
    if report["format"] != "scout-branching/1" or report["mode"] != g["mode"] or any(
        g["atoms"].get(a) != k for a, k in report["atoms"].items()
    ):
        raise ValueError("branching baseline schema or mode changed")

    def freeze(f):
        return tuple(map(freeze, f)) if isinstance(f, list) else f

    cards = [dict(c, ast=freeze(c["ast"])) for c in report["cards"]]
    if report.get("fairness") != "none" or len({c["id"] for c in cards}) != len(cards):
        raise ValueError("invalid branching assumptions or duplicate cards")
    for c in cards:
        if (c["kind"] not in ("recover", "ctlstar")
                or c["id"] != fingerprint([c["kind"], c["ast"]])[:16]
                or c["result"]["verdict"] not in ("Verified", "Violated", "Inconclusive")
                or type(c["exercised"]) is not bool):
            raise ValueError("invalid branching baseline card")
    new = evaluate(g, cards, limit)
    old = {c["id"]: c for c in cards}
    return dict(format="scout-branching-diff/1", baseline=report["graph"],
                graph=fingerprint(g), cards=new,
                regressions=[c["id"] for c in new if c["result"]["verdict"] == "Violated"
                             and old[c["id"]]["result"]["verdict"] == "Verified"
                             and old[c["id"]]["exercised"]],
                exposure_lost=[c["id"] for c in new if not c["exercised"]
                               and old[c["id"]]["exercised"]],
                inconclusive=[c["id"] for c in new if c["result"]["verdict"] == "Inconclusive"])
