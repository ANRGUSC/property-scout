"""Generate typed PSP instances and evaluate without consulting any mutant."""

from collections import Counter
from dataclasses import asdict, replace
from itertools import product
from .patterns import Query, N, render
from .engine import run, check_graph
from .adapters import fingerprint, auto_profile

ROLES = {
    "event",
    "state",
    "idle",
    "service",
    "start",
    "evidence",
    "outcome",
    "effect",
    "hazard",
    "contract",
    "durable",
    "fault",
    "restore",
    "peer",
}


def propose(g, profile):
    kinds = g["atoms"]
    roles = profile["roles"]
    keys = profile.get("keys", {})
    if roles.keys() != kinds.keys() or not set(roles.values()) <= ROLES:
        raise ValueError("bad roles")
    if any(kinds[x] != "step" for x in profile.get("fair", [])):
        raise ValueError("fairness requires steps")
    active = sorted(k for k in kinds if roles[k] not in {"idle", "service"})
    if len(active) > 80:
        raise ValueError(
            "partition by protocol instance or select at most 80 active observations"
        )
    windows = profile.get("windows")
    if windows is None:
        windows = [
            (a, b)
            for a, b in product(active, repeat=2)
            if (roles[a], roles[b]) in (("fault", "restore"), ("start", "outcome"))
        ][:3]
    raw = Counter()
    candidates = {}
    rejected = []

    def add(f, *args, scope="global", bounds=(), priority=3, limit=1, explicit=False):
        q = Query(f, tuple(args), scope, tuple(bounds), limit)
        candidate = q
        raw[f] += 1
        xs = args + tuple(bounds)
        why = None
        if any(x not in kinds for x in xs):
            raise ValueError("undeclared observable")
        if len(set(xs)) < len(xs):
            why = "self or boundary reuse"
        elif len({keys[x] for x in xs if keys.get(x) and keys[x] != "*"}) > 1:
            why = "cross-key"
        elif (
            f in ("stability", "stabilization", "recurrence")
            and kinds[args[0]] != "state"
        ):
            why = "requires state"
        elif f == "exclusion" and any(kinds[x] == "step" for x in args):
            why = "edge co-occurrence omitted"
        elif f == "guard" and kinds[args[1]] != "state":
            why = "guard must be state"
        elif f == "exclusion" and args[0] > args[1]:
            # Scoped extras have no automatic mirror proposal.
            if explicit and scope != "global" and all(kinds[x] == "state" for x in args):
                candidate = replace(q, args=args[::-1])
            else:
                why = "symmetric duplicate"
        if not why and candidate in candidates:
            why = "duplicate"
        if why:
            rejected.append((why, asdict(q)))
        else:
            candidates[candidate] = priority

    for p in active:
        r = roles[p]
        for f, weight in [
            ("universality", 10 if r == "contract" else 2),
            ("absence", 10 if r == "hazard" else 1),
            ("existence", 6 if r in ("outcome", "restore", "effect") else 2),
            ("bounded", 9 if r == "effect" else 4 if r == "outcome" else 2),
            (
                "stability",
                10 if r == "durable" else 7 if r in ("outcome", "effect") else 3,
            ),
            ("recurrence", 3),
            ("stabilization", 6 if r == "outcome" else 2),
        ]:
            add(f, p, priority=weight)
    for a, b in product(active, repeat=2):
        x, y = roles[a], roles[b]
        causal = (
            x in ("start", "evidence", "restore", "event")
            and y in ("effect", "outcome")
        ) or (x == "fault" and y == "restore")
        add(
            "response",
            a,
            b,
            priority=9 if causal and x in ("start", "fault") else 6 if causal else 2,
        )
        add("precedence", a, b, priority=8 if causal else 3)
        add(
            "guard",
            b,
            a,
            priority=(
                9
                if y in ("effect", "outcome", "peer") and x == "evidence"
                else 4 if causal else 2
            ),
        )
        add(
            "exclusion",
            a,
            b,
            priority=10 if x == y == "peer" else 8 if x == y == "outcome" else 3,
        )

    # Role joins, not permutations of all atoms. Limits are explicit.
    def group(*rs):
        return [a for a in active if roles[a] in rs]

    paths = list(
        product(
            group("start"), group("evidence", "restore"), group("outcome", "effect")
        )
    )
    for a, b, c in paths[:24]:
        for f in ("response12", "precedence21", "response21", "precedence12"):
            add(f, a, b, c, priority=6)
        for z in group("fault", "hazard")[:2]:
            add("constrained12", a, b, c, z, priority=5)
    for a, b, c in list(
        product(group("start"), group("outcome", "effect"), group("fault", "hazard"))
    )[:24]:
        add("constrained", a, b, c, priority=6)
    for a, b in windows:
        for x in active:
            for scope, bounds in [
                ("after", (a,)),
                ("before", (b,)),
                ("between", (a, b)),
                ("after-until", (a, b)),
            ]:
                for f, weight in [
                    ("absence", 7 if roles[x] in ("fault", "effect", "hazard") else 3),
                    ("existence", 4),
                    ("bounded", 5),
                    ("universality", 4),
                ]:
                    add(f, x, scope=scope, bounds=bounds, priority=weight)
                for y in group("outcome", "effect", "restore"):
                    if roles[x] in ("start", "evidence", "event"):
                        add("response", x, y, scope=scope, bounds=bounds, priority=6)
                        add("precedence", x, y, scope=scope, bounds=bounds, priority=6)
    for extra in profile.get("extra", []):
        add(
            extra["family"],
            *extra["args"],
            scope=extra.get("scope", "global"),
            bounds=extra.get("bounds", ()),
            priority=8,
            limit=extra.get("limit", 1),
            explicit=True,
        )
    return candidates, raw, rejected


def variants(q, profile):
    yield "none", ()
    if q.progress and profile.get("fair"):
        for b in (False, True):
            yield "strong" if b else "weak", tuple((x, b) for x in profile["fair"])


def analysis(g, profile=None, budget=900, limit=100000):
    check_graph(g)
    profile = profile or auto_profile(g)
    roles = profile["roles"]
    pool, raw, reject = propose(g, profile)
    candidates = sorted(pool, key=lambda q: (-pool[q], fingerprint(asdict(q))))
    if budget <= 0:
        raise ValueError("positive candidate budget required")
    reject.extend(("budget deferred", asdict(q)) for q in candidates[budget:])
    candidates = candidates[:budget]
    compiled = {q: q.compile(g["atoms"]) for q in candidates}
    jobs = []
    for q, (f, a, d) in compiled.items():
        for _, fair in variants(q, profile):
            jobs.extend([(f, fair), (N(a), fair)])
            if d is not None:
                jobs.append((N(d), fair))
    # Chunk after common subexpression and exact job elimination.
    jobs = list(dict.fromkeys(jobs))
    ans = {}
    for i in range(0, len(jobs), 750):
        ans.update(run(g, jobs[i : i + 750], limit))
    # An exclusion with a permanently missing side, or a guard whose
    # prerequisite is constant, conveys little on this graph.
    visits = Counter(x for r in g["rows"] for x in r["truth"])
    visits.update(x for r in g["rows"] for a in r["actions"] for x in a["truth"])
    cards = []
    for q, (f, a, d) in compiled.items():
        trials = {}
        for name, fair in variants(q, profile):
            v = ans[f, fair]
            cover = ans[N(a), fair]
            lag = ans[N(d), fair] if d is not None else None
            trials[name] = dict(
                verdict=v["verdict"],
                activation=cover["verdict"],
                lag=lag and lag["verdict"],
                reason=v.get("reason")
                or cover.get("reason")
                or (lag or {}).get("reason", ""),
            )
        chosen = next(
            (
                n
                for n, t in trials.items()
                if t["verdict"] == "Verified" and t["activation"] == "Violated"
            ),
            "none",
        )
        fair = dict(variants(q, profile))[chosen]
        v = trials[chosen]
        witness = ans[N(a), fair].get("trace")
        lagged = ans[N(d), fair].get("trace") if d is not None else None
        score = pool[q]
        # No fault/alternative graph is in scope at this point.
        if any(
            t["verdict"] == "Inconclusive"
            or t["activation"] == "Inconclusive"
            or t["lag"] == "Inconclusive"
            for t in trials.values()
        ):
            status = "inconclusive"
        elif v["verdict"] == "Violated":
            status = "challenge" if score >= 6 else "refuted"
        elif not witness:
            status = "unexercised"
        elif d is not None and not lagged:
            status = "immediate only"
        elif q.family == "exclusion" and any(not visits[x] for x in q.args):
            status = "missing alternative"
        elif q.family == "guard" and visits[q.args[1]] == len(g["rows"]):
            status = "constant guard"
        elif (
            q.family
            in ("existence", "recurrence", "stabilization", "bounded", "stability")
            and g["atoms"][q.args[0]] == "state"
            and visits[q.args[0]] == len(g["rows"])
            and roles[q.args[0]] != "durable"
        ):
            status = "constant state"
        elif score < 4:
            status = "low priority"
        else:
            status = "eligible"
        if lagged:
            score += 1
        if chosen == "weak":
            score -= 0.5
        if chosen == "strong":
            score -= 1
        if q.scope != "global":
            score -= 0.75
        # The counterexample attached to a conditional pass shows why the
        # preceding, weaker service setting is insufficient.
        previous = {"none": "none", "weak": "none", "strong": "weak"}[chosen]
        prior = dict(variants(q, profile))[previous]
        neg = ans[f, prior].get("trace")
        cards.append(
            dict(
                id=fingerprint(asdict(q))[:14],
                query=asdict(q),
                formula=render(f),
                ast=f,
                activation_formula=render(a),
                trials=trials,
                assumption=chosen,
                status=status,
                score=score,
                witness=lagged or witness,
                counter=neg,
                counter_assumption=previous,
                rank=None,
            )
        )
    # Diversify by property family, key observables and intervals. Only remove
    # exact AST duplicates. Observational equality on one model is too weak.
    left = [c for c in cards if c["status"] == "eligible"]
    families = Counter()
    used = set()
    bounds = set()
    seen = set()
    for rank in range(1, len(left) + 1):

        def merit(c):
            q = c["query"]
            return (
                c["score"]
                + 1.4 * (families[q["family"]] == 0)
                + 0.55 * len(set(q["args"]) - used)
                + 0.6 * (q["scope"] not in bounds)
                - 0.35 * families[q["family"]],
                c["id"],
            )

        c = max(left, key=merit)
        left.remove(c)
        if c["ast"] in seen:
            c["status"] = "duplicate"
            continue
        c["rank"] = rank
        seen.add(c["ast"])
        q = c["query"]
        families[q["family"]] += 1
        used.update(q["args"])
        bounds.add(q["scope"])
    cards.sort(key=lambda c: (c["rank"] or 10**6, -c["score"], c["id"]))
    counts = Counter(c["status"] for c in cards)
    return dict(
        format="scout-report/1",
        graph=fingerprint(g),
        profile=profile,
        mode=g["mode"],
        atoms=g["atoms"],
        states=len(g["rows"]),
        edges=sum(len(r["actions"]) for r in g["rows"]),
        generated=sum(raw.values()),
        by_family=raw,
        precheck=Counter(w for w, _ in reject),
        rejected=reject,
        checked=len(cards),
        jobs=len(jobs),
        traces=sum("trace" in a for a in ans.values()),
        counts=counts,
        cards=cards,
    )


def requery(g, report, only_ranked=False, limit=100000):
    if report["atoms"] != g["atoms"] or report["mode"] != g["mode"]:
        raise ValueError("mode or observation schema drift")
    jobs = {}
    for c in report["cards"]:
        if only_ranked and not c["rank"]:
            continue
        if c["trials"][c["assumption"]]["verdict"] != "Verified":
            continue
        x = c["query"]
        q = Query(
            x["family"], tuple(x["args"]), x["scope"], tuple(x["bounds"]), x["limit"]
        )
        f, a, _ = q.compile(g["atoms"])
        fair = dict(variants(q, report["profile"]))[c["assumption"]]
        jobs[c["id"]] = ((f, fair), (N(a), fair))
    work = list(dict.fromkeys(y for pair in jobs.values() for y in pair))
    ans = {}
    for i in range(0, len(work), 750):
        ans.update(run(g, work[i : i + 750], limit))
    return {k: dict(ans[p], activation=ans[t]["verdict"]) for k, (p, t) in jobs.items()}
