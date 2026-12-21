#!/usr/bin/env python3
"""Independent finite-state predictions for CONTRACT.md. Emit canonical JSON."""
import json
from collections import deque


def transaction(state, command):
    value, active, committed = state
    if command == "begin":
        if active:
            return state, "invalid"
        return (value, True, committed), "ok"
    if command in ("put0", "put1"):
        new = int(command[-1])
        return (new, active, committed if active else new), "ok"
    if command in ("commit", "rollback"):
        if not active:
            return state, "invalid"
        final = value if command == "commit" else committed
        return (final, False, final), "ok"
    raise ValueError(command)


def stream(state, command):
    data, pos = state
    if command == "read":
        if pos == len(data):
            return state, "eof"
        return (data, pos + 1), data[pos]
    if command == "write":
        if pos == 2:
            return state, "full"
        return (data[:pos] + "B" + data[pos + 1:], pos + 1), "ok"
    if command == "rewind":
        return (data, 0), "ok"
    if command == "cut":
        return (data[:pos], pos), "ok"
    raise ValueError(command)


def permits(capacity):
    def step(state, command):
        available, = state
        if command == "release":
            if available == capacity:
                return state, "full"
            return (available + 1,), "ok"
        if command in ("acquire", "probe"):
            if not available:
                return state, "empty"
            if command == "probe":
                return state, "ok"
            return (available - 1,), "ok"
        raise ValueError(command)
    return step


# A safety rule contains a command and a predicate on (before, after, outcome).
def ok(before, after, outcome):
    return outcome == "ok"


def clean_value(before, after, outcome):
    return after[0] == after[2]


TRANSACTION_RULES = (
    ("begin", lambda s, t, o: t[1]),
    ("rollback", clean_value),
    ("put1", clean_value),
    ("commit", ok),
)


def no_byte_ready(before, after, outcome):
    data, pos = after
    return pos >= len(data)


STREAM_RULES = (
    ("rewind", lambda s, t, o: t[1] == 0),
    ("cut", no_byte_ready),
    ("read", no_byte_ready),
    ("write", ok),
)

PERMIT_RULES = (
    ("probe", lambda s, t, o: s == t),
    ("acquire", ok),
    ("release", lambda s, t, o: t[0] > 0),
    ("release", ok),
)


def explore(home, commands, step, rules):
    # The keys of parents are exactly the discovered states.
    parents = {home: set()}
    frontier = deque([home])
    edges = []
    holds = [True] * len(rules)
    while frontier:
        source = frontier.popleft()
        for command in commands:
            target, outcome = step(source, command)
            edges.append([list(source), command, list(target), outcome])
            if target not in parents:
                parents[target] = set()
                frontier.append(target)
            parents[target].add(source)
            for index, (trigger, predicate) in enumerate(rules):
                if command == trigger and not predicate(source, target, outcome):
                    holds[index] = False

    # AG EF home holds iff every discovered state reaches home.
    recoverable = {home}
    frontier.append(home)
    while frontier:
        for predecessor in parents[frontier.popleft()]:
            if predecessor not in recoverable:
                recoverable.add(predecessor)
                frontier.append(predecessor)
    holds.append(recoverable == parents.keys())
    return {
        "initial": list(home),
        "commands": list(commands),
        "edges": edges,
        "verdicts": ["Verified" if valid else "Violated" for valid in holds],
    }


def predict():
    models = {}
    for value in range(3):
        models[f"sqlite{value}"] = explore(
            (value, False, value), ("begin", "put0", "put1", "commit", "rollback"),
            transaction, TRANSACTION_RULES,
        )
    for index, data in enumerate(("", "A", "AB")):
        models[f"stream{index}"] = explore(
            (data, 0), ("read", "write", "rewind", "cut"), stream, STREAM_RULES,
        )
    for capacity in range(1, 4):
        models[f"permits{capacity}"] = explore(
            (capacity,), ("acquire", "release", "probe"), permits(capacity), PERMIT_RULES,
        )
    return models


if __name__ == "__main__":
    print(json.dumps(predict(), sort_keys=True, separators=(",", ":")))
