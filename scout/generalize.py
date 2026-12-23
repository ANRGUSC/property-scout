"""Discover shared properties from explicit graphs. See docs/generalize.md."""

from collections import Counter, defaultdict
from heapq import nsmallest

from .engine import check_graph
from .patterns import F, G, I, N, X


def suggest(graphs, limit=10):
    """Rank guards and effects exercised in every training configuration."""
    return _discover(graphs, limit, temporal=False)


def responses(graphs, limit=10):
    """Rank strict future responses with observed delay in every graph."""
    return _discover(graphs, limit, temporal=True)


class _Index:
    def __init__(self, graph):
        rows = graph["rows"]
        self.labels = [set(row["truth"]) for row in rows]
        self.active = {i for i, row in enumerate(rows) if row["actions"]}
        self.edges = defaultdict(Counter)
        self.parents = [[] for _ in rows]
        self.degree = []
        for i, row in enumerate(rows):
            self.degree.append(len(row["actions"]) + int(graph["mode"] == "Tlc"))
            for edge in row["actions"]:
                j = edge["to"]
                self.parents[j].append(i)
                for event in set(edge["truth"]):
                    self.edges[event][i, j] += 1

    def inevitable(self, target):
        # Least fixed point of target OR (has successors AND AX target).
        # Terminal sinks outside the target never enter the queue. In Tlc
        # the extra successor is a self-loop, which cannot help add a row.
        remaining = self.degree.copy()
        queue = list(target)
        for j in queue:
            for i in self.parents[j]:
                remaining[i] -= 1
                if not remaining[i] and i not in target:
                    queue.append(i)
        return set(queue)


def _observations(index, atom, events, temporal):
    positive = {i for i, labels in enumerate(index.labels) if atom in labels}
    size = len(index.labels)
    if len(positive) in (0, size):
        return
    active_hits = len(positive & index.active)
    if temporal:
        eventual = {True: index.inevitable(positive),
                    False: index.inevitable(set(range(size)) - positive)}

    for event in events:
        edges = index.edges[event]
        sources = {i for i, j in edges}
        targets = {j for i, j in edges}
        changes = sum(n for (i, j), n in edges.items() if (i in positive) != (j in positive))
        base = dict(sources=len(sources), support=edges.total(), changes=changes)
        for value in (True, False):
            contrast = size - len(positive) if value else len(positive)
            counts = dict(base, contrast_states=contrast)
            # Score using distinct rows, so duplicating an action cannot
            # turn weak evidence into strong evidence.
            opposite = sources - positive if value else sources & positive
            if temporal:
                if not targets <= eventual[value]:
                    continue
                delayed = targets - positive if value else targets & positive
                if delayed:
                    slots = sum(n for (i, j), n in edges.items() if j in delayed)
                    pending = {i for i, j in edges if j in delayed}
                    yield (event, "response", value), dict(counts, delayed=slots), len(pending)
            else:
                if not opposite:
                    other = len(index.active) - active_hits if value else active_hits
                    yield (event, "pre", value), counts, len(sources) * other / len(index.active)
                if changes and (targets <= positive if value else targets.isdisjoint(positive)):
                    yield (event, "next", value), counts, len(opposite)


def _mine(indexes, facts, events, temporal):
    for atom in facts:
        shared = defaultdict(list)
        for index in indexes:
            for key, counts, strength in _observations(index, atom, events, temporal):
                shared[key].append((counts, strength / (counts["sources"] + 1)))
        for (event, phase, value), observations in shared.items():
            if len(observations) != len(indexes):
                continue
            evidence, scores = zip(*observations)
            literal = atom if value else N(atom)
            if phase == "response":
                literal = F(literal)
            consequence = literal if phase == "pre" else X(literal)
            totals = {k: sum(row[k] for row in evidence) for k in evidence[0]}
            candidate = dict(formula=G(I(event, consequence)), trigger=event,
                             phase=phase, atom=atom, value=value,
                             per_graph=list(evidence), **totals)
            rank = (-min(scores), phase == "pre", -min(row["sources"] for row in evidence),
                    -totals["sources"], event, atom, value)
            yield rank, candidate


def _discover(graphs, limit, temporal):
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    graphs = list(graphs)
    if len(graphs) < 2:
        raise ValueError("at least two training graphs are required")
    for graph in graphs:
        check_graph(graph)
    if not limit:
        return []
    indexes = [_Index(g) for g in graphs]
    facts = set.intersection(*[
        {a for a, k in g["atoms"].items() if k == "state"} for g in graphs
    ])
    events = set.intersection(*(set(index.edges) for index in indexes))
    if not events:
        return []

    # Keep repeated implications about a single fact or event for later
    # rounds. An effect and its inverse guard count as the same pair.
    triggers, literals, pairs = Counter(), Counter(), Counter()
    ranked = []
    for rank, item in sorted(_mine(indexes, facts, events, temporal), key=lambda r: r[0]):
        event, atom = item["trigger"], item["atom"]
        literal = (atom, item["phase"], item["value"])
        penalty = triggers[event] + literals[literal] + 2 * pairs[event, atom]
        ranked.append((rank[0] / (1 + penalty), rank, item))
        triggers[event] += 1
        literals[literal] += 1
        pairs[event, atom] += 1
    return [item for _, _, item in nsmallest(limit, ranked)]
