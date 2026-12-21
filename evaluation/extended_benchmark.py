"""Matched-graph benchmark of the extended verifier, using frozen fixtures.

Run from repository root as python -m evaluation.extended_benchmark.
The second panel uses purely mathematical finite examples (not real systems).
No target implementation is changed or network service exercised.
"""
import argparse
import gzip
import io
import json
import os
import subprocess
from pathlib import Path
import platform
import statistics
import tempfile
import time

from scout.adapters import fingerprint, graph, quotient
from scout.branching import discover, recheck
from scout.engine import frontend, run
from scout.miner import analysis, requery

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes())


def timed(fn, *args, **kwargs):
    start = time.perf_counter()
    value = fn(*args, **kwargs)
    return value, round(time.perf_counter() - start, 6)


def eligible(c):
    return c["exercised"] and c["result"]["verdict"] == "Verified"


def ltl_hits(g, report):
    checks = requery(g, report, only_ranked=True)
    cards = sorted((c for c in report["cards"] if c["rank"]), key=lambda c: c["rank"])
    return dict(checked=len(checks),
                inconclusive=sum(r["verdict"] == "Inconclusive" for r in checks.values()),
                hits=[c["rank"] for c in cards
                      if checks[c["id"]]["verdict"] == "Violated"])


def branch_hits(g, report):
    diff = recheck(g, report)
    candidates = [c for c in report["cards"] if eligible(c)]
    return dict(checked=len(report["cards"]), eligible=len(candidates),
                inconclusive=len(diff["inconclusive"]),
                hits=[i for i, c in enumerate(candidates, 1) if c["id"] in diff["regressions"]])


def summary(rows):
    def hit(row, key, max_rank):
        return any(x <= max_rank for x in row[key]["hits"])
    return dict(n=len(rows),
                ltl_top10=sum(hit(r, "ltl", 10) for r in rows),
                ltl_all_ranked=sum(hit(r, "ltl", float("inf")) for r in rows),
                branching=sum(bool(r["branch"]["hits"]) for r in rows),
                union_top10_plus_branching=sum(hit(r, "ltl", 10) or bool(r["branch"]["hits"]) for r in rows),
                union_all_plus_branching=sum(bool(r["ltl"]["hits"] or r["branch"]["hits"]) for r in rows),
                matched_at_most10=sum(hit(r, "ltl", 5) or hit(r, "branch", 5) for r in rows),
                inconclusive=sum(r["ltl"]["inconclusive"] + r["branch"]["inconclusive"] for r in rows))


def frozen():
    directory = ROOT / "results"
    old = read(directory / "summary.json")
    fixtures = [f for f in old["faults"] if f["kind"] in ("provided", "seeded")]
    baselines, rows = {}, []
    for name in dict.fromkeys(f["model"] for f in fixtures):
        g, _ = read(directory / "graphs" / (name + ".json.gz"))
        r = read(directory / "auto" / (name + ".json.gz"))
        assert fingerprint(g) == r["graph"]
        b, seconds = timed(discover, g, budget=30)
        baselines[name] = (r, b, dict(states=len(g["rows"]), candidates=b["candidates"],
                                     checked=len(b["cards"]), eligible=sum(eligible(c) for c in b["cards"]),
                                     branch_discovery_seconds=seconds))
    for f in fixtures:
        name, variant = f["model"], f["variant"]
        g, _ = read(directory / "graphs" / (name + "-" + variant + ".json.gz"))
        assert fingerprint(g) == f["graph"]
        r, b, _ = baselines[name]
        ltl, lt = timed(ltl_hits, g, r)
        branch, bt = timed(branch_hits, g, b)
        # Historical baseline used the exact same frozen ranked formulas.
        historical = f["auto"]["first"]
        assert min(ltl["hits"], default=None) == historical, (name, variant, ltl, historical)
        rows.append(dict(model=name, variant=variant, states=len(g["rows"]), ltl=ltl,
                         branch=branch, ltl_seconds=lt, branch_seconds=bt))
        print(name, variant, "LTL", bool(ltl["hits"]), "branch", bool(branch["hits"]), flush=True)
    return dict(scope="existing frozen graph fixtures; no source mutations executed",
                baselines={k:v[2] for k,v in baselines.items()}, rows=rows,
                aggregate=summary(rows))


def branch_pair(conditional=False, altered=False, equivalent=False):
    # Both versions admit exactly the same visible infinite words.
    # The second version duplicates an observationally identical wait state
    # but removes its possible finish. There is still an infinite wait path
    # in the reference. No history or scheduling fairness assumptions.
    start = "unready" if conditional else "wait"
    transitions = {"unready": [("wait", "unready"), ("begin", "wait")],
                   "wait": [("wait", "wait"), ("finish", "done")],
                   "trap": [("wait", "trap")], "done": [("wait", "done")]}
    if altered or equivalent:
        transitions["wait"].append(("wait", "trap"))
    if equivalent:
        transitions["trap"].append(("finish", "done"))
    states = {"complete": lambda s: s == "done"}
    if conditional:
        states["start"] = lambda s: s in ("wait", "trap")
        # An unready initial state genuinely has no way to complete only
        # on a second initial branch; conditional checks must allow it.
        transitions["unready"].append(("wait", "idle"))
        transitions["idle"] = [("wait", "idle")]
    return graph([start], transitions.__getitem__, states,
                 {"wait": lambda s,a,t:a == "wait", "finish": lambda s,a,t:a == "finish",
                  **({"begin": lambda s,a,t:a == "begin"} if conditional else {})})


def synthetic_branching():
    rows = []
    for conditional in (False, True):
        g, h = branch_pair(conditional), branch_pair(conditional, True)
        r = analysis(g, budget=1500)
        b = discover(g)
        l = ltl_hits(h, r)
        d = branch_hits(h, b)
        assert not l["hits"] and d["hits"]
        control = branch_hits(branch_pair(conditional, equivalent=True), b)
        assert not control["hits"]
        rows.append(dict(contract="conditional recoverability" if conditional else "recoverability",
                         states=[len(g["rows"]),len(h["rows"])], ltl=l,
                         branch=d, clean_control=control))
    return rows


def sequence(events, kind, vocabulary=()):
    """Toy event chain; LTL sees event kind, history mapping retains values."""
    def event_type(e):
        if kind == "transactions":
            return "transaction"
        return "invoke" if "invoke" in e else "return"
    labels = [f"{event_type(e)} {json.dumps(e, sort_keys=True)}" for e in events]
    mapping = dict(kind=kind, actions=dict(zip(labels, events)))
    if kind != "transactions":
        mapping["initial"] = 0
    g = graph([0], lambda s: [(labels[s], s+1)] if s < len(labels) else [],
              {"complete": lambda s:s == len(labels)},
              {k:(lambda s,a,t,k=k:a.startswith(k+" ")) for k in sorted({event_type(e) for e in events})}
              | {f"detail {label}": (lambda s,a,t,label=label:a == label) for label in vocabulary})
    return g, mapping


def operations(*ops):
    events = []
    for client, op, value in ops:
        e = dict(invoke=client, op=op)
        if op == "write":
            e["value"] = value
        events += [e, {"return": client}]
        if op == "read":
            events[-1]["value"] = value
    return events


def history_examples():
    # Mathematical contract examples adapted from the backend test suite.
    # All values, clients, keys are abstract; no system-specific behavior.
    return [
        ("register", "register", operations((1,"write",1),(2,"read",1)),
         operations((1,"write",1),(2,"read",0)), None),
        ("read-your-writes","session",operations((1,"write",1),(1,"read",1)),
         operations((1,"write",1),(1,"read",0)),"read-your-writes"),
        ("monotonic-reads","session",operations((1,"read",1),(1,"read",1)),
         operations((1,"read",1),(1,"read",0)),"monotonic-reads"),
        ("G1a","transactions",[{"writes":{"x":1},"aborted":True},{"reads":{"x":0}}],
         [{"writes":{"x":1},"aborted":True},{"reads":{"x":1}}],"G1a"),
        ("G1c","transactions",[{"reads":{"x":0},"writes":{"y":1}},{"reads":{"y":1},"writes":{"x":1}}],
         [{"reads":{"x":1},"writes":{"y":1}},{"reads":{"y":1},"writes":{"x":1}}],"G1c"),
        ("G-single","transactions",[{"writes":{"x":1,"y":1}},{"reads":{"x":1,"y":1}}],
         [{"writes":{"x":1,"y":1}},{"reads":{"x":1,"y":0}}],"G-single"),
        ("P4","transactions",[{"reads":{"x":1},"writes":{"x":2}},{"reads":{"x":0},"writes":{"x":1}}],
         [{"reads":{"x":0},"writes":{"x":2}},{"reads":{"x":0},"writes":{"x":1}}],"P4"),
        ("G2-item","transactions",[{"reads":{"x":0},"writes":{"y":1}},{"reads":{"y":1},"writes":{"x":1}}],
         [{"reads":{"x":0},"writes":{"y":1}},{"reads":{"y":0},"writes":{"x":1}}],"G2-item"),
        ("Long Fork","transactions",[{"writes":{"x":1}},{"writes":{"y":1}},{"reads":{"x":1,"y":0}},{"reads":{"x":1,"y":1}}],
         [{"writes":{"x":1}},{"writes":{"y":1}},{"reads":{"x":1,"y":0}},{"reads":{"x":0,"y":1}}],"Long Fork"),
    ]


def synthetic_histories():
    frontend()
    from histories import run, status
    rows = []
    for name, kind, clean, changed, expected in history_examples():
        # Additional legitimate numeric renaming control, preserving order
        # and the initial value zero. This is not an identical graph.
        def rename(events):
            alt = json.loads(json.dumps(events))
            for event in alt:
                if "value" in event:
                    event["value"] *= 2
                for f in ("reads", "writes"):
                    if f in event:
                        event[f] = {k: v*2 for k,v in event[f].items()}
            return alt
        control = rename(clean)
        g, mapping = sequence(clean, kind)
        h, other = sequence(changed, kind)
        report = analysis(g, budget=1500)
        ltl = ltl_hits(h, report)
        assert not ltl["hits"]
        # Give the LTL baseline the event-value vocabulary from the entire
        # controlled example, a deliberately favorable schema (not blind).
        # It can learn value-specific trace properties but not a supplied
        # general history contract.
        k, cm = sequence(control, kind)
        vocab = sorted(set(mapping["actions"]) | set(other["actions"]) | set(cm["actions"]))
        rg, _ = sequence(clean, kind, vocab)
        rh, _ = sequence(changed, kind, vocab)
        rc, _ = sequence(control, kind, vocab)
        rr = analysis(rg, budget=1500)
        rich_ltl = ltl_hits(rh, rr)
        rich_control = ltl_hits(rc, rr)
        # History results include coverage in addition to the verdict.
        def check(graph, bindings):
            out = io.StringIO()
            counts = run(graph, bindings, 64, 1000, out,
                         os.environ.get("SCOUT_HISTORY", "stateright-history"))
            return status(counts), [json.loads(line)["report"] for line in out.getvalue().splitlines()], counts
        base, a, ac = check(g, mapping)
        altered, b, bc = check(h, other)
        legal, _, cc = check(k, cm)
        findings = sorted({f["kind"] for r in b for f in r["findings"]})
        assert base == 0 and altered == 1 and legal == 0, (name, a, b)
        if expected:
            assert expected in findings, (name, findings)
        rows.append(dict(contract=name, ltl=ltl, ltl_value_observations=rich_ltl,
                         ltl_value_legal_control=rich_control, history_clean=base,
                         history_legal_control=legal, history_altered=altered,
                         findings=findings, clean_coverage=ac, changed_coverage=bc,
                         control_coverage=cc))
    return rows


def symmetry():
    """Equivalent replicas of a two-state mathematical model, complete first."""
    results = []
    for n in (10,100,1000):
        g = graph([(i,False) for i in range(n)],
                  lambda s: [] if s[1] else [("finish",(s[0],True))],
                  {"done":lambda s:s[1]}, {})
        partition = [int("done" in r["truth"]) for r in g["rows"]]
        (h,_), audit_seconds = timed(quotient,g,partition)
        f = ("eventually","done")
        def check(model):
            return (run(model,[(f,())])[(f,())]["verdict"],
                    run(model,[("done",())],kind="recover")[("done",())]["verdict"])
        baseline, reduced = [], []
        for _ in range(5):
            a,t = timed(check,g)
            b,u = timed(check,h)
            assert a == b == ("Verified","Verified")
            baseline.append(t)
            reduced.append(u)
        results.append(dict(copies=n, before=len(g["rows"]),after=len(h["rows"]),
                            audit_seconds=audit_seconds,
                            before_median_seconds=statistics.median(baseline),
                            after_median_seconds=statistics.median(reduced)))
    return results


def driver_coverage(raft, prepare_vote):
    """Run only unchanged trusted sources. Different graphs, not speed A/B."""
    from scout.generate import discover as api, generate as legacy
    from scout.fault_driver import generate as rich
    rows = []
    for model, source in (("raft", raft), ("prepare-vote", prepare_vote)):
        source = source.resolve()
        spec, = api(source)
        revision = subprocess.check_output(["git","rev-parse","HEAD"],
                                           cwd=source,text=True).strip()
        dirty = subprocess.check_output(["git","status","--porcelain"],
                                        cwd=source,text=True).strip()
        if dirty:
            raise ValueError("use an unchanged source checkout for "+model)
        for case in spec["scenarios"] + ["extended"]:
            times = []
            hashes = set()
            for _ in range(3):
                with tempfile.TemporaryDirectory() as tmp:
                    d = Path(tmp)
                    start = time.perf_counter()
                    if case == "extended":
                        g, _ = rich(source,d/"graph.json")
                    else:
                        g, _, _ = legacy(source,spec,case,d)
                    times.append(round(time.perf_counter()-start,6))
                    hashes.add(fingerprint(g))
            assert len(hashes) == 1
            rows.append(dict(model=model, case=case, source_revision=revision,
                             graph=hashes.pop(), states=len(g["rows"]),
                             edges=sum(len(r["actions"]) for r in g["rows"]),
                             state_observations=sum(k == "state" for k in g["atoms"].values()),
                             step_observations=sum(k == "step" for k in g["atoms"].values()),
                             action_families=sorted({a["name"].split(" ")[0] for r in g["rows"] for a in r["actions"]}),
                             seconds=times, median_seconds=statistics.median(times)))
            print(model,case,rows[-1]["states"],flush=True)
    return rows


def engine_comparison(old_engine):
    """Same LTL jobs, same Python client, same machine, two release engines."""
    directory = ROOT/"results"
    fixtures = [f for f in read(directory/"summary.json")["faults"]
                if f["kind"] in ("provided","seeded")]
    jobs = [(read(directory/"graphs"/(f["model"]+"-"+f["variant"]+".json.gz"))[0],
             read(directory/"auto"/(f["model"]+".json.gz"))) for f in fixtures]
    new = os.environ.get("SCOUT_ENGINE","stateright-engine")
    original = os.environ.get("SCOUT_ENGINE")
    old_engine = str(old_engine.resolve())
    measurements = {"old":[],"new":[]}
    reference = None
    try:
        for i in range(3):
            for which in (("old","new") if i%2 == 0 else ("new","old")):
                os.environ["SCOUT_ENGINE"] = old_engine if which=="old" else new
                start = time.perf_counter()
                result = [ltl_hits(g,r) for g,r in jobs]
                measurements[which].append(round(time.perf_counter()-start,6))
                if reference is None:
                    reference = result
                else:
                    assert result == reference, "LTL verdict drift"
                print("engine",which,measurements[which][-1],flush=True)
    finally:
        if original is None:
            os.environ.pop("SCOUT_ENGINE",None)
        else:
            os.environ["SCOUT_ENGINE"] = original
    medians = {k:statistics.median(v) for k,v in measurements.items()}
    return dict(old_frontend="94417d7d7a6c2ba6d3488f12ac5584562983e4d9",
                old_tl="0dd29efec94915701699186725b6426235737f91",
                new_frontend="0f71a036a204efaf4f9470151e1e750e59e365b8",
                new_tl="15a1d9b36decf867338e4113f81462b2a5670391",
                repeats=3, seconds=measurements, medians=medians, same_verdicts=True,
                new_over_old=medians["new"]/medians["old"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", type=Path, required=True)
    ap.add_argument("--old-engine", type=Path)
    ap.add_argument("--raft", type=Path)
    ap.add_argument("--prepare-vote", type=Path)
    args = ap.parse_args()
    if bool(args.raft) != bool(args.prepare_vote):
        ap.error("provide both driver checkouts or neither")
    rows = dict(schema="scout-extended-benchmark/1", platform=platform.platform(),
                frontend_revision=subprocess.check_output(["git","rev-parse","HEAD"],
                    cwd=frontend(), text=True).strip(),
                baseline_scout_revision="df90ce33f64483662492e175cd6e38909a0490aa",
                python=platform.python_version(), frozen=frozen(),
                branching=synthetic_branching(), histories=synthetic_histories(), symmetry=symmetry())
    if args.raft:
        rows["drivers"] = driver_coverage(args.raft,args.prepare_vote)
    if args.old_engine:
        rows["engine_comparison"] = engine_comparison(args.old_engine)
    # Reproduce outcomes independently of platform and timing noise.
    def outcomes(value):
        if isinstance(value, list):
            return [outcomes(x) for x in value]
        if isinstance(value, dict):
            return {k: outcomes(v) for k, v in value.items() if not k.endswith("_seconds")}
        return value

    expected = read(ROOT / "evaluation/extended-benchmark.json")
    for panel in ("frozen", "branching", "histories", "symmetry"):
        if outcomes(rows[panel]) != outcomes(expected[panel]):
            raise ValueError(f"changed extended benchmark results in {panel}")
    args.o.parent.mkdir(parents=True, exist_ok=True)
    args.o.write_text(json.dumps(rows, indent=2)+"\n")
    print(rows["frozen"]["aggregate"], flush=True)


if __name__ == "__main__":
    main()
