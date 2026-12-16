"""Extended, reproducible semantic checks, beyond the quick unit tests."""

from test_patterns import sweep, chain
from scout.patterns import Query, SCOPES, ARITY
from scout.contrast import parallel
from scout.engine import run
from pathlib import Path
import json, random, sys


def main():
    rng = random.Random(27)
    names = "pstzqr"
    n, cells = sweep(128)
    kinds = {s: "state" if s in "pqz" else "step" for s in names}
    forms = []
    for family, arity in ARITY.items():
        for scope, count in SCOPES.items():
            if family in ("stability", "recurrence", "stabilization") and count:
                continue
            bounds = ("r",) if scope == "before" else tuple("qr"[:count])
            forms.append(
                Query(family, tuple(names[:arity]), scope, bounds).compile(kinds)[0]
            )
    words = [
        [{s for s in names if rng.random() < 0.45} for i in range(5)]
        + [{s for s in "pqz" if rng.random() < 0.5}]
        for i in range(48)
    ]
    batch = parallel(words, kinds)
    for i, w in enumerate(words):
        g = chain(w, kinds)
        seen = run(g, [(f, ()) for f in forms])
        for f in forms:
            bit = (batch(f)[0] >> i) & 1
            assert seen[f, ()]["verdict"] == ("Verified" if bit else "Violated"), (
                f,
                i,
                w,
            )
    report = dict(
        interval_checks=n,
        distinct_pattern_scopes=cells,
        bitset_checks=len(forms) * len(words),
    )
    print(report)
    (
        (
            Path(sys.argv[1])
            if len(sys.argv) > 1
            else Path(__file__).resolve().parents[1] / "results"
        )
        / "validation.json"
    ).write_text(json.dumps(report))


if __name__ == "__main__":
    main()
