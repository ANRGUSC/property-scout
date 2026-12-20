"""Independent finite-state adjudicator. Not supplied to either solver."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("workload", Path(__file__).with_name("workload.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

def reachable(initial, edges):
    seen = set(initial)
    todo = list(seen)
    while todo:
        for state in edges(todo.pop()):
            if state not in seen:
                todo.append(state)
                seen.add(state)
    return seen

def oracle(config):
    graph = {s: w.transition(config, s) for s in reachable([w.INITIAL],
                       lambda s: [t for _, t in w.transition(config, s)])}
    def walk(s):
        return [t for _, t in graph[s]]
    accepted = [t for row in graph.values() for a, t in row if a == "accept"]
    no_delivery = {s for s in graph if s[1] == 0}
    def stay(s):
        return [t for t in walk(s) if t in no_delivery]
    after_trigger = reachable([s for s in accepted if s in no_delivery], stay)
    lasso = any(s in reachable(stay(s), stay) for s in after_trigger)
    every_can_deliver = all(any(t[1] > 0 for t in reachable([s], walk)) for s in graph)
    return dict(R1="Violated" if lasso else "Verified",
                R2="Violated" if any(s[1] > 1 for s in graph) else "Verified",
                R3="Verified" if every_can_deliver else "Violated",
                trigger=bool(accepted), states=len(graph))

print(json.dumps({k: oracle(k) for k in w.CONFIGS}, sort_keys=True, indent=2))
