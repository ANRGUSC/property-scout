"""Build explicit graphs by replaying a deterministic, mutable Python API."""

from dataclasses import dataclass
import json

from .engine import check_graph


@dataclass
class Exploration:
    """Only graph is sent to Scout. The other fields support local inspection."""

    graph: dict
    snapshots: list
    paths: list[tuple[str, ...]]
    calls: int


@dataclass(frozen=True)
class _Edge:
    action: str
    event: str
    target: str
    truth: tuple[str, ...]


def _encode(value):
    # No coercions such as 1 -> "1" in object keys, tuple -> list, or NaN.
    def validate(v):
        if type(v) is dict and all(type(k) is str for k in v):
            for item in v.values():
                validate(item)
        elif type(v) is list:
            for item in v:
                validate(item)
        elif v is not None and type(v) not in (str, int, bool):
            raise ValueError("use JSON arrays, string-keyed objects, strings, integers, booleans or null")

    validate(value)
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    encoded.encode("utf-8")  # Reject unpaired or explicit surrogate code points.
    return encoded


def _name(label):
    if type(label) is not str or not label.strip():
        raise ValueError("actions and atoms need nonempty string names")
    return label


def _truth(predicates, *encoded):
    truth = []
    for name, test in predicates:
        # Give each observer its own detached copy.
        result = test(*(json.loads(arg) for arg in encoded))
        if type(result) is not bool:
            raise ValueError(f"atom {name!r} must return a bool")
        if result:
            truth.append(name)
    return tuple(truth)


def explore(factory, actions, step, snapshot, *, states, steps, mode="Terminal",
            max_states=10_000, max_edges=100_000, max_calls=1_000_000):
    """Replay a bounded deterministic API and return a complete Exploration.

    factory() creates a fresh object. snapshot(obj) captures its complete state.
    actions(state) lists distinct enabled labels. step(obj, label) mutates the
    object and returns an event. Use JSON values for snapshots and events.
    states maps names to predicates on snapshots. steps maps names to predicates
    on (before, label, event, after). See docs/explore.md for assumptions.
    """
    for limit in (max_states, max_edges, max_calls):
        if type(limit) is not int or limit < 1:
            raise ValueError("exploration limits must be positive integers")
    if mode not in ("Terminal", "Tlc"):
        raise ValueError("unknown graph mode")
    if states.keys() & steps.keys() or not (states or steps):
        raise ValueError("declare distinct state and step atoms, at least one total")
    state_tests = sorted((_name(k), fn) for k, fn in states.items())
    step_tests = sorted((_name(k), fn) for k, fn in steps.items())
    atoms = {name: "state" for name, _ in state_tests}
    atoms.update({name: "step" for name, _ in step_tests})
    calls = 0

    def invoke(obj, label):
        nonlocal calls
        if calls >= max_calls:
            raise ValueError("incomplete exploration at call cap")
        calls += 1
        event = _encode(step(obj, label))
        return event, _encode(snapshot(obj))

    root = _encode(snapshot(factory()))

    def restore(path):
        obj = factory()
        if _encode(snapshot(obj)) != root:
            raise ValueError("unstable initial snapshot")
        for edge in path:
            if invoke(obj, edge.action) != (edge.event, edge.target):
                raise ValueError(f"unstable replay at action {edge.action!r}")
        return obj

    def row(path, remaining):
        key = path[-1].target if path else root
        labels = set()
        enabled = actions(json.loads(key))
        if isinstance(enabled, str):
            raise ValueError("expected a collection of action labels")
        for label in enabled:
            if _name(label) in labels:
                raise ValueError(f"duplicate action {label!r}")
            if len(labels) >= remaining:
                raise ValueError("incomplete exploration at edge cap")
            labels.add(label)
        outgoing = []
        for label in sorted(labels):
            event, target = invoke(restore(path), label)
            truth = _truth(step_tests, key, _encode(label), event, target)
            outgoing.append(_Edge(label, event, target, truth))
        return _truth(state_tests, key), outgoing

    # Keep the first (shortest) history for each full snapshot. Match all
    # visible outputs on a second run, including events that no atom uses.
    ids = {root: 0}
    histories = [()]
    observed = []
    remaining = max_edges
    for i, path in enumerate(histories):
        first = row(path, remaining)
        if row(path, remaining) != first:
            raise ValueError(f"unstable transition or observation at state {i}")
        observed.append(first)
        remaining -= len(first[1])
        for edge in first[1]:
            if edge.target not in ids:
                if len(ids) >= max_states:
                    raise ValueError("incomplete exploration at state cap")
                ids[edge.target] = len(ids)
                histories.append((*path, edge))

    # Re-enter each state along every incoming edge from a canonical history.
    # A hidden field can change future behavior even if the snapshot matches.
    # This is a one-step diagnostic, not a proof of snapshot completeness.
    restore(())
    rows = []
    for i, (truth, outgoing) in enumerate(observed):
        links = []
        for edge in outgoing:
            j = ids[edge.target]
            via = (*histories[i], edge)
            if via != histories[j] and row(via, max_edges) != observed[j]:
                raise ValueError(
                    f"snapshot conflict or unstable replay entering state {j} "
                    f"from state {i} via {edge.action!r}"
                )
            links.append(dict(name=edge.action, to=j, truth=list(edge.truth)))
        rows.append(dict(truth=list(truth), actions=links))

    packet = check_graph(dict(format="scout/1", mode=mode, initial=[0], atoms=atoms, rows=rows))
    return Exploration(packet, [json.loads(key) for key in ids],
                       [tuple(e.action for e in path) for path in histories], calls)
