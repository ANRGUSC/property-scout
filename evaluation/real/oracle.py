"""Finite sequence semantics for the container policies, independent of Scout.

Run as a script to print the full prediction table. All paths use command names
from the contract, including "take" and "clear", rather than wire encodings.
"""

import json
from collections import deque
from itertools import product

KEYS = ("A", "B", "C")
COMMANDS = KEYS + ("take", "clear")
ORDERS = ("fifo", "lifo", "ascending", "descending", "refresh")
OVERFLOWS = ("reject", "front", "back", "reset")
CAPACITIES = (1, 2, 3)
CLAIMS = ("keepsA", "takesMin", "keepsOld", "clears", "drain")

State = tuple[str, ...]
Path = tuple[str, ...]


def policies() -> tuple[str, ...]:
    return tuple(f"{o}_{f}" for o, f in product(ORDERS, OVERFLOWS))


def step(policy: str, cap: int, state: State, command: str) -> tuple[State, str | None]:
    """Compute one transition on an admissible tuple, first element at index 0."""
    order, overflow = policy.split("_")
    if order not in ORDERS or overflow not in OVERFLOWS or cap not in CAPACITIES:
        raise ValueError((policy, cap))
    if command == "clear":
        return (), None
    if command == "take":
        return state[1:], state[0] if state else None
    if command not in KEYS:
        raise ValueError(command)

    # Project the old tuple onto surviving positions before placing the offer.
    old = tuple(k for k in state if order != "refresh" or k != command)
    if len(old) == cap:
        if overflow == "reject":
            return state, None
        old = {"front": old[1:], "back": old[:-1], "reset": ()}[overflow]

    # In a sorted tuple the new element's rank is the count preceding it.
    if order == "ascending":
        rank = sum(k < command for k in old)
    elif order == "descending":
        rank = sum(k > command for k in old)
    elif order == "lifo":
        rank = 0
    else:
        rank = len(old)
    return old[:rank] + (command,) + old[rank:], None


def reachable(policy: str, cap: int) -> dict[State, Path]:
    """Breadth-first traversal recording the first shortest path to each state."""
    paths = {(): ()}
    queue = deque([()])
    while queue:
        pre = queue.popleft()
        for action in COMMANDS:
            post, _ = step(policy, cap, pre, action)
            if post not in paths:
                paths[post] = paths[pre] + (action,)
                queue.append(post)
    return paths


def counterexamples(policy: str, cap: int) -> dict[str, Path]:
    """Shortest bad edge traces, or a shortest prefix to a non-draining state."""
    paths = reachable(policy, cap)
    failures = {}
    predecessors = {state: set() for state in paths}
    for pre, prefix in paths.items():
        for action in COMMANDS:
            post, removed = step(policy, cap, pre, action)
            predecessors[post].add(pre)
            checks = {
                "keepsA": action != "A" or "A" in post,
                "takesMin": action != "take" or not pre or removed == min(pre),
                "keepsOld": action not in KEYS or set(pre) <= set(post),
                "clears": action != "clear" or not post,
            }
            for claim, holds in checks.items():
                if not holds:
                    failures.setdefault(claim, prefix + (action,))

    # Reverse reachability computes exactly the states with some path to ().
    draining = {()}
    pending = [()]
    while pending:
        for parent in predecessors[pending.pop()] - draining:
            draining.add(parent)
            pending.append(parent)
    for state, prefix in paths.items():
        if state not in draining:
            failures["drain"] = prefix
            break
    return failures


def expectations(policy: str, cap: int) -> dict[str, str]:
    failed = counterexamples(policy, cap)
    return {c: "Violated" if c in failed else "Verified" for c in CLAIMS}


def distinguish(left: str, right: str, cap: int) -> Path | None:
    """Shortest trace with different final outputs, or None if none exists.

    Equal observations expose equal full states, so until the first difference
    only diagonal pairs (s, s) need exploration. A shared state reached by a
    shorter prefix has exactly the same possible continuations.
    """
    for state, prefix in reachable(left, cap).items():
        for action in COMMANDS:
            if step(left, cap, state, action) != step(right, cap, state, action):
                return prefix + (action,)
    return None


def predictions() -> dict[str, dict[str, dict[str, str]]]:
    return {p: {str(c): expectations(p, c) for c in CAPACITIES} for p in policies()}


if __name__ == "__main__":
    print(json.dumps(predictions(), sort_keys=True, indent=2))
