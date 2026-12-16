"""Distributed-system extensions: exact Boolean dependencies and availability
of both orders at commuting pairs. Derived from the reference graph only."""

import itertools, re
from collections import Counter, defaultdict
from copy import deepcopy
from .patterns import A, N, I, G, render
from .engine import run
from .contrast import immutable
from .adapters import fingerprint


def joined(xs):
    xs = iter(xs)
    v = next(xs)
    for x in xs:
        v = A(v, x)
    return v


def present(label):
    return "enabled(" + label + ")"


def augment(g):
    g = deepcopy(g)
    for x in list(g["atoms"]):
        if g["atoms"][x] == "step":
            if present(x) in g["atoms"]:
                raise ValueError("reserved atom")
            g["atoms"][present(x)] = "state"
    for r in g["rows"]:
        r["truth"] += sorted({present(x) for a in r["actions"] for x in a["truth"]})
    return g


def infer(g, keys=None):
    def compatible(*names):
        return (
            len({keys[n] for n in names if keys and keys.get(n) and keys[n] != "*"})
            <= 1
        )

    rows = g["rows"]
    U = set(range(len(rows)))
    state = sorted(k for k, v in g["atoms"].items() if v == "state")
    sets = {p: {i for i, r in enumerate(rows) if p in r["truth"]} for p in state}
    probes = [x for x in state if sets[x] and sets[x] != U]
    stem = lambda x: re.sub(r"(?:\d+|\[\d+\])$", "", x)
    # All four input combinations must occur. Exclude masks induced from the
    # same field. Prefer equations spanning independent fields.
    relations = []
    for a, b in itertools.combinations(probes, 2):
        x, y = sets[a], sets[b]
        if not (x - y and y - x and x & y and U - (x | y)):
            continue
        for c in probes:
            if (
                not compatible(a, b, c)
                or sets[c] != x & y
                or len({stem(a), stem(b), stem(c)}) < 3
            ):
                continue
            condition = A(a, b)
            f = G(A(I(c, condition), I(condition, c)))
            relations.append(
                dict(
                    kind="dependency",
                    formula=render(f),
                    ast=f,
                    exposure=c,
                    support=[len(U - (x | y)), len(y - x), len(x - y), len(x & y)],
                    args=[a, b, c],
                )
            )
    # A diamond needs real transitions on both branches to reach the exact
    # same state in opposite orders. A single trace never exposes this.
    outgoing = []
    for r in rows:
        d = defaultdict(set)
        for edge in r["actions"]:
            for tag in edge["truth"]:
                d[tag].add(edge["to"])
        outgoing.append(d)
    pairs = defaultdict(set)
    for i, d in enumerate(outgoing):
        for a, b in itertools.combinations(sorted(d), 2):
            if not compatible(a, b) or d[a] & d[b]:
                continue
            ab = {t for u in d[a] for t in outgoing[u].get(b, ())}
            ba = {t for u in d[b] for t in outgoing[u].get(a, ())}
            if ab & ba:
                pairs[(a, b)].add(i)
    for (a, b), positive in sorted(pairs.items()):
        if positive == U:
            continue
        # Learn a smallest (width <= 3) conjunction matching all and only
        # diamond sources. The generated invariant asks only about enablement.
        literals = [
            (p, sets[p]) if positive <= sets[p] else (N(p), U - sets[p])
            for p in probes
            if compatible(a, b, p) and (not (sets[p] & positive) or positive <= sets[p])
        ]
        rule = next(
            (
                joined(z[0] for z in group)
                for n in (1, 2, 3)
                for group in itertools.combinations(literals, n)
                if compatible(
                    a, b, *(z[0] if isinstance(z[0], str) else z[0][1] for z in group)
                )
                and set.intersection(*(z[1] for z in group)) == positive
            ),
            None,
        )
        if rule is None:
            continue
        f = G(I(rule, A(present(a), present(b))))
        relations.append(
            dict(
                kind="choice",
                formula=render(f),
                ast=f,
                exposure=rule,
                support=len(positive),
                args=[a, b],
            )
        )
    for c in relations:
        c["id"] = fingerprint(c["ast"])[:14]
    return relations


def verify(g, cards):
    graph = augment(g)
    jobs = [
        (f, ())
        for c in cards
        for f in (immutable(c["ast"]), G(N(immutable(c["exposure"]))))
    ]
    res = run(graph, jobs)
    return {
        c["id"]: dict(
            res[jobs[2 * i]],
            cover=res[jobs[2 * i + 1]]["verdict"],
            witness=res[jobs[2 * i + 1]].get("trace"),
        )
        for i, c in enumerate(cards)
    }
