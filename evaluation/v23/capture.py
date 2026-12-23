"""Capture bounded, deterministic implementation histories without merging states."""

from collections import deque
from scout.engine import check_graph


def capture(actions, depth, replay, *, cap=20000):
    """replay(tuple[str]) returns (initial facts, [(event facts, target facts), ...]).

    Run each prefix on a fresh instance. A callable alphabet receives the
    prefix and can restrict the client grammar. All supplied actions must
    be observable, including expected rejections. Preserve every history.
    """
    if type(depth) is not int or depth < 1 or cap < 1:
        raise ValueError("positive depth and capacity required")
    atoms = {}
    if not callable(actions):
        actions = tuple(actions)

    def facts(values, kind):
        if isinstance(values, str):
            raise ValueError("facts must be a collection")
        names = sorted(set(values))
        for name in names:
            if not isinstance(name, str) or not name or atoms.setdefault(name, kind) != kind:
                raise ValueError(f"invalid or ambiguous fact {name!r}")
        return names

    def observe(path):
        initial, history = replay(path)
        trace = [facts(initial, "state")]
        for step, target in history:
            trace.extend([facts(step, "step"), facts(target, "state")])
        if len(trace) != 1 + 2 * len(path):
            raise ValueError(f"incomplete replay at {path}")
        return trace

    root = observe(())
    rows = [dict(truth=root[0], actions=[])]
    queue = deque([(0, (), root)])
    while queue:
        index, path, trace = queue.popleft()
        if len(path) == depth:
            continue
        alphabet = tuple(actions(path) if callable(actions) else actions)
        if len(set(alphabet)) != len(alphabet):
            raise ValueError("duplicate operation")
        for name in alphabet:
            if not isinstance(name, str) or not name or len(rows) >= cap:
                raise ValueError("invalid operation or capture cap exceeded")
            child = path + (name,)
            observed = observe(child)
            if observed[:-2] != trace:
                raise ValueError(f"unstable prefix at {child}")
            rows[index]["actions"].append(dict(name=name, truth=observed[-2], to=len(rows)))
            queue.append((len(rows), child, observed))
            rows.append(dict(truth=observed[-1], actions=[]))
    return check_graph(dict(format="scout/1", mode="Terminal", initial=[0],
                            atoms=atoms, rows=rows))
