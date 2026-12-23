"""Infer candidate event guards and effects from one explicit graph."""

from collections import Counter

from .engine import check_graph
from .patterns import G, I, N, X


_MAX_FACTS = 64
_MAX_EVENTS = 64


def suggest(graph, limit=10):
    """Return at most limit ranked hypotheses. See docs/induction.md."""
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    check_graph(graph)
    if not limit:
        return []

    rows = graph["rows"]
    hits = Counter()
    support = Counter()
    for row in rows:
        hits.update(set(row["truth"]))
        for edge in row["actions"]:
            support.update(set(edge["truth"]))

    # Keep facts that divide the rows, and events with the most observations.
    balance = {a: min(n, len(rows) - n) for a, n in hits.items() if n < len(rows)}
    facts = sorted(balance, key=lambda a: (-balance[a], a))[:_MAX_FACTS]
    events = sorted(support, key=lambda e: (-support[e], e))[:_MAX_EVENTS]
    if not facts or not events:
        return []

    # Count both endpoints for every real edge. Parallel slots are separate
    # observations, but duplicates in the labels of one slot are not.
    selected = set(facts)
    labels = [selected.intersection(row["truth"]) for row in rows]
    before = {e: Counter() for e in events}
    after = {e: Counter() for e in events}
    sources = Counter()
    for i, row in enumerate(rows):
        seen = set()
        for edge in row["actions"]:
            for e in set(edge["truth"]):
                if e in before:
                    seen.add(e)
                    before[e].update(labels[i])
                    after[e].update(labels[edge["to"]])
        sources.update(seen)

    groups = []
    for event in events:
        count = support[event]
        candidates = []
        for atom in facts:
            pre, post = before[event][atom], after[event][atom]
            # If one endpoint is constant, the absolute difference in
            # positive counts is exactly the number of changes.
            changes = abs(pre - post)
            for phase, positives in (("next", post), ("pre", pre)):
                if positives not in (0, count):
                    continue
                if phase == "next" and not changes:
                    # Prefer a guard to repeating the same literal as an effect.
                    continue
                value = bool(positives)
                literal = atom if value else N(atom)
                consequence = X(literal) if phase == "next" else literal
                candidates.append(dict(
                    formula=G(I(event, consequence)), trigger=event,
                    atom=atom, phase=phase, value=value, support=count,
                    sources=sources[event], changes=changes,
                    contrast_states=len(rows) - hits[atom] if value else hits[atom],
                ))
        # Round robin in rank order so one trigger cannot crowd out others.
        groups.extend(enumerate(sorted(candidates, key=_rank)))
    groups.sort(key=lambda pair: (pair[0], _rank(pair[1])))
    return [candidate for _, candidate in groups[:limit]]


def _rank(candidate):
    return (-candidate["changes"], -candidate["sources"],
            -candidate["contrast_states"], -candidate["support"],
            candidate["phase"] != "next", candidate["trigger"], candidate["atom"])
