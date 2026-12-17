"""Portable complete graphs and language-neutral trace imports."""

import re, hashlib, json
from collections import Counter
from .engine import check_graph, frontend


def graph(initial, successors, states, steps, mode="Terminal", bound=10000):
    """Construct from an immutable finite model. Refuse partial or unstable rows."""
    ids = {}
    snapshots = []

    def intern(s):
        if s not in ids:
            if len(ids) >= bound:
                raise ValueError("incomplete exploration at state cap")
            ids[s] = len(ids)
            snapshots.append(s)
        return ids[s]

    roots = [intern(s) for s in initial]
    if states.keys() & steps.keys():
        raise ValueError("duplicate atom")

    def row(s):
        out = []
        for a, t in successors(s):
            out.append(
                dict(
                    name=a,
                    to=intern(t),
                    truth=[k for k, f in steps.items() if f(s, a, t)],
                )
            )
        return dict(truth=[k for k, f in states.items() if f(s)], actions=out)

    rows = []
    for s in snapshots:
        r = row(s)
        if row(s) != r:
            raise ValueError("unstable transition or observation")
        rows.append(r)
    return check_graph(
        dict(
            format="scout/1",
            mode=mode,
            initial=roots,
            rows=rows,
            atoms=dict.fromkeys(states, "state") | dict.fromkeys(steps, "step"),
        )
    )


def from_record(record, keep=None, action_groups=None):
    """No condition or outcome is copied from the old query list. Retain
    valuations by stable proposition index, or provide an explicit mapping.
    """
    frontend()
    from inspect_trace import validate

    validate(record)
    req = record["request"]
    if req["version"] != "stateright/1":
        raise ValueError("version")
    if keep is None:
        keep = {
            str(i): n["name"]
            for i, n in enumerate(req["nodes"])
            if n["op"] in ("state", "step")
        }
        counts = Counter(keep.values())
        keep = {i: k if counts[k] == 1 else k + " #" + str(i) for i, k in keep.items()}
    if action_groups is None:
        labels = sorted(set(a["name"] for r in record["rows"] for a in r["actions"]))
        if len(labels) > 48:
            raise ValueError("supply action_groups for more than 48 distinct labels")
        action_groups = {"do " + x: re.escape(x) for x in labels}
    by_id = {int(i): k for i, k in keep.items()}
    atoms = {k: req["nodes"][i]["op"] for i, k in by_id.items()}
    if len(atoms) != len(keep) or atoms.keys() & action_groups.keys():
        raise ValueError("ambiguous names")

    def valuation(obj):
        return [by_id[i] for i in obj["truth"] if i in by_id]

    rows = []
    for r in record["rows"]:
        acts = []
        for a in r["actions"]:
            tags = [
                k for k, pat in action_groups.items() if re.fullmatch(pat, a["name"])
            ]
            acts.append(dict(a, truth=valuation(a) + tags))
        rows.append(dict(truth=valuation(r), actions=acts))
    return check_graph(
        dict(
            format="scout/1",
            mode=req["mode"],
            initial=req["initial"],
            atoms=atoms | dict.fromkeys(action_groups, "step"),
            rows=rows,
        )
    )


def fingerprint(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def auto_profile(g):
    """Heuristic role suggestions, including actions with no domain vocabulary."""
    roles = {}
    for k, v in g["atoms"].items():
        label = re.sub(r"([a-z])([A-Z])", r"\1 \2", k).lower().replace("_", " ")
        role = "event" if v == "step" else "state"
        for typ, pat in [
            ("service", "^work$|^controller$|^service$"),
            ("idle", r"\b(idle|poll|noop|stutter)\b"),
            ("hazard", "corrupt|invalid|conflict|duplicate|error|overflow|stale"),
            ("fault", "fail|crash|partition|lose|loss|drop|stop|timeout"),
            ("restore", "restart|heal|recover|rejoin|repair|resume"),
            (
                "start",
                "request|submit|propose|initiate|send|pending|acquire|prepare|start",
            ),
            ("evidence", "vote|quorum|ready|valid|accept|fund|logged"),
            (
                "outcome",
                "ack|commit|abort|reply|deliver|complete|done|success|appl|report|learn|grant|finish|decid",
            ),
        ]:
            if re.search(pat, label):
                role = typ
                break
        roles[k] = role
    return {
        "roles": roles,
        "fair": [
            k for k, r in roles.items() if r == "service" and g["atoms"][k] == "step"
        ],
        "sources": [
            "Lexical inference only. Review roles, boundaries, keys and service before adoption."
        ],
    }


def quotient(g, classes):
    """Audit a proposed partition of a complete graph before merging states.

    Labels include raw action names, step facts and target classes. This is
    strong labelled bisimulation, not a check of a history projection.
    """
    check_graph(g)
    if len(classes) != len(g["rows"]) or any(type(c) != int or c < 0 for c in classes):
        raise ValueError("one nonnegative integer class per row required")
    ids = {c: i for i, c in enumerate(dict.fromkeys(classes))}
    mapping = [ids[c] for c in classes]
    representatives = {}
    signatures = {}
    for i, row in enumerate(g["rows"]):
        sig = (
            frozenset(row["truth"]),
            frozenset((a["name"], frozenset(a["truth"]), mapping[a["to"]])
                      for a in row["actions"]),
        )
        c = mapping[i]
        if c in signatures and signatures[c] != sig:
            raise ValueError("partition is not observation-preserving bisimulation")
        signatures[c] = sig
        representatives.setdefault(c, row)
    rows = [dict(truth=row["truth"], actions=[
        dict(a, to=mapping[a["to"]]) for a in row["actions"]
    ]) for row in representatives.values()]
    return check_graph(dict(g, initial=list(dict.fromkeys(mapping[i] for i in g["initial"])),
                            rows=rows)), mapping
