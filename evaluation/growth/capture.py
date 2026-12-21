"""Capture the observable lengths of a bounded deque with one item value."""

from collections import deque


def _observe(n, source, command):
    # Replay a prefix from empty for each edge, including the two boundary cases.
    queue = deque(maxlen=n)
    for _ in range(source):
        queue.append("x")
    before = len(queue)
    if command == "push":
        queue.append("x")
    elif command == "pop":
        try:
            queue.popleft()
        except IndexError:
            pass
    elif command != "tick":
        raise ValueError(command)
    return before, len(queue)


def graph(n):
    """Return a scout/1 graph indexed by observed length at capacity n."""
    if type(n) is not int or not 1 <= n <= 48:
        raise ValueError("capacity must be an integer from 1 through 48")

    rows = []
    for source in range(n + 1):
        actions = []
        for command in ("push", "pop", "tick"):
            before, after = _observe(n, source, command)
            if before != source:
                raise RuntimeError(f"replay reached length {before}, expected {source}")
            actions.append({"name": command, "to": after, "truth": [command]})
        truth = ["empty" if source == 0 else "present"]
        if source == n:
            truth.append("full")
        rows.append({"truth": truth, "actions": actions})
    return {
        "format": "scout/1",
        "initial": [0],
        "mode": "Terminal",
        "atoms": {
            "push": "step",
            "pop": "step",
            "tick": "step",
            "empty": "state",
            "present": "state",
            "full": "state",
        },
        "rows": rows,
    }
