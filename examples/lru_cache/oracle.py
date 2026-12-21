"""Check the two-key cache contract directly from each recorded input history."""

import json

from scout.fidelity import verify as verify_history


# Keep these bounds independent of the experiment and its age observer.
ACTIONS = ["clear", "read:A", "read:B", "read:C"]


def _last_two(path):
    """Return the most recent distinct keys, newest first, since the last clear."""
    keys = []
    for action in reversed(path):
        if action == "clear":
            break
        key = action.removeprefix("read:")
        if key not in keys:
            keys.append(key)
            if len(keys) == 2:
                break
    return keys


def _predict(path, refresh):
    order = []  # oldest first under the chosen policy
    event = None
    steps = []
    for i, action in enumerate(path):
        if action == "clear":
            order.clear()
            if i == len(path) - 1:
                steps.append("clear")
            continue
        key = action.removeprefix("read:")
        hit = key in order
        victim = order[0] if len(order) == 2 and not hit else None
        if not hit or refresh:
            order = ([k for k in order if k != key] + [key])[-2:]
        if i != len(path) - 1:
            continue
        prior = _last_two(path[:-1])
        expected = prior[-1] if len(prior) == 2 and key not in prior else None
        event = dict(hit=hit, victim=victim, expected=expected)
        if expected == victim:
            steps.append("correct_victim")
        if expected is not None:
            steps.append("evict")
        if hit:
            steps.append("hit")

    recent = _last_two(path)
    states = ["bounded"]
    if not order:
        states.append("empty")
    if set(order) == set(recent):
        states.append("members_match")
    snapshot = dict(order=order, ages={k: i for i, k in enumerate(recent)})
    return dict(enabled=ACTIONS, event=event, key=snapshot, states=states, steps=steps)


def verify(receipt, refresh):
    """Require full graph coverage and check every prefix against LRU or FIFO."""
    if type(refresh) is not bool:
        raise ValueError("refresh must be a boolean")
    if verify_history(receipt)["status"] != "pass":
        raise ValueError("expected a complete matching cache history")
    for row in receipt["histories"]:
        path = row["path"]
        for field, expected in _predict(path, refresh).items():
            # JSON distinguishes integer ranks from boolean hit indicators.
            if json.dumps(row[field], sort_keys=True) != json.dumps(expected, sort_keys=True):
                raise ValueError(f"cache oracle mismatch at {path!r} for {field}: "
                                 f"expected {expected!r}, got {row[field]!r}")
    return len(receipt["histories"])
