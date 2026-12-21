"""Differential verification on reproducible finite graphs. See conformance.md."""

import argparse
import hashlib
import json
from copy import deepcopy
from itertools import product
from random import Random

from scout import engine, portable, witness

# State propositions p/q and step propositions a/b are independent. In
# particular, synthetic stutters never count as an occurrence of either event.
ATOMS = dict(p="state", q="state", a="step", b="step")
UNARY = ("not", "next", "always", "eventually")
BINARY = ("and", "or", "implies", "until", "weak_until")


def formulas(full):
    """Include negation duals, temporal operands and multiple eventualities."""
    fixed = [
        *ATOMS,
        *((op, arg) for op in UNARY for arg in ("p", "a")),
        *((op, left, right) for op in BINARY for left, right in
          (("p", "q"), ("a", "p"), ("p", "a"), ("a", "b"))),
        ("always", ("implies", "a", ("eventually", "q"))),
        ("always", ("implies", "p", ("next", "b"))),
        ("always", ("implies", "a", ("always", "q"))),
        ("next", ("next", "b")),
        ("not", ("until", "a", "p")),
        ("not", ("weak_until", "a", "p")),
        ("always", ("eventually", "q")),
        ("eventually", ("always", "a")),
        ("until", ("weak_until", "p", "b"), ("next", "q")),
        ("weak_until", ("next", "a"), ("until", "p", "q")),
        ("or", ("eventually", ("always", "p")), ("eventually", ("always", "q"))),
        ("not", ("and", ("always", ("eventually", "a")),
                        ("always", ("eventually", "b")))),
    ]
    if not full:
        return fixed
    rng = Random(250)

    def nested(depth):
        if depth == 0 or rng.random() < 0.2:
            return rng.choice(tuple(ATOMS))
        op = rng.choice(UNARY + BINARY)
        return (op, *(nested(depth - 1) for _ in range(1 if op in UNARY else 2)))

    unique = dict.fromkeys(fixed)
    while len(unique) < len(fixed) + 64:
        unique[nested(4)] = None
    return list(unique)


def fair_jobs():
    # Distinguish continuously enabled steps from intermittently enabled
    # steps, and exercise more than one outstanding fairness condition.
    claims = [
        ("eventually", "p"),
        ("eventually", "a"),
        ("always", ("eventually", "a")),
        ("always", ("implies", "b", ("eventually", "q"))),
        ("weak_until", "b", "a"),
        ("not", ("until", "q", "a")),
    ]
    assumptions = [
        (("a", False),),
        (("a", True),),
        (("a", False), ("b", True)),
        (("a", True), ("b", True)),
    ]
    return list(product(claims, assumptions))


def topologies(full):
    # Each row gives true state predicates and a list of (target, step predicates).
    yield "deadlock", [0], [("p", [])]
    yield "finish", [0], [("p", [(1, "a")]), ("q", [])]
    yield "choice", [0], [("", [(1, "a"), (2, "b")]), ("p", [(0, "")]), ("q", [])]
    yield "parallel", [0], [("pq", [(0, "a"), (0, "b")])]
    yield "two-roots", [0, 1], [("p", [(0, "ab")]), ("q", [(1, "")])]
    yield "permuted", [2], [("", []), ("p", [(0, "b")]), ("q", [(1, "a"), (2, "")])]
    yield "intermittent", [0], [("", [(1, "b")]), ("q", [(0, "b"), (2, "a")]), ("p", [])]
    if not full:
        return

    # All directed two-state edge sets (including self-loops) and both
    # independent state predicates. Include root 1 iff 0 cannot reach it.
    for edges, labels in product(range(16), repeat=2):
        rows = []
        for src in range(2):
            facts = [name for i, name in enumerate("pq") if labels & (1 << (2 * src + i))]
            arcs = [(dst, ("", "a", "b", "ab")[2 * src + dst]) for dst in range(2)
                    if edges & (1 << (2 * src + dst))]
            rows.append((facts, arcs))
        yield f"pair-{edges:x}{labels:x}", [0] if edges & 2 else [0, 1], rows

    # A forward spine guarantees complete reachability and dense discovery.
    # Additional edges may jump backwards, branch or run in parallel.
    for seed in range(32):
        rng = Random(seed)
        size = rng.randrange(3, 10)
        rows = []
        for src in range(size):
            targets = [src + 1] if src + 1 < size else []
            targets.extend(rng.randrange(src + 1) for _ in range(rng.randrange(3)))
            rows.append((rng.choice(("", "p", "q", "pq")),
                         [(dst, rng.choice(("", "a", "b", "ab"))) for dst in targets]))
        yield f"spine-{seed}", [0], rows


def cases(full):
    for name, initial, rows in topologies(full):
        graph = [dict(truth=list(facts), actions=[
            dict(name=f"edge-{i}", to=dst, truth=list(events))
            for i, (dst, events) in enumerate(arcs)]) for facts, arcs in rows]
        for mode in ("Terminal", "Tlc"):
            yield f"{name}-{mode}", engine.check_graph(
                dict(format="scout/1", mode=mode, atoms=ATOMS, rows=graph, initial=initial))


def expected(name, kind, job):
    """Hand-checked controls guard against shared mistakes in both checkers."""
    formula, fairness = job
    if name.startswith("finish-") and kind == "recover":
        # Even under Tlc every state can reach q. The terminal state cannot return to p.
        return "Verified" if formula == "q" else "Violated"
    if name.startswith("finish-") and formula == ("eventually", "a") and not fairness:
        return "Verified" if name == "finish-Terminal" else "Violated"
    if name.startswith("intermittent-") and formula == ("eventually", "p"):
        if fairness in ((("a", False),), (("a", True),)):
            # Alternating between 0 and 1 enables step a only at 1.
            # Tlc also allows remaining forever at 0 where a is disabled.
            return ("Verified" if name == "intermittent-Terminal" and fairness[0][1]
                    else "Violated")


def compare(name, graph, kind, jobs):
    """Reject abstentions, bad witnesses and missing or differing answers."""
    backend = "stateright" if kind == "recover" else "stateright-tl"
    native = engine.run(deepcopy(graph), list(jobs), backend=backend, kind=kind)
    other = portable.run(deepcopy(graph), list(jobs), kind=kind)
    if len(set(jobs)) != len(jobs):
        raise ValueError("duplicate conformance query")
    if set(native) != set(jobs) or set(other) != set(jobs):
        raise ValueError("answer set differs from query set")
    for job in jobs:
        left, right = native[job], other[job]
        for label, answer in ((backend, left), ("portable", right)):
            if answer["verdict"] == "Violated":
                try:
                    witness.explain(graph, job, answer, kind=kind)
                except Exception as exc:
                    raise ValueError(f"{label} replay failed for {job}: {answer}") from exc
            elif answer["verdict"] != "Verified" or "trace" in answer:
                raise ValueError(f"{label} unexpected result for {job}: {answer}")
        if left["verdict"] != right["verdict"]:
            raise ValueError(f"disagreement for {job}: {backend}={left}, portable={right}")
        target = expected(name, kind, job)
        if target and left["verdict"] != target:
            raise ValueError(f"expected {target} for {job}, got {left['verdict']}")
        yield left["verdict"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also run generated graphs and formulas")
    parser.add_argument("--case", help="only one graph and mode, e.g. choice-Terminal")
    args = parser.parse_args()
    batches = {"ltl": [(formula, ()) for formula in formulas(args.full)],
               "fair_ltl": fair_jobs(),
               "recover": [("p", ()), ("q", ())]}
    totals = {kind: dict(Verified=0, Violated=0) for kind in batches}
    digest = hashlib.sha256()
    count = 0
    for name, graph in cases(args.full):
        if args.case and name != args.case:
            continue
        count += 1
        for batch, jobs in batches.items():
            kind = "recover" if batch == "recover" else "ltl"
            try:
                verdicts = list(compare(name, graph, kind, jobs))
            except Exception as exc:
                raise RuntimeError(f"{name} {batch} failed on {json.dumps(graph)}") from exc
            for verdict in verdicts:
                totals[batch][verdict] += 1
            payload = [name, graph, batch, jobs, verdicts]
            digest.update(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())
    if count == 0:
        parser.error("unknown case in selected suite")
    violations = sum(x["Violated"] for x in totals.values())
    print(json.dumps(dict(graph_mode_pairs=count, agreements=totals, witnesses_replayed=2 * violations,
                          paired_queries=sum(sum(x.values()) for x in totals.values()),
                          inputs_and_verdicts_sha256=digest.hexdigest()), indent=2))


if __name__ == "__main__":
    main()
