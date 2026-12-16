"""Freeze discovery and rankings before constructing or scoring alternatives."""

import sys, json, csv, time, subprocess, argparse, gzip
from pathlib import Path
from collections import Counter
from math import comb
from examples.lessons import LABS, lesson
from examples.raft import raft, extended, observe
from examples.rust_models import rust_graph, MUTATIONS
from scout.engine import run
from scout.miner import analysis, requery, variants, Query
from scout.adapters import fingerprint, auto_profile
from scout.compare import compare
from scout.inventory import scan

ROOT = Path(__file__).resolve().parent
PINS = {
    "stateright-frontends": "94417d7d7a6c2ba6d3488f12ac5584562983e4d9",
    "stateright-tl": "0dd29efec94915701699186725b6426235737f91",
    "sdde": "a209f15ee157b230966ea9afb201d1064857aca8",
    "espnow-protocols-rust": "f54dda2aa9d5f9e83ceffd600c61083a43621aaf",
}
SCENARIOS = LABS + ["raft", "base", "deadline", "reliable"]
ALTS = {k: [k + "-fault"] for k in LABS} | dict(
    raft=["overlap", "migration"],
    base=["payout", "early_close"],
    deadline=["no_refund"],
    reliable=["any_yes", "omit_r", "no_abort_report", "loss"],
)
NAMES = dict(
    counter="Fourth increment",
    mutex="Overlapping critical sections",
    delivery="Stale acknowledgement",
    election="Voter casts two votes",
    commit="Recovery forgets the decision",
    consensus="Ballot ignores old accepts",
    framing="Skip CRC check",
    repair="Apply retry twice",
    overlap="Allow simultaneous outages",
    migration="Rewrite a committed payload",
    payout="Reduce seller payout by one",
    early_close="Approve with only buyer funded",
    no_refund="Move refund past clock bound",
    any_yes="Any yes permits commit",
    omit_r="Count R as yes without a vote",
    no_abort_report="Suppress participant aborts",
    loss="Permit loss of final decisions",
)
KS = [1, 3, 5, 10, 20]


def save(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    p.write_bytes(gzip.compress(raw, mtime=0) if p.suffix == ".gz" else raw)


def read(p):
    return json.loads(
        gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
    )


def prob(n, d, k):
    if not n:
        return 0.0
    k = min(n, k)
    return 1 - comb(n - d, k) / comb(n, k)


def metric(report, result):
    passed = {c["id"] for c in report["cards"] if c["id"] in result}
    live = {
        c["id"]
        for c in report["cards"]
        if c["id"] in passed
        and c["trials"][c["assumption"]]["activation"] == "Violated"
    }
    ranked = [c["id"] for c in report["cards"] if c["rank"]]
    hit = {i for i, v in result.items() if v["verdict"] == "Violated"}
    score_only = [
        c["id"]
        for c in sorted(report["cards"], key=lambda c: (-c["score"], c["id"]))
        if c["rank"]
    ]
    first = next((r for r, x in enumerate(ranked, 1) if x in hit), None)
    return dict(
        passed=len(passed),
        exercised=len(live),
        pool=len(ranked),
        all_hits=len(hit),
        live_hits=len(live & hit),
        hits=len(set(ranked) & hit),
        first=first,
        first_id=ranked[first - 1] if first else None,
        unresolved=sum(v["verdict"] == "Inconclusive" for v in result.values()),
        curves={
            str(k): dict(
                ranked=int(bool(hit & set(ranked[:k]))),
                random=prob(len(passed), len(hit), k),
                live_random=prob(len(live), len(hit & live), k),
                score=int(bool(hit & set(score_only[:k]))),
                pool_random=prob(len(ranked), len(hit & set(ranked)), k),
            )
            for k in KS
        },
    )


def crosscheck(g, r):
    jobs = {}
    for c in r["cards"]:
        q = c["query"]
        if q["scope"] != "global" or q["family"] not in (
            "absence",
            "universality",
            "response",
            "existence",
            "stabilization",
            "recurrence",
        ):
            continue
        if any(g["atoms"][i] != "state" for i in q["args"]):
            continue
        obj = Query(q["family"], tuple(q["args"]))
        expr = obj.compile(g["atoms"])[0]
        if obj.family == "response":
            expr = ("leads_to", *obj.args)
        for a, fair in variants(obj, r["profile"]):
            jobs[(expr, fair)] = c["trials"][a]["verdict"]
    ans = run(g, jobs, backend="stateright")
    counts = Counter()
    for k, v in ans.items():
        if "Inconclusive" in (v["verdict"], jobs[k]):
            counts["unknown"] += 1
        elif v["verdict"] != jobs[k]:
            raise AssertionError((k, v, jobs[k]))
        else:
            counts["agreed"] += 1
    return counts


def make_graph(repos, records, name, variant=None):
    if name in LABS:
        return lesson(name, bool(variant))
    if name == "raft":
        return extended(records / ((variant or "rolling") + ".json"))
    if name == "thin":
        return raft(records / ((variant or "rolling") + ".json"))
    if variant == "loss":
        return rust_graph(repos, "loss")
    return rust_graph(repos, name, variant)


def summarize(rows, field, subset):
    select = [r[field] for r in rows if r["kind"] in subset]
    return {
        "n": len(select),
        "any": sum(bool(r["first"]) for r in select),
        "curves": {
            str(k): {
                label: round(sum(r["curves"][str(k)][label] for r in select), 4)
                for label in ("random", "live_random", "pool_random", "score", "ranked")
            }
            for k in KS
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", type=Path, default=ROOT.parent)
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--records", type=Path, help="reuse locally recorded Go graphs")
    ap.add_argument(
        "--frozen",
        action="store_true",
        help="reuse included scout graphs, rerun discovery and all checks",
    )
    args = ap.parse_args()
    out = args.out.resolve()
    repos = args.repos.resolve()
    out.mkdir(parents=True, exist_ok=True)
    records = out / "records"
    start = time.monotonic()
    if not args.frozen:
        for repo, rev in PINS.items():
            actual = subprocess.check_output(
                ["git", "-C", str(repos / repo), "rev-parse", "HEAD"], text=True
            ).strip()
            if actual != rev:
                raise ValueError("unexpected revision of " + repo)
            if subprocess.check_output(
                [
                    "git",
                    "-C",
                    str(repos / repo),
                    "status",
                    "--porcelain",
                    "--untracked-files=no",
                ],
                text=True,
            ).strip():
                raise ValueError("tracked edits to " + repo)
        if args.records:
            for x in ("rolling", "overlap", "migration"):
                save(records / (x + ".json"), read(args.records / (x + ".json")))
        else:
            observe(repos, records)
        for rel in [
            "stateright-frontends/go/examples/raft",
            "stateright-frontends/python",
            "sdde/model-check",
            "espnow-protocols-rust/protocols/two-phase-commit",
        ]:
            save(
                out / "inventory" / (rel.replace("/", "-") + ".json.gz"),
                scan(repos / rel),
            )

    def model(name, variant=None):
        path = Path("graphs") / (name + ("-" + variant if variant else "") + ".json.gz")
        if args.frozen:
            g, p = read(ROOT / "results" / path)
        else:
            g, p = make_graph(repos, records, name, variant)
        save(out / path, (g, p))
        return g, p

    manifest = {}
    rows = []
    summary = {}
    metadata = {}
    for name in SCENARIOS + ["thin"]:
        g, p = model(name)
        for mode in ["typed", "auto"] if name != "thin" else ["typed"]:
            t0 = time.monotonic()
            r = analysis(g, p if mode == "typed" else auto_profile(g), budget=1500)
            if mode == "typed":
                r["upstream"] = crosscheck(g, r)
            r["seconds"] = round(time.monotonic() - t0, 3)
            save(out / mode / (name + ".json.gz"), r)
            frozen = [
                (c["id"], c["assumption"], c["rank"], c["status"]) for c in r["cards"]
            ]
            manifest[mode + "/" + name] = dict(
                graph=r["graph"],
                ranking=fingerprint(frozen),
                profile=fingerprint(r["profile"]),
            )
            print(
                name,
                mode,
                r["states"],
                r["checked"],
                r["counts"],
                r["seconds"],
                flush=True,
            )
            if mode == "typed":
                summary[name] = {
                    k: r[k]
                    for k in (
                        "graph",
                        "mode",
                        "states",
                        "edges",
                        "generated",
                        "precheck",
                        "checked",
                        "jobs",
                        "counts",
                        "traces",
                        "upstream",
                        "seconds",
                    )
                }
    save(out / "freeze.json", manifest)
    for name in SCENARIOS + ["thin"]:
        clean, _ = model(name)
        for fault in ALTS.get(name, ["migration"]):
            g, _ = model(name, fault)
            row = dict(
                model=name,
                variant=fault,
                label=NAMES.get(fault, NAMES.get(name)),
                kind=(
                    "ablation"
                    if name == "thin"
                    else (
                        "environment"
                        if fault == "loss"
                        else "provided" if name in LABS + ["raft"] else "seeded"
                    )
                ),
                graph=fingerprint(g),
                states=len(g["rows"]),
            )
            for mode in ["typed", "auto"] if name != "thin" else ["typed"]:
                r = read(out / mode / (name + ".json.gz"))
                if fingerprint(clean) != r["graph"]:
                    raise RuntimeError("clean graph changed")
                result = requery(g, r)
                save(out / mode / (name + "-" + fault + ".json.gz"), result)
                row[mode] = metric(r, result)
            if fault == "migration":
                save(out / (name + "-comparison.json"), compare(clean, g))
            print(
                name,
                fault,
                "first",
                row["typed"]["first"],
                "auto",
                row.get("auto", {}).get("first"),
                flush=True,
            )
            rows.append(row)
    total = {
        mode: summarize(rows, mode, ["provided", "seeded"])
        for mode in ("typed", "auto")
    }
    times = round(time.monotonic() - start, 2)
    save(
        out / "summary.json",
        dict(pins=PINS, models=summary, faults=rows, aggregate=total, seconds=times),
    )
    print(total, "wall", times)
    with (out / "review.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "model",
                "rank",
                "id",
                "pattern",
                "scope",
                "atoms",
                "formula",
                "assumption",
                "retain / revise / reject",
                "reason",
                "intent source",
            ]
        )
        for name in SCENARIOS:
            for c in read(out / "typed" / (name + ".json.gz"))["cards"]:
                if c["rank"] and c["rank"] <= 10:
                    q = c["query"]
                    w.writerow(
                        [
                            name,
                            c["rank"],
                            c["id"],
                            q["family"],
                            q["scope"],
                            " ".join(q["args"]),
                            c["formula"],
                            c["assumption"],
                            "",
                            "",
                            "",
                        ]
                    )


if __name__ == "__main__":
    main()
