"""Cross-check a deterministic API's full bounded history tree against its Scout graph."""

import json
from collections import deque
from pathlib import Path

from .adapters import fingerprint
from .campaign import obj, read_local, string, validate_graph_packet
from .explore import _encode

SCHEMA = "scout-fidelity/1"
MAX_DEPTH = 128
MAX_PREFIXES = 100_000
MAX_CALLS = 1_000_000
MAX_LABELS = 100_000
MAX_RECEIPT_BYTES = 64 * 1024 * 1024


def _size(value):
    # Match fingerprint's ASCII canonical JSON encoding. The command also
    # limits actual on-disk file size, including any optional whitespace.
    size = len(json.dumps(value, sort_keys=True, separators=(",", ":")))
    if size > MAX_RECEIPT_BYTES:
        raise ValueError("fidelity receipt exceeds 64 MiB")
    return size


def _bound(value, name, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [1, {maximum}]")
    return value


def _labels(items):
    if isinstance(items, (str, bytes, dict)) or not hasattr(items, "__iter__"):
        raise ValueError("expected a collection of distinct names")
    seen = set()
    for item in items:
        if string(item) in seen:
            raise ValueError(f"duplicate name {item!r}")
        if len(seen) >= MAX_LABELS:
            raise ValueError("label cap exceeded")
        seen.add(item)
    return sorted(seen)


def _observe(observe, instance, event=None, steps=()):
    key, states, enabled = observe(instance)
    return _encode(dict(key=key, states=_labels(states), enabled=_labels(enabled),
                        event=event, steps=_labels(steps)))


def measure(exploration, factory, observe, transition, *, depth,
            max_prefixes=MAX_PREFIXES, max_calls=MAX_CALLS):
    """Replay all enabled histories twice, starting fresh on each replay.

    observe(instance) returns (state key, true state names, enabled labels).
    transition(instance, label) mutates and returns (event, true step names).
    Use an independent observer. No graph lookup guides the API traversal.
    An exceeded cap or unstable replay raises ValueError without a receipt.
    """
    _bound(depth, "depth", MAX_DEPTH)
    _bound(max_prefixes, "max_prefixes", MAX_PREFIXES)
    _bound(max_calls, "max_calls", MAX_CALLS)
    graph = json.loads(_encode(exploration.graph))
    snapshots = json.loads(_encode(exploration.snapshots))
    _index(graph, snapshots)
    size = _size([graph, snapshots])
    calls = 0
    captured = {}

    def replay(path):
        nonlocal calls
        instance = factory()
        row = _observe(observe, instance)
        for i, action in enumerate(path):
            if row != captured[path[:i]]:
                raise ValueError(f"unstable replay at {path[:i]!r}")
            if calls >= max_calls:
                raise ValueError("incomplete fidelity check at call cap")
            calls += 1
            event, steps = transition(instance, action)
            row = _observe(observe, instance, event, steps)
        return row

    pending = deque([()])
    histories = []
    while pending:
        path = pending.popleft()
        captured[path] = replay(path)
        if captured[path] != replay(path):
            raise ValueError(f"unstable replay at {path!r}")
        row = json.loads(captured[path])
        record = dict(path=list(path), **row)
        size += _size(record)
        if size > MAX_RECEIPT_BYTES:
            raise ValueError("fidelity receipt exceeds 64 MiB")
        histories.append(record)
        if len(path) < depth:
            if len(histories) + len(pending) + len(row["enabled"]) > max_prefixes:
                raise ValueError("incomplete fidelity check at prefix cap")
            pending.extend((*path, label) for label in row["enabled"])

    data = dict(schema=SCHEMA, graph=graph, snapshots=snapshots,
                depth=depth, histories=histories, calls=calls)
    receipt = dict(**data, sha256=fingerprint(data))
    verify(receipt)
    return receipt


def _index(graph, snapshots):
    if not isinstance(graph, dict) or graph.get("format") != "scout/1":
        raise ValueError("expected a scout/1 graph")
    validate_graph_packet(graph)
    if len(graph["initial"]) != 1:
        raise ValueError("expected one initial state")
    if not isinstance(snapshots, list) or len(snapshots) != len(graph["rows"]):
        raise ValueError("expected one snapshot per graph state")
    keys = list(map(_encode, snapshots))
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate canonical state key")
    for name in graph["atoms"]:
        string(name)
    edges = []
    for row in graph["rows"]:
        _labels(row["truth"])
        _labels(edge["name"] for edge in row["actions"])
        for edge in row["actions"]:
            _labels(edge["truth"])
        edges.append({edge["name"]: edge for edge in row["actions"]})
    return edges


def _check_tree(data):
    """Check topology even after an early distinguishing path."""
    depth = _bound(data["depth"], "depth", MAX_DEPTH)
    histories = data["histories"]
    if not isinstance(histories, list) or not 1 <= len(histories) <= MAX_PREFIXES:
        raise ValueError("invalid history count")
    pending = deque([()])
    calls = 0
    for i, row in enumerate(histories):
        obj(row, ("path", "key", "states", "enabled", "event", "steps"))
        if not pending or row["path"] != list(pending.popleft()):
            raise ValueError(f"missing or out-of-order prefix at index {i}")
        if not i and (row["event"] is not None or row["steps"] != []):
            raise ValueError("initial state has an incoming event or valuation")
        for field in ("states", "enabled", "steps"):
            if row[field] != _labels(row[field]):
                raise ValueError(f"expected sorted {field} names")
        length = len(row["path"])
        calls += 2 * length
        if length < depth:
            if i + 1 + len(pending) + len(row["enabled"]) > len(histories):
                raise ValueError("missing enabled prefixes")
            pending.extend((*row["path"], label) for label in row["enabled"])
    if pending or type(data["calls"]) is not int or calls != data["calls"] or calls > MAX_CALLS:
        raise ValueError("incomplete history or inconsistent call count")


def _compare(graph, snapshots, edges, histories):
    # Pair each observed prefix with the deterministic graph state reached by
    # that exact history. Never deduplicate the histories being checked.
    reached = {}
    first = {}
    targets = {}
    for row in histories:
        path = tuple(row["path"])
        expected = {}
        prior = None
        if path:
            source = targets[path[:-1]]
            label = path[-1]
            edge = edges[source][label]  # parent enabledness already matched
            state = edge["to"]
            expected["steps"] = sorted(edge["truth"])
            # Scout records step atoms but no raw event payloads. Compare the
            # latter against the first full-history visit to this edge.
            prior = first.setdefault((source, label), row)
            expected["event"] = prior["event"]
        else:
            state = graph["initial"][0]
        reached.setdefault(state, row["path"])
        targets[path] = state
        expected.update(key=snapshots[state], states=sorted(graph["rows"][state]["truth"]),
                        enabled=sorted(edges[state]))
        for field, value in expected.items():
            if _encode(row[field]) != _encode(value):
                reference = prior["path"] if prior and field in ("event", "steps") else reached[state]
                mismatch = dict(path=list(path), field=field, expected=value, actual=row[field],
                                state=state, reference=reference if reference != row["path"] else None)
                return len(reached), len(first), mismatch
    return len(reached), len(first), None


def verify(receipt, *, graph_sha256=None):
    """Recompute coverage and the earliest mismatch from saved observations."""
    obj(receipt, ("schema", "graph", "snapshots", "depth", "histories", "calls", "sha256"))
    _encode(receipt)
    _size(receipt)
    if receipt["schema"] != SCHEMA:
        raise ValueError("unsupported fidelity receipt schema")
    if receipt["sha256"] != fingerprint({k: v for k, v in receipt.items() if k != "sha256"}):
        raise ValueError("fidelity receipt checksum mismatch")
    graph = receipt["graph"]
    digest = fingerprint(graph)
    if graph_sha256 is not None and digest != graph_sha256:
        raise ValueError("fidelity receipt graph digest mismatch")
    snapshots = receipt["snapshots"]
    edges = _index(graph, snapshots)
    _check_tree(receipt)
    histories = receipt["histories"]
    states_seen, edges_seen, mismatch = _compare(graph, snapshots, edges, histories)
    total_edges = sum(map(len, edges))
    all_states = states_seen == len(edges)
    all_edges = edges_seen == total_edges
    status = "fail" if mismatch else "pass" if all_states and all_edges else "unknown"
    return dict(status=status, graph_sha256=digest, depth=receipt["depth"],
                prefixes=len(histories), transitions=len(histories) - 1, calls=receipt["calls"],
                graph_states=len(edges), states_reached=states_seen, all_states=all_states,
                graph_edges=total_edges, edges_reached=edges_seen, all_edges=all_edges,
                mismatch=mismatch)


COMMANDS = {"fidelity": "Check a bounded full-history receipt offline"}


def register(sub):
    p = sub.add_parser("fidelity", help=COMMANDS["fidelity"])
    p.add_argument("receipt", type=Path)
    p.add_argument("--graph-sha256", help="require this canonical graph digest")
    p.add_argument("-o", "--output", type=Path)


def dispatch(a, parser):
    try:
        path = a.receipt.resolve()
        summary = verify(read_local(path.parent, path.name), graph_sha256=a.graph_sha256)
        rendered = json.dumps(summary, indent=2, sort_keys=True)
        if a.output:
            if a.output.resolve() == path or (a.output.exists() and a.output.samefile(path)):
                raise ValueError("cannot overwrite fidelity receipt")
            a.output.parent.mkdir(parents=True, exist_ok=True)
            a.output.write_text(rendered + "\n", encoding="utf-8")
        else:
            print(rendered)
        return 0 if summary["status"] == "pass" else 1
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
