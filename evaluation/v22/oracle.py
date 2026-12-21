"""Preregistered answer key and independent adjudication of bounded evidence."""

from .fixtures import CLAIM, MODELS, fingerprint, load


# Counts and shortest controls derived from the protocol's transition tables.
EXPECTED = {
    "scheduler-reference": ("pass", 3, None),
    "scheduler-changed": ("failure", 4, ["enqueue", "launch", "finish"]),
    "scheduler-idle-only": ("unexercised", 1, None),
    "queue-reference": ("pass", 5, None),
    "queue-changed": ("failure", 6, ["enqueue", "enqueue", "pause", "resume"]),
    "queue-idle-only": ("unexercised", 1, None),
    "document-reference": ("pass", 3, None),
    "document-changed": ("failure", 5, ["edit", "save", "sync"]),
    "document-idle-only": ("unexercised", 1, None),
}


def closure(api, variant):
    """Warshall closure over declared states, including the zero-step path."""
    transitions = {
        (state, action): api.transition(state, action, variant)
        for state in api.states for action in api.actions
    }
    reached = {(state, state) for state in api.states}
    reached.update((state, target) for (state, _), target in transitions.items() if target is not None)
    for via in api.states:
        reached.update((origin, dest) for origin in api.states for dest in api.states
                       if (origin, via) in reached and (via, dest) in reached)
    return transitions, reached


def replay(initial, path, transitions):
    state = initial
    for action in path:
        state = transitions.get((state, action))
        if state is None:
            raise ValueError("witness uses a disabled action")
    return state


def verify_packet(api, transitions, reached, packet):
    # Reconstruct the state-to-row relation from action names. This checks
    # duplicate/merged states and graph binding independently of the exporter.
    states = {api.initial: 0}
    rows = packet["rows"]
    if packet["initial"] != [0] or packet["mode"] != "Terminal":
        raise ValueError("unexpected graph initialization or termination mode")
    if packet["atoms"] != dict(settled="state", unsettled="state"):
        raise ValueError("unexpected graph observables")
    for _ in api.states:
        for state, index in tuple(states.items()):
            row = rows[index]
            names = {action["name"]: action for action in row["actions"]}
            expected_names = {a for a in api.actions if transitions[state, a] is not None}
            expected_truth = ["settled"] if state == api.initial else ["unsettled"]
            if (set(names) != expected_names or len(names) != len(row["actions"])
                    or row["truth"] != expected_truth):
                raise ValueError("graph observations disagree with API")
            for name in expected_names:
                edge = names[name]
                target = transitions[state, name]
                old = states.setdefault(target, edge["to"])
                if old != edge["to"] or not 0 <= edge["to"] < len(rows) or edge["truth"]:
                    raise ValueError("graph transition disagrees with API")
    if (set(states) != {s for s in api.states if (api.initial, s) in reached}
            or set(states.values()) != set(range(len(rows))) or len(states) != len(rows)):
        raise ValueError("incomplete graph binding")


def adjudication(root):
    answer_key = {}
    for name, (api, variant) in MODELS.items():
        transitions, reached = closure(api, variant)
        packet = load(root / (name + ".json"))
        verify_packet(api, transitions, reached, packet)
        states = {s for s in api.states if (api.initial, s) in reached}
        traps = sorted(s for s in states if (s, api.initial) not in reached)
        status = "failure" if traps else "pass" if len(states) > 1 else "unexercised"
        expected, count, witness = EXPECTED[name]
        if (status, len(states)) != (expected, count):
            raise ValueError(f"fixture {name} does not realize the frozen specification")
        if witness is not None and replay(api.initial, witness, transitions) not in traps:
            raise ValueError(f"invalid preregistered witness for {name}")
        answer_key[name] = dict(status=status, state_count=len(states), trigger_hits=len(states) - 1,
                                traps=traps, source_sha256=fingerprint(packet), witness=witness)
    return answer_key


def score(answer_key, decisions):
    scored = []
    for name, expected in answer_key.items():
        rows = [r for r in decisions if isinstance(r, dict) and (r.get("model"), r.get("claim")) == (name, CLAIM)]
        reason = ""
        row = rows[0] if len(rows) == 1 else {}
        if len(rows) != 1:
            reason = "missing or duplicate decision"
        elif not (row.get("complete") is True
                  and type(row.get("state_count")) is int and type(row.get("trigger_hits")) is int
                  and all(
                row.get(k) == expected[k] for k in ("status", "state_count", "trigger_hits", "source_sha256"))):
            reason = "wrong disposition, incomplete evidence or mismatched observations"
        elif expected["status"] == "failure":
            api, variant = MODELS[name]
            transitions, _ = closure(api, variant)
            witness = row.get("witness")
            try:
                if not isinstance(witness, list) or replay(api.initial, witness, transitions) not in expected["traps"]:
                    reason = "counterexample does not replay to a trap"
            except (TypeError, ValueError):
                reason = "counterexample does not replay to a trap"
        elif row.get("witness") is not None:
            reason = "unexpected witness for a passing or unexercised claim"
        scored.append(dict(model=name, claim=CLAIM, expected=expected["status"],
                           observed=row.get("status"), point=int(not reason), reason=reason))
    extras = sum(not isinstance(r, dict) or r.get("model") not in answer_key or r.get("claim") != CLAIM
                 for r in decisions)
    return dict(points=sum(r["point"] for r in scored), possible=len(scored),
                unexpected_rows=extras, rows=scored)
