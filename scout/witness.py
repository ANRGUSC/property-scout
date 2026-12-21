"""Check a counterexample against the selected graph and annotate each step.

This interpreter uses only the Scout graph, job and trace. It does not call a
checker or use observations, truth values or loop annotations from a result.
"""


def _path(g, trace):
    if not isinstance(trace, dict) or set(trace) != {"start", "prefix", "cycle"}:
        raise ValueError("expected a start, prefix and cycle")
    state = trace["start"]
    if type(state) is not int or state not in g["initial"]:
        raise ValueError("counterexample must start in an initial state")
    parts = {}
    for part in ("prefix", "cycle"):
        if not isinstance(trace[part], list):
            raise ValueError("expected a list of transitions")
        entry = state
        steps = parts[part] = []
        for hop in trace[part]:
            if not isinstance(hop, dict) or set(hop) != {"slot", "action", "to"}:
                raise ValueError("expected a slot, action and destination")
            row = g["rows"][state]
            slot = hop["slot"]
            if type(slot) is not int or type(hop["to"]) is not int:
                raise ValueError("expected integer slot and destination")
            if slot == -1:
                if g["mode"] != "Tlc" and row["actions"]:
                    raise ValueError("stutter at a nonterminal state in Terminal mode")
                edge = {"name": "", "to": state, "truth": []}
            elif 0 <= slot < len(row["actions"]):
                edge = row["actions"][slot]
            else:
                raise ValueError("transition slot out of range")
            if hop["action"] != edge["name"] or hop["to"] != edge["to"]:
                raise ValueError("transition does not match graph")
            steps.append({**hop, "from": state, "state_truth": list(row["truth"]),
                          "step_truth": list(edge["truth"]), "formula_holds": None})
            state = edge["to"]
    if state != entry:
        raise ValueError("counterexample cycle does not close")
    return dict(start=trace["start"], **parts, end=state,
                end_truth=list(g["rows"][state]["truth"]))


def _trap(rows, end, goal):
    """Explore forward from the reported trap, including zero-length paths."""
    todo = [end]
    seen = {end}
    while todo:
        row = rows[todo.pop()]
        if goal in row["truth"]:
            raise ValueError("recovery witness ends where the goal is reachable")
        for edge in row["actions"]:
            target = edge["to"]
            if target not in seen:
                seen.add(target)
                todo.append(target)
    return len(seen)


def _fairness(g, cycle, terms):
    summary = []
    states = {hop["from"] for hop in cycle}
    for step, strong in terms:
        if g["atoms"].get(step) != "step" or type(strong) is not bool:
            raise ValueError("fairness requires a step atom and boolean strength")
        enabled = [any(step in e["truth"] for e in g["rows"][s]["actions"])
                   for s in states]
        taken = any(step in hop["step_truth"] for hop in cycle)
        if (any(enabled) if strong else all(enabled)) and not taken:
            raise ValueError(f"unfair cycle for {step}")
        summary.append(dict(step=step, strong=strong, enabled_any=any(enabled),
                            enabled_all=all(enabled), taken=taken))
    return summary


def _until(left, right, loop, weak=False):
    """Evaluate right OR (left AND X value) in two backward passes.

    Around a cycle this composition of monotone Boolean functions is either
    constant or identity. One lap from the least (or greatest) seed therefore
    fixes the loop entry. The second pass includes the finite prefix.
    """
    n = len(right)
    value = weak
    for i in range(n - 1, loop - 1, -1):
        value = right[i] or (left[i] and value)
    out = [False] * n
    for i in range(n - 1, -1, -1):
        value = out[i] = right[i] or (left[i] and value)
    return out


def _evaluate(atoms, formula, path, loop):
    """Evaluate the claim at every position of this particular infinite path."""
    n = len(path)

    def evaluate(f, depth=0):
        # Coverage replaces one atom in a depth-48 claim with two extra levels.
        if depth > 50:
            raise ValueError("maximum formula depth exceeded")
        if isinstance(f, str) and f in atoms:
            field = "state_truth" if atoms[f] == "state" else "step_truth"
            return [f in hop[field] for hop in path]
        if not isinstance(f, (tuple, list)) or len(f) not in (2, 3):
            raise ValueError("expected an LTL formula over declared atoms")
        op = f[0]
        a = evaluate(f[1], depth + 1)
        if len(f) == 2:
            if op == "not":
                return [not x for x in a]
            if op == "next":
                return a[1:] + [a[loop]]
            if op == "always":
                if depth == 0:
                    for hop, holds in zip(path, a):
                        hop["obligation_holds"] = holds
                return _until(a, [False] * n, loop, weak=True)
            if op == "eventually":
                return _until([True] * n, a, loop)
        else:
            b = evaluate(f[2], depth + 1)
            if op == "and":
                return [x and y for x, y in zip(a, b)]
            if op == "or":
                return [x or y for x, y in zip(a, b)]
            if op == "implies":
                return [not x or y for x, y in zip(a, b)]
            if op in ("until", "weak_until"):
                return _until(a, b, loop, weak=op == "weak_until")
        raise ValueError(f"unsupported LTL operator or arity: {op}")

    values = evaluate(formula)
    if values[0]:
        raise ValueError("reported counterexample satisfies the requirement")
    for hop, holds in zip(path, values):
        hop["formula_holds"] = holds


def explain(g, job, result, *, kind="ltl"):
    """Replay a violation on a validated campaign graph, or raise ValueError.

    The job is the engine pair (formula, fairness). The returned JSON-ready
    object records source states, outgoing steps and actual observations.
    """
    if not isinstance(result, dict) or result.get("verdict") != "Violated":
        raise ValueError("expected a violation")
    formula, terms = job
    path = _path(g, result.get("trace"))
    cycle = path["cycle"]
    if kind == "recover":
        if terms or cycle or not isinstance(formula, str) or g["atoms"].get(formula) != "state":
            raise ValueError("recovery needs a finite path, one state atom and no fairness")
        path["trap_reachable_states"] = _trap(g["rows"], path["end"], formula)
        path["fairness"] = []
    elif kind == "ltl":
        if not cycle:
            raise ValueError("an LTL counterexample must include a cycle")
        path["fairness"] = _fairness(g, cycle, terms)
        _evaluate(g["atoms"], formula, path["prefix"] + cycle, len(path["prefix"]))
    else:
        raise ValueError(f"unsupported witness kind: {kind}")
    return dict(kind=kind, **path)
