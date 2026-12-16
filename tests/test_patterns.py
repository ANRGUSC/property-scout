"""An independent finite-interval oracle on eventually-empty lassos."""

import unittest, random, itertools
from scout.patterns import Query, ARITY, SCOPES, N, render
from scout.engine import run
from scout.adapters import graph
from scout.compare import compare
from scout.miner import analysis, propose


def reference(q, seq, kinds):
    # Last row repeats forever with no observations. Each eventuality,
    # episode, enabling pair or violation has a representative in this prefix.
    h = len(seq)
    loc = lambda a: [i for i, m in enumerate(seq) if a in m]
    if q.scope == "global":
        intervals = [(0, h)]
    elif q.scope == "before":
        intervals = [(0, loc(q.bounds[0])[0])] if loc(q.bounds[0]) else []
    else:
        a = q.bounds[0]
        shift = int(kinds[a] == "step")
        if q.scope == "after":
            intervals = [(i + shift, h) for i in loc(a)[:1]]
        else:
            intervals = []
            for i in loc(a):
                ends = [j for j in loc(q.bounds[1]) if j >= i]
                if ends and ends[0] == i:
                    continue
                if ends or q.scope == "after-until":
                    intervals.append((i + shift, ends[0] if ends else h))
    val = True
    exercise = False
    delayed = False
    for l, r in intervals:
        f = q.family
        pts = list(range(l, r))
        sets = [[i for i in pts if x in seq[i]] for x in q.args]
        p, s, t, z = (sets + [[]] * 4)[:4]
        premise = pts
        if f == "absence":
            ok = not p
        elif f == "universality":
            ok = p == pts
        elif f == "existence":
            ok = bool(p)
        elif f == "bounded":
            premise = p
            ok = sum(kinds[q.args[0]] == "step" or i - 1 not in p for i in p) <= q.limit
        elif f == "precedence":
            premise = s
            ok = all(any(i <= j for i in p) for j in s)
        elif f == "precedence21":
            premise = t
            ok = all(any(i < j <= k for i in p for j in s) for k in t)
        elif f == "precedence12":
            premise = [j for j in s if any(j < k for k in t)]
            ok = all(any(i <= j for i in p) for j in premise)
        elif f in ("response", "constrained"):
            premise = p
            ok = all(
                any(
                    i <= j and (f == "response" or not any(i <= k < j for k in t))
                    for j in s
                )
                for i in p
            )
            delayed |= bool(set(p) - set(s))
        elif f == "response21":
            premise = [i for i in p if any(i < j for j in s)]
            ok = all(any(i < j <= k for j in s for k in t) for i in premise)
        elif f in ("response12", "constrained12"):
            premise = p
            ok = all(
                any(
                    i <= j < k and (f == "response12" or not any(j <= a < k for a in z))
                    for j in s
                    for k in t
                )
                for i in p
            )
        elif f == "guard":
            premise = p
            ok = set(p) <= set(s)
        elif f == "exclusion":
            premise = p + s
            ok = not (set(p) & set(s))
        elif f == "stability":
            premise = p
            ok = not p
        elif f in ("recurrence", "stabilization"):
            ok = False
        else:
            raise ValueError(f)
        val &= ok
        exercise |= bool(premise)
    return val, exercise, delayed


def chain(seq, kinds):
    return graph(
        [0],
        lambda i: [(str(i), i + 1)] if i + 1 < len(seq) else [],
        {k: (lambda i, k=k: k in seq[i]) for k, v in kinds.items() if v == "state"},
        {
            k: (lambda i, a, j, k=k: k in seq[i])
            for k, v in kinds.items()
            if v == "step"
        },
    )


def sweep(trials):
    rng = random.Random(813)
    n = 0
    counts = {}
    for index in range(trials):
        kinds = {k: ("step" if rng.randrange(2) else "state") for k in "pstzqr"}
        seq = [{k for k in kinds if rng.random() < 0.38} for _ in range(5)] + [set()]
        g = chain(seq, kinds)
        tests = []
        for family, arity in ARITY.items():
            for scope, num in SCOPES.items():
                if (
                    family in ("stability", "recurrence", "stabilization")
                    and scope != "global"
                ):
                    continue
                b = ("r",) if scope == "before" else tuple("qr"[:num])
                for limit in ([1, 2] if family == "bounded" else [1]):
                    q = Query(family, tuple("pstz"[:arity]), scope, b, limit)
                    actual = q.compile(kinds)
                    expected = reference(q, seq, kinds)
                    for f, want in zip(actual, expected):
                        if f is not None:
                            tests.append((q, f, want))
        values = run(g, [(f, ()) for _, f, _ in tests])
        for q, f, want in tests:
            got = values[f, ()]["verdict"]
            if got != ("Verified" if want else "Violated"):
                raise AssertionError((q, kinds, seq, render(f), want, got))
            n += 1
            counts[(q.family, q.scope)] = counts.get((q.family, q.scope), 0) + 1
    return n, len(counts)


class PatternTests(unittest.TestCase):
    def test_reference(self):
        self.assertGreater(sweep(16)[0], 1000)

    def test_scope(self):
        kinds = dict(p="state", q="state", r="state", s="state")

        def test(seq, f, scope, args):
            g = chain(list(seq) + [set()], kinds)
            form = Query(f, args, scope, ("q", "r")).compile(kinds)[0]
            return run(g, [(form, ())])[form, ()]["verdict"]

        self.assertEqual(test(["qp"], "absence", "between", ("p",)), "Verified")
        self.assertEqual(test(["qp"], "absence", "after-until", ("p",)), "Violated")
        self.assertEqual(
            test(["qp", "rs"], "response", "between", ("p", "s")), "Violated"
        )

    def test_consecutive_actions(self):
        for kind, answer in (("step", "Violated"), ("state", "Verified")):
            g = chain(["p", "p", ""], {"p": kind})
            f = Query("bounded", ("p",)).compile(g["atoms"])[0]
            self.assertEqual(run(g, [(f, ())])[f, ()]["verdict"], answer)

    def test_no_fake_success(self):
        g = chain(["", ""], dict(p="state", s="state"))
        r = analysis(g, dict(roles={"p": "start", "s": "outcome"}))
        c = next(c for c in r["cards"] if c["formula"] == "G (p → F s)")
        self.assertEqual(c["status"], "unexercised")

    def test_key(self):
        g = chain(["a", "b", ""], dict(a="step", b="step"))
        p = dict(roles={"a": "start", "b": "effect"}, keys={"a": "tx1", "b": "tx2"})
        cand, _, rejected = propose(g, p)
        self.assertTrue(any(r == "cross-key" for r, q in rejected))
        self.assertNotIn(Query("response", ("a", "b")), cand)

    def test_budget(self):
        g = chain(["p", "p", ""], dict(p="state"))
        f = Query("recurrence", ("p",)).compile(g["atoms"])[0]
        self.assertEqual(run(g, [(f, ())], limit=1)[f, ()]["verdict"], "Inconclusive")
        with self.assertRaises(ValueError):
            graph([0], lambda s: [("go", s + 1)], {"p": bool}, {}, bound=3)

    def test_mode_and_fairness(self):
        g = graph(
            [0],
            lambda s: [[("lose", 1), ("send", 2)], [("retry", 0)], []][s],
            {"end": lambda s: s == 2},
            {"deliver": lambda s, a, t: a == "send"},
        )
        f = Query("existence", ("end",)).compile(g["atoms"])[0]
        jobs = [(f, fs) for fs in [(), (("deliver", False),), (("deliver", True),)]]
        self.assertEqual(
            [x["verdict"] for x in run(g, jobs).values()],
            ["Violated", "Violated", "Verified"],
        )
        g["mode"] = "Tlc"
        self.assertEqual(run(g, jobs)[jobs[-1]]["verdict"], "Violated")

    def test_compare(self):
        a = chain(["p", ""], {"p": "state"})
        b = chain(["", ""], {"p": "state"})
        self.assertFalse(compare(a, b)["equivalent"])
        self.assertTrue(compare(a, a)["equivalent"])


if __name__ == "__main__":
    unittest.main()
