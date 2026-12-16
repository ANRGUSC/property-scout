import json, sys
from pathlib import Path
from cases import CASES

d = Path(sys.argv[1])
scores = {}
for arm in ["A", "B", "auto"]:
    counts = [0] * 4
    perf = {}
    for g, (repo, _, _, cases) in CASES.items():
        test = lambda label: json.loads((d / f"{g}-{label}.json").read_text())[arm]
        clean = test("clean")
        assert len(clean) == 10 and all(x["verdict"] == "Verified" for x in clean)
        sub = {}
        for c in cases:
            a = test(c[0])
            if isinstance(a, dict):
                assert (
                    arm == "auto"
                    and c[0] == "flip-decision"
                    and "assertion" in a["error"]
                )
                sub[c[0]] = "error"
                continue
            assert [i["name"] for i in a] == [i["name"] for i in clean]
            hits = [i + 1 for i, x in enumerate(a) if x["verdict"] == "Violated"]
            sub[c[0]] = hits
            if c[0] == "equivalent":
                assert not hits
            else:
                for i, k in enumerate([1, 3, 5, 10]):
                    counts[i] += int(bool(hits) and hits[0] <= k)
        perf[repo] = sub
    print(arm, counts, perf)
    scores[arm] = dict(top=counts, cases=perf)
(d / "scores.json").write_text(json.dumps(scores, indent=2))
