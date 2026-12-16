"""Unsupervised reranking via synthetic edits to clean observation sequences.
Only the checker decides validity. Bit-parallel evaluation is for ranking."""

from collections import deque, Counter, defaultdict
import random, math
from .adapters import fingerprint


def words(g, cap=80, horizon=20, seed=2026):
    # Deterministic shortest stems, followed when possible by a path to
    # a real dead end. For cyclic-only models use a bounded continuation.
    rng = random.Random(seed)
    rows = g["rows"]
    prev = defaultdict(list)
    for i, row in enumerate(rows):
        for e in row["actions"]:
            prev[e["to"]].append((i, e))
    ends = [i for i, r in enumerate(rows) if not r["actions"]]
    flow = {i: None for i in ends}
    for t in ends:
        for s, e in prev[t]:
            if s not in flow:
                flow[s] = e
                ends.append(s)
    stems = {s: [] for s in g["initial"]}
    queue = list(stems)
    for s in queue:
        if len(stems[s]) >= horizon:
            continue
        for e in rows[s]["actions"]:
            if e["to"] not in stems:
                stems[e["to"]] = stems[s] + [(s, e)]
                queue.append(e["to"])
    if len(queue) > cap:
        queue = rng.sample(queue, cap)
    seen = set()
    for s in queue:
        path = stems[s][:]
        while rows[s]["actions"] and len(path) < horizon:
            e = flow[s] if s in flow else rng.choice(rows[s]["actions"])
            path.append((s, e))
            s = e["to"]
        w = tuple(frozenset(rows[i]["truth"] + e["truth"]) for i, e in path) + (
            frozenset(rows[s]["truth"]),
        )
        if w not in seen:
            seen.add(w)
            yield w


def contrasts(g, cap=4000):
    states = {k for k, v in g["atoms"].items() if v == "state"}
    steps = {k for k, v in g["atoms"].items() if v == "step"}
    grouped = defaultdict(list)
    for w in words(g):
        for i, row in enumerate(w):

            def record(label, new):
                if new != w:
                    grouped[label].append((w, new))

            if i < len(w) - 1:
                record("halt", w[:i] + (row & states,))
                record("repeat action", w[:i] + (row,) + w[i:])
                record("hide action", w[:i] + (row - steps,) + w[i + 1 :])
                record("skip position", w[:i] + w[i + 1 :])
            for x in sorted(states):
                record("flip state", w[:i] + (row ^ {x},) + w[i + 1 :])
    rng = random.Random(73)
    bank = []
    for label, pairs in sorted(grouped.items()):
        sample = rng.sample(pairs, min(len(pairs), max(1, cap // len(grouped))))
        bank.extend((label, a, b) for a, b in sample)
    return bank


def parallel(words, atoms):
    """Bit j denotes word j. Finite observations are extended by repeating
    their final state-only position. Evaluate backwards with exact tail cases."""
    universe = (1 << len(words)) - 1
    n = max(map(len, words))
    values = {x: [0] * n for x in atoms}
    for i, w in enumerate(words):
        for t in range(n):
            for x in w[min(t, len(w) - 1)]:
                values[x][t] |= 1 << i

    def evaluate(f):
        if f in values:
            return values[f]
        op = f[0]
        a = evaluate(f[1])
        b = evaluate(f[2]) if len(f) > 2 else None
        if op == "not":
            v = [universe ^ x for x in a]
        elif op == "next":
            v = a[1:] + a[-1:]
        elif op == "and":
            v = [x & y for x, y in zip(a, b)]
        elif op == "or":
            v = [x | y for x, y in zip(a, b)]
        elif op == "implies":
            v = [(universe ^ x) | y for x, y in zip(a, b)]
        else:
            z = universe if op in ("always", "weak_until") else 0
            v = [0] * n
            for i in reversed(range(n)):
                if op == "always":
                    z &= a[i]
                elif op == "eventually":
                    z |= a[i]
                elif op in ("weak_until", "until"):
                    z = b[i] | (a[i] & z)
                else:
                    raise ValueError(op)
                v[i] = z
        values[f] = v
        return v

    return evaluate


def immutable(obj):
    return tuple(map(immutable, obj)) if isinstance(obj, (tuple, list)) else obj


def rank(g, r, slots=30):
    bank = contrasts(g)
    if not bank:
        return [], {}
    masks = defaultdict(int)
    for i, (label, _, _) in enumerate(bank):
        masks[label] |= 1 << i
    pos = parallel([v[1] for v in bank], g["atoms"])
    neg = parallel([v[2] for v in bank], g["atoms"])
    candidates = {}
    for c in r["cards"]:
        if c["status"] not in ("eligible", "low priority", "constant state"):
            continue
        f = immutable(c["ast"])
        q = c["query"]
        if c["status"] == "constant state" and q["family"] != "stability":
            continue
        changed = pos(f)[0] & ~neg(f)[0]
        if not changed:
            continue
        # A passing empirical formula earns credit only for a concrete
        # contrast. Prefer simple obligations over coincidental chains.
        cost = (
            1
            + 0.11 * len(q["args"])
            + 0.18 * len(q["bounds"])
            + 0.10 * (c["assumption"] != "none")
        )
        candidates[c["id"]] = (c, changed, cost)
    covered = 0
    order = []
    fam = Counter()
    used = set()
    for i in range(min(slots, len(candidates))):

        def value(k):
            c, bits, cost = candidates[k]
            q = c["query"]
            gain = sum(
                ((s & bits & ~covered).bit_count() + 0.08 * (s & bits).bit_count())
                / s.bit_count()
                for s in masks.values()
            )
            novelty = 0.025 * len(set(q["args"]) - used) + 0.04 / (1 + fam[q["family"]])
            return ((gain + novelty) / cost, k)

        k = max(candidates, key=value)
        c, bits, _ = candidates.pop(k)
        order.append(
            dict(id=k, edits=bits.bit_count(), additional=(bits & ~covered).bit_count())
        )
        covered |= bits
        fam[c["query"]["family"]] += 1
        used.update(c["query"]["args"])
    return order, {k: v.bit_count() for k, v in masks.items()}
