"""Requirements-first campaign on the frozen one-request workload (no network)."""
import argparse
from collections import Counter, deque
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
DIGEST = "07ff654398303e70619999225177aa4bc9567f85a6f99383516eab42607b13e2"
DEFAULT_REF = Path(os.getenv("SCOUT_BENCH_REFERENCE", "reference"))

def save(path, result):
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")

def explore(initial, successors):
    paths, all_states = {initial: []}, [initial]
    for state in all_states:
        for name, nxt in successors(state):
            if nxt not in paths:
                paths[nxt] = paths[state] + [(name, nxt)]
                all_states.append(nxt)
    return all_states, paths

def source_oracle(initial, nxt):
    states, paths = explore(initial, nxt)
    accepts = [(s, t) for s in states for a, t in nxt(s) if a == "accept"]
    second = [s for s in states if s[1] > 1]
    goals = [s for s in states if s[1] >= 1]
    paths_to_goal, trap = [], []
    for s in states:
        _, p = explore(s, nxt)
        valid = [(v, hops) for v, hops in p.items() if v[1] >= 1]
        if valid:
            v, hops = min(valid, key=lambda item: len(item[1]))
            paths_to_goal.append(dict(state=s, target=v, hops=hops))
        else:
            trap.append(s)

    def can_avoid_goal(s):
        active, finished = set(), set()
        def dfs(q):
            if q[1] >= 1 or q in finished:
                return False
            if q in active:
                return True
            active.add(q)
            edges = nxt(q)
            if not edges or any(dfs(t) for _, t in edges):
                return True
            active.remove(q)
            finished.add(q)
            return False
        return dfs(s)

    return dict(states=states, paths=paths, goals=goals, trap=trap,
        paths_to_goal=paths_to_goal, accepts=accepts,
        oracle={"R1": not any(can_avoid_goal(t) for _, t in accepts),
                "R2": not second, "R3": not trap})

def source_replay(cell, states, nxt, initial):
    req = cell["requirement"]
    tr = cell["result"]["trace"]
    assert states[tr["start"]] == initial
    source = initial
    visited = [source]
    checked = {"prefix": [], "cycle": []}
    for part in checked:
        entry = source
        for hop in tr[part]:
            choices = nxt(source)
            slot = hop["slot"]
            name, dest = ("", source) if slot == -1 else choices[slot]
            assert slot >= 0 or not choices
            assert (name, dest) == (hop["action"], states[hop["to"]])
            checked[part].append(dict(state=source, slot=slot, action=name, target=dest))
            visited.append(dest)
            source = dest
        if part == "cycle":
            assert source == entry
    info = {"validated": True, **checked}
    if req == "R1":
        hops = checked["prefix"] + checked["cycle"]
        assert checked["cycle"] and "accept" in [h["action"] for h in hops]
        accepted = next(i for i, h in enumerate(hops) if h["action"] == "accept")
        assert not any(s[1] for s in visited[accepted:])
        assert not any(s[1] for s in visited[len(checked["prefix"]):])
        info["meaning"] = "concrete accept with a closed infinite suffix without delivery"
    elif req == "R2":
        assert checked["cycle"] and any(s[1] > 1 for s in visited)
        info["meaning"] = "counter exceeded one; finite bad prefix"
    elif req == "R3":
        assert not checked["cycle"]
        downstream, _ = explore(source, nxt)
        assert all(s[1] == 0 for s in downstream)
        info["meaning"] = "concrete reachable trap; every source successor exhausted"
        info["trap_closure"] = downstream
    return info

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=HERE / "workload.py")
    ap.add_argument("--reference", type=Path, default=DEFAULT_REF)
    ap.add_argument("--output-directory", type=Path, required=True)
    args = ap.parse_args()
    out = args.output_directory.resolve()
    out.mkdir(parents=True, exist_ok=True)
    src, ref = args.input.resolve(), args.reference.resolve()
    assert hashlib.sha256(src.read_bytes()).hexdigest() == DIGEST
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("frozen_workload", src)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sp = next((ref / "installed/lib").glob("python*/site-packages"))
    sys.path.insert(0, str(sp))
    from scout.adapters import graph, fingerprint
    models, evidence = [], {}
    for c in m.CONFIGS:
        def nxt(s):
            return m.transition(c, s)
        g = graph([m.INITIAL], nxt,
            {"delivered": lambda s: s[1] >= 1, "atMostOnce": lambda s: s[1] <= 1},
            {"accepted": lambda s, a, t: a == "accept",
             "firstDelivery": lambda s, a, t: a == "deliver" and s[1] == 0 and t[1] == 1},
            mode="Terminal")
        e = source_oracle(m.INITIAL, nxt)
        states = e["states"]
        for idx, s in enumerate(states):
            assert [(a["name"], states[a["to"]]) for a in g["rows"][idx]["actions"]] == nxt(s)
        e.update(edges=sum(len(nxt(s)) for s in states),
            labels=Counter(a for s in states for a, _ in nxt(s)),
            second_delivery_edges=[(s, t) for s in states for a, t in nxt(s)
                if a == "deliver" and s[1] >= 1 and t[1] > s[1]],
            terminal_states=[s for s in states if not nxt(s)])
        evidence[c] = e
        path = out / (c + ".json")
        save(path, g)
        models.append(dict(id=c, path=path.name, sha256=fingerprint(g), revision=DIGEST,
                           bounds=m.BOUNDS))
    claims = {"R1": dict(formula=["always", ["implies", "accepted",
                         ["eventually", "delivered"]]], trigger="accepted"),
              "R2": dict(formula=["always", "atMostOnce"], trigger="firstDelivery"),
              "R3": dict(formula="delivered", kind="recover", trigger="delivered")}
    manifest = dict(schema="scout-campaign/1", component="Frozen synthetic one-request scheduler",
        models=models, requirements=[dict(id=k, reference=f"workload.py:REQUIREMENTS[{k}]",
                statement=m.REQUIREMENTS[k], **claim) for k, claim in claims.items()])
    save(out / "campaign.json", manifest)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
        SR_HOME=str(ref / "stateright-frontends"), SCOUT_ENGINE=str(ref / "native/stateright-engine"),
        SCOUT_UPSTREAM=str(ref / "native/stateright-upstream"))
    cmd = [str(ref / "installed/bin/property-scout"), "campaign", "campaign.json",
           "--seconds", "60", "--product-limit", "30000", "-o", "ledger.json"]
    for c in m.CONFIGS:
        cmd.extend(["--model", c])
    start = time.monotonic()
    p = subprocess.run(cmd, cwd=out, env=env, text=True, capture_output=True, timeout=490)
    wall = time.monotonic() - start
    save(out / "campaign-invocation.json", dict(command=cmd, returncode=p.returncode,
         stdout=p.stdout, stderr=p.stderr, wall_seconds=wall))
    p.check_returncode()
    ledger = json.loads((out / "ledger.json").read_text())
    results = {}
    for cell in ledger["cells"]:
        c, req = cell["model"], cell["requirement"]
        e = evidence[c]
        expected = "Verified" if e["oracle"][req] else "Violated"
        assert cell["status"] == expected, (c, req, cell["status"], expected)
        exposure = cell["exposure"]
        if req == "R1":
            assert exposure == len(e["accepts"])
        if req == "R2":
            assert exposure == sum(a == "deliver" and s[1] == 0 and t[1] == 1
                for s in e["states"] for a, t in m.transition(c, s))
        if req == "R3":
            assert exposure == len(e["goals"])
            assert cell["result"]["trap_states"] == len(e["trap"])
        trace = None
        if cell["status"] == "Violated":
            trace = source_replay(cell, e["states"], lambda s: m.transition(c, s), m.INITIAL)
        results.setdefault(c, {})[req] = dict(status=cell["status"], exposure=exposure,
          adequacy=cell["adequacy"], replay=trace, backend=cell["backend"],
          interpretation=(
          "vacuous: no accept edge" if req == "R1" and not exposure else
          "invariant holds with no first delivery exercised" if req == "R2" and not exposure else
          "some reachable state cannot reach any delivered state" if req == "R3" and trace else
          "goal state already reached counts (zero-step permitted)" if req == "R3" else
          "checked against every declared scheduler choice under the bound"))
    for e in evidence.values():
        e["paths_from_initial"] = [dict(state=s, hops=e["paths"][s]) for s in e["states"]]
        del e["paths"]
    save(out / "receipt.json", dict(arm="B", workload_sha256=DIGEST, bounds=m.BOUNDS,
        fairness="none supplied; wait edges are actual events, not synthetic stutter",
        formulas=claims, states_and_edges=evidence, results=results,
        review_queue=ledger["review_queue"], checker_identities=ledger["engines"],
        checker_calls_per_setting=dict(stateright_tl=1, stateright_upstream=1),
        limits=dict(seconds_per_invocation=60, ltl_product_nodes=30000, ltl_product_edges=150000),
        command=["property-scout", *cmd[1:]], wall_seconds=wall, exit_code=p.returncode,
        limits_of_claim="Frozen Python workload under exact one-request finite abstraction only. "
            "No stronger fairness guarantee, multi-request identity, or implementation fidelity extrapolation.",
        replay_port=True))
    print(json.dumps({c: {r:(d["status"], d["exposure"]) for r,d in rows.items()} for c,rows in results.items()}))

if __name__ == "__main__":
    main()
