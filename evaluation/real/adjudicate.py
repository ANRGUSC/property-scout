"""Audit recorded runs against the contract. No runner or Scout imports."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LANGUAGES = {"py": "py", "cpp": "cpp", "rust": "rs"}
POLICIES = tuple(f"{order}_{full}"
                 for order in ("fifo", "lifo", "ascending", "descending", "refresh")
                 for full in ("reject", "front", "back", "reset"))
KEYS = "ABC"
COMMANDS = dict(zip("ABCTX", ["A", "B", "C", "take", "clear"]))
HISTORIES = tuple("".join(word) for n in range(5) for word in product(COMMANDS, repeat=n))
CLAIMS = ("keepsA", "takesMin", "keepsOld", "clears", "drain")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def canonical(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def check(label, actual, expected):
    # Preserve JSON types, including the distinction between 0, 0.0 and false.
    if canonical(actual) != canonical(expected):
        if isinstance(expected, dict) and isinstance(actual, dict) and expected.keys() == actual.keys():
            for key in expected:
                check(f"{label}.{key}", actual[key], expected[key])
        if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
            for i, (left, right) in enumerate(zip(actual, expected)):
                check(f"{label}[{i}]", left, right)
        raise ValueError(f"{label}: expected {str(expected)[:240]}, got {str(actual)[:240]}")


def requirements():
    def all_keys(term):
        a, b, c = map(term, KEYS)
        return ["and", a, ["and", b, c]]

    minimum = all_keys(lambda k: ["implies", "min" + k, "removed" + k])
    retained = all_keys(lambda k: ["implies", "has" + k, ["next", "has" + k]])
    rules = [
        ("A", ["next", "hasA"], "After offering A, the container holds A."),
        ("takeNonempty", minimum, "A nonempty take returns the smallest pre-state key."),
        ("offer", retained, "An offer preserves every distinct pre-state key."),
        ("clear", ["next", "empty"], "After clear, the container is empty."),
        ("nonempty", "empty", "Every reachable state has a path to empty."),
    ]
    rows = []
    for name, (trigger, body, statement) in zip(CLAIMS, rules, strict=True):
        recover = name == "drain"
        rows.append(dict(id=name, statement=statement, reference="Container contract / " + name,
                         kind="recover" if recover else "ltl", trigger=trigger,
                         formula=body if recover else ["always", ["implies", trigger, body]]))
    return rows


def transitions(model, policy, cap, records, step):
    if not isinstance(records, list) or len(records) != len(HISTORIES):
        raise ValueError(f"{model}: expected {len(HISTORIES)} histories")
    check(f"{model} reset", records[0], [[], None])
    states = {"": ()}
    edges = {(): {}}
    for word, record in zip(HISTORIES[1:], records[1:], strict=True):
        pre = states[word[:-1]]
        cmd = COMMANDS[word[-1]]
        after, removed = step(policy, cap, pre, cmd)
        check(f"{model} {word}", record, [list(after), removed])
        post = tuple(record[0])
        states[word] = post
        edges.setdefault(post, {})
        outcome = post, record[1]
        if edges[pre].setdefault(cmd, outcome) != outcome:
            raise ValueError(f"{model}: inconsistent transition at {word}")
    for state, outgoing in edges.items():
        if set(outgoing) != set(COMMANDS.values()):
            raise ValueError(f"{model}: incomplete transitions from {state}")
    return edges


def state_truth(state):
    if not state:
        return ["empty"]
    facts = {"nonempty", "min" + min(state)}
    facts.update("has" + k for k in state)
    facts.update(f"pos{i}{k}" for i, k in enumerate(state, 1))
    return sorted(facts)


def graph_for(edges):
    atoms = {"empty": "state", "nonempty": "state", "offer": "step", "takeNonempty": "step"}
    atoms.update(dict.fromkeys(COMMANDS.values(), "step"))
    for k in KEYS:
        for prefix in ("has", "min", "pos1", "pos2", "pos3"):
            atoms[prefix + k] = "state"
        atoms["removed" + k] = "step"

    ids = {state: index for index, state in enumerate(edges)}
    rows = []
    for state, outgoing in edges.items():
        actions = []
        for cmd in COMMANDS.values():
            post, removed = outgoing[cmd]
            facts = [cmd]
            if cmd in KEYS:
                facts.append("offer")
            if cmd == "take" and state:
                facts.append("takeNonempty")
            if removed is not None:
                facts.append("removed" + removed)
            actions.append(dict(name=cmd, to=ids[post], truth=sorted(facts)))
        rows.append(dict(truth=state_truth(state), actions=actions))
    return dict(format="scout/1", atoms=atoms, initial=[0], mode="Terminal", rows=rows)


def verdicts(edges):
    failures = set()
    parents = {state: set() for state in edges}
    for pre, outgoing in edges.items():
        for cmd, (post, removed) in outgoing.items():
            parents[post].add(pre)
            if cmd == "A" and "A" not in post:
                failures.add("keepsA")
            if cmd == "take" and pre and removed != min(pre):
                failures.add("takesMin")
            if cmd in KEYS and set(pre).difference(post):
                failures.add("keepsOld")
            if cmd == "clear" and post:
                failures.add("clears")
    can_drain = {()}
    pending = [()]
    while pending:
        for pre in parents[pending.pop()] - can_drain:
            can_drain.add(pre)
            pending.append(pre)
    if can_drain != parents.keys():
        failures.add("drain")
    return {name: "Violated" if name in failures else "Verified" for name in CLAIMS}


def audit(data):
    from . import oracle

    check("oracle policies", sorted(oracle.policies()), sorted(POLICIES))
    expected = {p: {str(c): oracle.expectations(p, c) for c in range(1, 4)} for p in POLICIES}
    check("frozen predictions", read(HERE / "predictions.json"), expected)
    models = []
    totals = Counter()
    for runtime, suffix in LANGUAGES.items():
        revision = "sha256:" + sha256((HERE / f"{runtime}_impl.{suffix}").read_bytes()).hexdigest()
        for policy, cap in product(POLICIES, range(1, 4)):
            name = f"{runtime}_{policy}_{cap}"
            filename = name + ".json"
            records = read(data / "histories" / filename)
            edges = transitions(name, policy, cap, records, oracle.step)
            graph = graph_for(edges)
            check(f"{name} graph", read(data / filename), graph)
            results = verdicts(edges)
            check(f"{name} verdicts", results, expected[policy][str(cap)])
            totals.update(models=1, histories=len(records), states=len(edges),
                          actions=sum(map(len, edges.values())), claims=len(results),
                          verified=list(results.values()).count("Verified"),
                          violated=list(results.values()).count("Violated"))
            models.append(dict(id=name, path=filename, revision=revision,
                               machine=policy, representation=runtime, configuration=f"cap{cap}",
                               bounds=f"capacity {cap}, keys A B C, actions A B C take clear",
                               sha256=sha256(canonical(graph).encode()).hexdigest()))
    check("campaign", read(data / "campaign.json"),
          dict(schema="scout-campaign/1", component="Bounded containers",
               models=models, requirements=requirements()))
    return dict(totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    try:
        summary = json.dumps(audit(args.data), indent=2, sort_keys=True)
        if args.output:
            args.output.write_text(summary + "\n", encoding="utf-8")
        else:
            print(summary)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
