#!/usr/bin/env python3
"""Run the blinded workload with the public Stateright Python frontend."""
import argparse
import collections
import dataclasses
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(os.getenv("SCOUT_BENCH_REFERENCE", "reference")).resolve()
INPUT = Path(__file__).with_name("workload.py")
EXPECTED = "07ff654398303e70619999225177aa4bc9567f85a6f99383516eab42607b13e2"
MODES = "Terminal"
TIMEOUT = 60
TL_LIMITS = {"product_nodes": 30000, "product_edges": 150000}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def transition_rows(modeled, initial):
    todo = collections.deque([initial])
    rows, distances = {}, {initial: 0}
    while todo:
        state = todo.popleft()
        row = tuple(modeled(state))
        rows[state] = row
        for _, target in row:
            if target not in distances:
                distances[target] = distances[state] + 1
                todo.append(target)
    return rows, {
        "states": len(rows), "edges": sum(len(row) or 1 for row in rows.values()),
        "depth": max(distances.values()),
    }

def property_evidence(result, model, rows, accepted, delivered):
    trace = result.trace
    if trace is None:
        return None
    model.replay(trace, MODES)
    evidence = {"public_frontend_replay": True, "trace": dataclasses.asdict(trace)}
    endpoint = trace.prefix[-1].to if trace.prefix else trace.start
    if result.name == "R1":
        hops = trace.prefix + trace.cycle
        k = next(i for i,h in enumerate(hops) if h.action == "accept")
        # Later in the represented lasso covers all future states (accept cannot recur).
        require(k < len(trace.prefix) and not any(delivered(h.to) for h in hops[k:]),
                "R1 lasso does not demonstrate starvation")
        require(bool(trace.cycle), "R1 needs a genuine lasso")
        evidence["semantic_check"] = "accept in prefix; no delivered state occurs thereafter or on cycle"
    elif result.name == "R2":
        require(endpoint[1] > 1 and not trace.cycle, "R2 witness does not double-deliver")
        evidence["semantic_check"] = "finite prefix ends with deliveries > 1"
    elif result.name == "R3":
        # Close only the provided witness endpoint's suffix region locally.
        suffix_region, _ = transition_rows(model.next, endpoint)
        require(not any(delivered(s) for s in suffix_region), "R3 endpoint can recover")
        evidence["semantic_check"] = "no delivered state in witness endpoint's forward closure"
        evidence["endpoint_forward_closure"] = list(suffix_region)
    elif result.name in ("accept-trigger", "delivered-goal", "double-deliver"):
        expected = {
            "accept-trigger": accepted,
            "delivered-goal": delivered,
            "double-deliver": lambda s: s[1] > 1,
        }[result.name]
        require(expected(endpoint), f"{result.name} witness has wrong endpoint")
        evidence["semantic_check"] = "witness reaches requested state predicate"
    return evidence

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workload", type=Path, default=INPUT)
    parser.add_argument("--reference", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(sha(args.workload) == EXPECTED, "incorrect workload SHA256")
    sys.path.insert(0, str(args.reference / "stateright-frontends" / "python"))
    import stateright as sr
    spec = importlib.util.spec_from_file_location("frozen_workload", args.workload)
    workload = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workload)
    tl = args.reference / "native" / "stateright-engine"
    upstream = args.reference / "native" / "stateright-upstream"
    os.environ["SR_TIMEOUT_MS"] = "60000"
    receipt = {
        "arm": "A", "blind_input_sha256": EXPECTED,
        "solver_sha256": sha(Path(__file__)),
        "frontend_revision": "94417d7d7a6c2ba6d3488f12ac5584562983e4d9",
        "reproduce": "direct.py --reference DIR --output FILE",
        "engine_sha256": {tl.name: sha(tl), upstream.name: sha(upstream)},
        "model": {"bounds": workload.BOUNDS, "initial": workload.INITIAL, "state_key": "exact workload tuple",
                  "mode": MODES, "fairness": [], "keep_all_events": True,
                  "graph_budget": "full reachable closure; no imposed truncation",
                  "product_budget_TL_only": TL_LIMITS, "checker_timeout_seconds": TIMEOUT,
                  "requirements": workload.REQUIREMENTS,
                  "encodings": {"R1": "G(transition-label=accept -> F(delivery count >= 1))",
                                "R2": "invariant delivery count <= 1",
                                "R3": "AG EF(delivery count >= 1)"}},
        "settings": {},
    }
    accepted = lambda s: s[0] != 0
    delivered = lambda s: s[1] >= 1
    for config in workload.CONFIGS:
        model = sr.Model([workload.INITIAL], lambda s: workload.transition(config, s))
        rows, graph_stats = transition_rows(model.next, workload.INITIAL)
        trigger_edges = [(s,a,t) for s,row in rows.items() for a,t in row if a == "accept"]
        require(all(accepted(t) and not accepted(s) for s,a,t in trigger_edges),
                "accepted-phase proxy mismatch")
        require(set(t for t in rows if accepted(t)) == {
            state for _,_,target in trigger_edges
            for state in transition_rows(model.next, target)[0]
        }, "accepted phase is not acceptance-history equivalent")
        info = {
            "graph": [{"state": s, "events": row} for s,row in rows.items()],
            "graph_complete_stats": graph_stats,
            "exposure": {"R1_accept_edges": trigger_edges,
                         "R2_deliver_edges_by_prior_count": [
                             [s[1],s,t] for s,row in rows.items() for a,t in row if a == "deliver"
                         ],
                         "R3_delivered_states": [s for s in rows if delivered(s)],
                         "disconnect_states": [s for s in rows if s[0] == 3]},
            "checker_calls": [],
            "results": {},
        }
        acceptance = sr.step("accept-event", lambda s,a,t: a == "accept")
        goal = sr.atom("delivered", delivered)
        experiments = (
            ("stateright-tl", tl, TL_LIMITS,
             (sr.ltl("R1", acceptance.implies(goal.eventually()).always()),
              sr.invariant("R2", lambda s: s[1] <= 1),
              sr.reachable("accept-trigger", accepted),
              sr.reachable("delivered-goal", delivered),
              sr.reachable("double-deliver", lambda s: s[1] > 1))),
            ("stateright", upstream, {},
             (sr.always_reachable("R3", delivered),)),
        )
        for backend, engine, limits, properties in experiments:
            start = time.monotonic()
            report = model.check(*properties, backend=backend, mode=MODES,
                                 limits=limits, timeout=TIMEOUT, engine=str(engine))
            elapsed = time.monotonic() - start
            require(report.complete is not None and dataclasses.asdict(report.complete) == graph_stats,
                    f"graph incomplete or disagrees with direct workload rows for {config} {backend}")
            info["checker_calls"].append({
                "backend": backend, "engine": engine.name, "limits": limits,
                "elapsed_seconds": elapsed, "complete": dataclasses.asdict(report.complete),
                "queries": [p.name for p in properties],
            })
            for r in report.results:
                info["results"][r.name] = {
                    "verdict": r.verdict, "reason": r.reason,
                    "evidence": property_evidence(r, model, rows, accepted, delivered),
                }
        info["R1_vacuous"] = not trigger_edges
        receipt["settings"][config] = info
    receipt["summary"] = {
        "checker_invocations": sum(len(s["checker_calls"]) for s in receipt["settings"].values()),
        "witnesses_replayed": sum(bool(r["evidence"]) for s in receipt["settings"].values()
                                  for r in s["results"].values()),
        "no_assumptions_beyond_frozen_finite_workload": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n")

if __name__ == "__main__":
    main()
