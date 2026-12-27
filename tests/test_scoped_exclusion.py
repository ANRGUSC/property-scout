"""Synthetic profile checks. No graph execution."""

from dataclasses import asdict
import unittest

from scout.miner import propose
from scout.patterns import Query


class ScopedExclusion(unittest.TestCase):
    def setUp(self):
        self.kinds = dict.fromkeys("azqr", "state")
        self.profile = {"roles": dict.fromkeys(self.kinds, "peer"), "windows": []}
        self.reverse = Query("exclusion", ("z", "a"), "between", ("r", "q"))
        self.canonical = Query("exclusion", ("a", "z"), "between", ("r", "q"))

    def proposals(self, *queries):
        extra = [asdict(q) for q in queries]
        return propose({"atoms": self.kinds}, dict(self.profile, extra=extra))

    def test_order_and_priority(self):
        for scope, bounds in [("before", ("r",)), ("after", ("q",)),
                              ("between", ("r", "q")), ("after-until", ("r", "q"))]:
            with self.subTest(scope=scope):
                canonical = Query("exclusion", ("a", "z"), scope, bounds)
                reverse = Query("exclusion", ("z", "a"), scope, bounds)
                candidates, _, _ = self.proposals(reverse)
                self.assertEqual(candidates, self.proposals(canonical)[0])
                self.assertEqual(candidates[canonical], 8)

    def test_repeated_extras(self):
        normal, raw, rejected = self.proposals()
        for first, second in [(self.reverse, self.canonical),
                              (self.canonical, self.reverse),
                              (self.reverse, self.reverse)]:
            candidates, counts, rejects = self.proposals(first, second)
            self.assertEqual(candidates, {**normal, self.canonical: 8})
            self.assertEqual(counts["exclusion"], raw["exclusion"] + 2)
            self.assertEqual(rejects, rejected + [("duplicate", asdict(second))])

    def test_global_unchanged(self):
        reverse = Query("exclusion", ("z", "a"))
        normal, _, rejected = self.proposals()
        self.assertEqual(normal[Query("exclusion", ("a", "z"))], 10)
        self.assertIn(("symmetric duplicate", asdict(reverse)), rejected)
        pool, _, rejects = self.proposals(reverse)
        self.assertEqual(normal, pool)
        self.assertEqual(rejects, rejected + [("symmetric duplicate", asdict(reverse))])

    def test_invalid_inputs(self):
        for args, reason in [(("z",), "wrong property"), (("z", "v"), "undeclared")]:
            extra = [dict(asdict(self.reverse), args=args)]
            with self.assertRaisesRegex(ValueError, reason):
                propose({"atoms": self.kinds}, dict(self.profile, extra=extra))
        reuse = Query("exclusion", ("z", "q"), "after", ("q",))
        self.assertIn(("self or boundary reuse", asdict(reuse)), self.proposals(reuse)[2])
        self.kinds["a"] = "step"
        self.assertIn(("edge co-occurrence omitted", asdict(self.reverse)),
                      self.proposals(self.reverse)[2])
