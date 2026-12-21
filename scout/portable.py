"""Explicit-state campaign checker. See docs/portable.md for semantics and limits."""

from collections import deque
from time import monotonic

from .engine import check_graph


class _Abstain(Exception):
    pass


def _compile(formula, atoms, fair):
    """Assign bottom-up IDs. A negative ID asks for the negated subformula."""
    nodes = [None]
    ids = {}

    def visit(f):
        if f in ids:
            return ids[f]
        if isinstance(f, str):
            if f not in atoms:
                raise ValueError(f"unknown observable: {f}")
            node = ("atom", f)
        else:
            if not isinstance(f, tuple) or not f:
                raise _Abstain("unsupported formula")
            op, *args = f
            if op in ("not", "always", "eventually", "next") and len(args) == 1:
                node = (op, visit(args[0]))
            elif op in ("and", "or", "implies", "until", "weak_until") and len(args) == 2:
                node = (op, visit(args[0]), visit(args[1]))
            else:
                raise _Abstain(f"unsupported operator or arity: {op}")
        ids[f] = len(nodes)
        nodes.append(node)
        return ids[f]

    # Encode fairness as an antecedent for each assumption. Enabledness
    # has its own node type, so no user-supplied atom can shadow this fact.
    def emit(*node):
        nodes.append(node)
        return len(nodes) - 1

    root = visit(formula)
    for step, strong in fair:
        if atoms.get(step) != "step" or type(strong) is not bool:
            raise ValueError("fairness requires a step atom and boolean strength")
        enabled = emit("enabled", step)
        if strong:
            premise = emit("always", emit("eventually", enabled))
        else:
            premise = emit("eventually", emit("always", enabled))
        recurring = emit("always", emit("eventually", visit(step)))
        assumption = emit("implies", premise, recurring)
        root = emit("implies", assumption, root)
    return nodes, root


def _successors(nodes, pending, truth, enabled, cursor, budget):
    """One tableau step. Each branch is a conjunction now and at the next step.

    Expand parents first, so all references to a child at this position are
    combined before it is expanded. Track postponed least fixed points only.
    """
    work = [(pending, frozenset(), 0)]
    while work:
        budget.expand()
        now, future, delayed = work.pop()
        if not now:
            # The cursor asks for the next least fixed point to be absent
            # or discharged. Crossing the end marks an accepting transition.
            waiting = delayed >> cursor
            if waiting:
                target = cursor + (waiting & -waiting).bit_length() - 1
                yield future, target, False
            else:
                yield future, 0, True
            continue
        term = max(now, key=abs)
        if -term in now:
            continue
        rest = now - {term}
        positive = term > 0
        op, a, *args = nodes[abs(term)]
        if op in ("atom", "enabled"):
            facts = truth if op == "atom" else enabled
            if (a in facts) == positive:
                work.append((rest, future, delayed))
            continue
        if not positive:
            a = -a
        if args:
            b = args[0] if positive else -args[0]
        if op == "not":
            work.append((rest | {-a}, future, delayed))
        elif op == "next":
            work.append((rest, future | {a}, delayed))
        elif op in ("and", "or", "implies"):
            if op == "implies":
                a = -a
            if (op == "and") == positive:
                work.append((rest | {a, b}, future, delayed))
            else:
                work.append((rest | {b}, future, delayed))
                work.append((rest | {a}, future, delayed))
        elif op in ("eventually", "always"):
            if (op == "eventually") == positive:
                work.append((rest, future | {term}, delayed | (1 << abs(term))))
                work.append((rest | {a}, future, delayed))
            else:
                work.append((rest | {a}, future | {term}, delayed))
        else:
            # U and W unfold as b or (a and X self). Their duals unfold
            # as !b and (!a or X self). U and !W must eventually finish.
            if (op == "until") == positive:
                delayed_next = delayed | (1 << abs(term))
            else:
                delayed_next = delayed
            if positive:
                work.append((rest | {a}, future | {term}, delayed_next))
                work.append((rest | {b}, future, delayed))
            else:
                work.append((rest | {b}, future | {term}, delayed_next))
                work.append((rest | {a, b}, future, delayed))


class _Budget:
    def __init__(self, limit, deadline):
        self.deadline = deadline
        self.nodes = limit
        self.edges = 5 * limit
        self.expansions = 64 * limit

    def check(self):
        if monotonic() >= self.deadline:
            raise _Abstain("portable checker timed out")

    def node(self):
        self.check()
        self.nodes -= 1
        if self.nodes < 0:
            raise _Abstain("portable node limit exceeded")

    def edge(self):
        self.edges -= 1
        if self.edges < 0:
            raise _Abstain("portable edge limit exceeded")

    def expand(self):
        self.expansions -= 1
        if self.expansions < 0:
            raise _Abstain("portable tableau expansion limit exceeded")
        if self.expansions % 256 == 0:
            self.check()


def _path(parents, target):
    hops = []
    while parents[target] is not None:
        target, hop = parents[target]
        hops.append(hop)
    return target, list(reversed(hops))


def _components(edges, budget):
    """Iterative Kosaraju decomposition, including graphs deeper than Python's stack."""
    incoming = [[] for _ in edges]
    seen = set()
    order = []
    for root in range(len(edges)):
        if root in seen:
            continue
        stack = [(root, iter(edges[root]))]
        seen.add(root)
        while stack:
            budget.check()
            src, arcs = stack[-1]
            arc = next(arcs, None)
            if arc is None:
                order.append(src)
                stack.pop()
                continue
            dst = arc[0]
            incoming[dst].append(src)
            if dst not in seen:
                seen.add(dst)
                stack.append((dst, iter(edges[dst])))
    component = {}
    for root in reversed(order):
        if root in component:
            continue
        todo = [root]
        component[root] = root
        while todo:
            budget.check()
            for src in incoming[todo.pop()]:
                if src not in component:
                    component[src] = root
                    todo.append(src)
    return component


def _cycle(edges, component, src, dst, hop, budget):
    """Close an accepting edge along a shortest return path in its component."""
    parents = {dst: None}
    todo = deque([dst])
    while src not in parents:
        budget.check()
        node = todo.popleft()
        for neighbor, step, _ in edges[node]:
            if neighbor not in parents and component[neighbor] == component[src]:
                parents[neighbor] = node, step
                todo.append(neighbor)
    return [hop] + _path(parents, src)[1]


def _actions(graph, state):
    row = graph["rows"][state]
    truth = set(row["truth"])
    for slot, action in enumerate(row["actions"]):
        yield dict(slot=slot, action=action["name"], to=action["to"]), truth.union(action["truth"])
    if not row["actions"] or graph["mode"] == "Tlc":
        yield dict(slot=-1, action="", to=state), truth


def _local_invariant(graph, nodes, root, budget):
    """Prove G(predicate) directly or defer the entire decision to the tableau."""
    if nodes[root][0] != "always":
        return False
    branches, next_count = 1, 0
    for i in range(1, root):
        if i % 256 == 0:
            budget.check()
        op, arg = nodes[i][:2]
        if op == "next":
            child = nodes[arg]
            if child[0] != "atom" or graph["atoms"][child[1]] != "state":
                return False
            next_count += 1
        elif op in ("and", "or", "implies"):
            # Descending ID expansion visits each distinct operator at
            # most once on a branch, even for shared subexpressions.
            branches *= 2
            if branches > budget.expansions:
                return False
        elif op not in ("atom", "not"):
            return False

    # Bound the original product on a passing invariant. Each row has at
    # most two pending -G nodes (initial and postponed cursor positions).
    # Apart from postponement, only next literals can survive one step.
    # Each such conjunction must fail at its destination, producing no
    # further edges. Count every occurrence as a separate product node.
    rows = graph["rows"]
    edge_count = max_degree = 0
    for row in rows:
        budget.check()
        degree = len(row["actions"])
        degree += int(not degree or graph["mode"] == "Tlc")
        edge_count += degree
        max_degree = max(max_degree, degree)
    pending = 2 * edge_count * branches if next_count else 0
    work = 2 * edge_count * (2 + root * branches) + pending * max_degree * (1 + next_count)
    if (2 * len(rows) + pending > budget.nodes or 2 * edge_count + pending > budget.edges
            or work > budget.expansions):
        return False

    values = [False] * root
    for state in range(len(rows)):
        for hop, truth in _actions(graph, state):
            budget.check()
            after = rows[hop["to"]]["truth"]
            for i in range(1, root):
                if i % 256 == 0:
                    budget.check()
                node = nodes[i]
                op, arg = node[0], node[1]
                if op == "atom":
                    values[i] = arg in truth
                elif op == "next":
                    values[i] = nodes[arg][1] in after
                elif op == "not":
                    values[i] = not values[arg]
                elif op == "and":
                    values[i] = values[arg] and values[node[2]]
                elif op == "or":
                    values[i] = values[arg] or values[node[2]]
                elif op == "implies":
                    values[i] = not values[arg] or values[node[2]]
            if not values[nodes[root][1]]:
                return False
    return True


# Per-formula only. The tableau depends on enabledness and truth of the
# referenced atoms, not on the other observations or destination row.
_CACHE_SIZE = 512


def _steps(nodes, budget):
    relevant = {node[1] for node in nodes[1:] if node[0] in ("atom", "enabled")}
    cache = {}

    def advance(pending, truth, enabled, cursor):
        key = (pending, cursor, frozenset(relevant.intersection(truth)),
               frozenset(relevant.intersection(enabled)) if enabled else None)
        cached = cache.get(key)
        if cached is not None:
            cost, outcomes = cached
            # When resources are tight, execute normally. This preserves
            # the ordering of expansion, node and edge limit failures.
            if (budget.expansions >= cost and budget.nodes >= len(outcomes)
                    and budget.edges >= len(outcomes)):
                budget.check()
                budget.expansions -= cost
                yield from outcomes
                return
        before = budget.expansions
        keep = cached is None and len(cache) < _CACHE_SIZE and len(pending) <= 32
        saved = []
        for outcome in _successors(nodes, pending, truth, enabled, cursor, budget):
            if keep:
                if len(saved) < 16 and len(outcome[0]) <= 32:
                    saved.append(outcome)
                else:
                    keep = False
            yield outcome
        if keep:
            cache[key] = (before - budget.expansions, tuple(saved))
    return advance


def _ltl(graph, formula, fair, budget):
    nodes, root = _compile(formula, graph["atoms"], fair)
    if not fair and _local_invariant(graph, nodes, root, budget):
        return None
    advance = _steps(nodes, budget)
    # Reachable part of the graph x negated-formula Büchi product.
    states, edges, parents = [], [], []
    index = {}

    def add(key, parent):
        if key not in index:
            budget.node()
            index[key] = len(states)
            states.append(key)
            edges.append([])
            parents.append(parent)
        return index[key]

    for state in graph["initial"]:
        add((state, frozenset({-root}), 0), None)
    # The list grows in BFS order. Each product node gets one predecessor.
    for src, (state, pending, cursor) in enumerate(states):
        budget.check()
        enabled = set()
        if fair:
            for action in graph["rows"][state]["actions"]:
                enabled.update(action["truth"])
        for hop, truth in _actions(graph, state):
            successors = advance(pending, truth, enabled, cursor)
            for future, target, accepting in successors:
                budget.edge()
                dst = add((hop["to"], future, target), (src, hop))
                edges[src].append((dst, hop, accepting))

    component = _components(edges, budget)
    for src, arcs in enumerate(edges):
        budget.check()
        for dst, hop, accepting in arcs:
            if accepting and component[src] == component[dst]:
                first, prefix = _path(parents, src)
                cycle = _cycle(edges, component, src, dst, hop, budget)
                return dict(start=states[first][0], prefix=prefix, cycle=cycle)
    return None


def _recover(graph, goal, budget):
    if not isinstance(goal, str) or graph["atoms"].get(goal) != "state":
        raise _Abstain("recover requires one state atom")
    # Compute the states with a finite path to the goal. Implicit self
    # loops cannot change this set. All rows are reachable by check_graph.
    incoming = []
    for _ in graph["rows"]:
        budget.node()
        incoming.append([])
    good = set()
    for state, row in enumerate(graph["rows"]):
        budget.check()
        if goal in row["truth"]:
            good.add(state)
        for action in row["actions"]:
            budget.edge()
            incoming[action["to"]].append(state)
    todo = deque(good)
    while todo:
        budget.check()
        for src in incoming[todo.popleft()]:
            if src not in good:
                good.add(src)
                todo.append(src)
    if len(good) == len(incoming):
        return None
    parents = dict.fromkeys(graph["initial"])
    todo = deque(parents)
    while todo:
        budget.check()
        src = todo.popleft()
        if src not in good:
            start, prefix = _path(parents, src)
            return dict(start=start, prefix=prefix, cycle=[])
        for slot, action in enumerate(graph["rows"][src]["actions"]):
            dst = action["to"]
            if dst not in parents:
                parents[dst] = src, dict(slot=slot, action=action["name"], to=dst)
                todo.append(dst)
    raise AssertionError("unreachable graph row")


def run(g, jobs, limit=100000, seconds=90, *, kind="ltl"):
    """Check universal LTL with optional action fairness or AG EF goal on an explicit graph."""
    if limit < 1 or seconds <= 0:
        raise ValueError("positive model resource limits required")
    deadline = monotonic() + seconds
    check_graph(g)
    answers = {}
    for job in dict.fromkeys(jobs):
        formula, fair = job
        budget = _Budget(limit, deadline)
        try:
            budget.check()
            if kind == "ltl":
                trace = _ltl(g, formula, fair, budget)
            elif kind == "recover":
                if fair:
                    raise _Abstain("recover does not accept fairness assumptions")
                trace = _recover(g, formula, budget)
            else:
                raise _Abstain(f"unsupported query kind: {kind}")
            budget.check()
            if trace is None:
                answers[job] = dict(verdict="Verified")
            else:
                answers[job] = dict(verdict="Violated", trace=trace)
        except _Abstain as exc:
            answers[job] = dict(verdict="Inconclusive", reason=str(exc))
    return answers
