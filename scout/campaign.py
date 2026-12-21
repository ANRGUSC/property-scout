"""Requirements-first checking of explicitly approved, local finite graphs."""

import hashlib
import json
import os
import re
import shutil
from collections import deque
from pathlib import Path

from .adapters import fingerprint, from_record
from .engine import check_graph, run

IDENT = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}\Z")
HASH = re.compile(r"[a-f0-9]{64}\Z")
ARITY = dict(not_=1, always=1, eventually=1, next=1, and_=2, or_=2,
             implies=2, until=2, weak_until=2)


def obj(v, required, optional=()):
    if not isinstance(v, dict) or set(v) - set(required) - set(optional) or set(required) - set(v):
        raise ValueError(f"expected keys {', '.join(required)}")
    return v


def string(v):
    if not isinstance(v, str) or not v.strip():
        raise ValueError("expected a nonempty string")
    return v


def unique(v, required, optional=()):
    if not isinstance(v, list) or not v:
        raise ValueError("expected a nonempty list")
    result = {}
    for x in v:
        obj(x, ("id", *required), optional)
        name = string(x["id"])
        if not IDENT.fullmatch(name) or name in result:
            raise ValueError(f"invalid or repeated ID: {name}")
        result[name] = x
    return result


def read_local(root, name):
    path = Path(string(name))
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("inputs must be approved relative paths under the manifest directory")
    path = (root / path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"not a local input: {name}")
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError(f"input exceeds 64 MiB: {name}")
    return json.loads(path.read_bytes(), object_pairs_hook=without_duplicates)


def without_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate JSON key: {k}")
        out[k] = v
    return out


def formula(ast, atoms, depth=0):
    if depth > 48:
        raise ValueError("maximum formula depth exceeded")
    if isinstance(ast, str) and ast in atoms:
        return ast
    if isinstance(ast, list) and ast and isinstance(ast[0], str):
        key = ast[0] + "_" if ast[0] in ("not", "and", "or") else ast[0]
        if ARITY.get(key) == len(ast) - 1:
            return (ast[0], *(formula(a, atoms, depth+1) for a in ast[1:]))
    raise ValueError(f"unsupported formula or unknown observable: {ast!r}")


def hits(graph, atom):
    if graph["atoms"].get(atom) == "state":
        return sum(atom in r["truth"] for r in graph["rows"])
    if graph["atoms"].get(atom) == "step":
        return sum(atom in a["truth"] for r in graph["rows"] for a in r["actions"])
    raise ValueError(f"unknown trigger: {atom}")


def validate_digest(digest):
    if not HASH.fullmatch(string(digest)):
        raise ValueError("expected SHA256 canonical JSON fingerprint")


def engine_identity(kind="ltl"):
    """Identify the executable selected by the existing engine client."""
    env, exe = ("SCOUT_UPSTREAM", "stateright-upstream") if kind == "recover" else (
        "SCOUT_ENGINE", "stateright-engine")
    path = shutil.which(os.environ.get(env, exe))
    if path is None:
        raise ValueError(f"{exe} not found; set {env} or PATH")
    with open(path, "rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def validate_graph_packet(packet):
    """Reject malformed rows before reaching the backend or graph walker."""
    if not isinstance(packet, dict):
        raise ValueError("model must be a JSON object")
    if packet.get("format") == "sr-evidence/1":
        packet = from_record(packet)
    obj(packet, ("format", "initial", "mode", "atoms", "rows"))
    if not isinstance(packet["initial"], list) or not isinstance(packet["atoms"], dict):
        raise ValueError("invalid roots or atom declarations")
    if not isinstance(packet["rows"], list) or len(packet["rows"]) > 100000:
        raise ValueError("expected at most 100,000 finite graph rows")
    for row in packet["rows"]:
        obj(row, ("truth", "actions"))
        if not isinstance(row["truth"], list) or not isinstance(row["actions"], list):
            raise ValueError("invalid state valuation or actions")
        for name in row["truth"]:
            if packet["atoms"].get(string(name)) != "state":
                raise ValueError("row valuation must identify a declared state atom")
        for edge in row["actions"]:
            obj(edge, ("name", "to", "truth"))
            string(edge["name"])
            if not isinstance(edge["truth"], list):
                raise ValueError("invalid edge valuation")
            for name in edge["truth"]:
                if packet["atoms"].get(string(name)) != "step":
                    raise ValueError("edge valuation must identify a declared step atom")
    return check_graph(packet)


def recovery_oracle(graph, goal):
    """Independent reverse reachability check for AG EF goal.

    Adapted from the public issue-2-extended-verification branch's
    scout.branching.recoverable, under the existing BSD-3-Clause license.
    """
    rows = graph["rows"]
    predecessors = [[] for _ in rows]
    for i, row in enumerate(rows):
        for edge in row["actions"]:
            predecessors[edge["to"]].append(i)
    visited = {i for i, row in enumerate(rows) if goal in row["truth"]}
    todo = deque(visited)
    while todo:
        for parent in predecessors[todo.popleft()]:
            if parent not in visited:
                todo.append(parent)
                visited.add(parent)
    return len(rows) - len(visited)


def compare_models(cells):
    """Compare evidence without silently treating different bounds as equivalence."""
    by_req = {}
    for c in cells:
        by_req.setdefault(c["requirement"], []).append(c)
    for req, group in by_req.items():
        for i, left in enumerate(group):
            for right in group[i+1:]:
                yield dict(requirement=req, models=[left["model"], right["model"]],
                           same_declared_bounds=left["bounds"] == right["bounds"],
                           same_observed_verdict=left["status"] == right["status"],
                           model_equivalence="not established")


def execute(path, approved, *, seconds=90, product_limit=100000):
    """Check selected models; inputs are data, never commands or Python modules."""
    path = Path(path).resolve()
    m = read_local(path.parent, path.name)
    obj(m, ("schema", "component", "models", "requirements"))
    if m["schema"] != "scout-campaign/1":
        raise ValueError("unrecognized campaign schema")
    component = string(m["component"])
    models = unique(m["models"], ("path", "sha256", "revision", "bounds"))
    requirements = unique(m["requirements"], ("reference", "statement", "formula"),
                          ("trigger", "fairness", "kind"))
    if not approved or len(set(approved)) != len(approved) or set(approved) - models.keys():
        raise ValueError("explicit, unique --model approval is required")
    if seconds < 1 or product_limit < 1:
        raise ValueError("positive model resource limits required")
    cells = []
    planned = []
    for name in approved:
        spec = models[name]
        bounds, rev = string(spec["bounds"]), string(spec["revision"])
        validate_digest(spec["sha256"])
        packet = read_local(path.parent, spec["path"])
        if fingerprint(packet) != spec["sha256"]:
            raise ValueError(f"approved evidence digest changed: {name}")
        g = validate_graph_packet(packet)
        checks = []
        for key, r in requirements.items():
            string(r["statement"])
            string(r["reference"])
            kind = r.get("kind", "ltl")
            if kind not in ("ltl", "recover"):
                raise ValueError("expected ltl or recover requirement")
            ast = formula(r["formula"], g["atoms"])
            if kind == "recover" and (not isinstance(ast, str)
                                      or g["atoms"][ast] != "state"):
                raise ValueError("recover requires one state atom")
            trigger = r.get("trigger")
            exposure = hits(g, string(trigger)) if trigger is not None else None
            fair = []
            terms = r.get("fairness", [])
            if not isinstance(terms, list):
                raise ValueError("fairness must be a list")
            for f in terms:
                obj(f, ("step", "strong"))
                step = string(f["step"])
                if g["atoms"].get(step) != "step" or type(f["strong"]) is not bool:
                    raise ValueError("fairness requires a step atom and boolean strength")
                fair.append((step, f["strong"]))
            if kind == "recover" and fair:
                raise ValueError("recover does not accept fairness assumptions")
            if len({step for step, _ in fair}) != len(fair):
                raise ValueError("duplicate fairness step")
            if trigger is not None and not exposure:
                adequacy = "unexercised"
            elif fair:
                adequacy = "fair-execution-exposure-unchecked"
            else:
                adequacy = "trigger-reached" if trigger is not None else "no-trigger-declared"
            checks.append((key, r, kind, (ast, tuple(sorted(fair))), exposure, adequacy))
        planned.append((name, spec, bounds, rev, g, checks))
    kinds = {check[2] for _, _, _, _, _, checks in planned for check in checks}
    engines = {kind: engine_identity(kind) for kind in sorted(kinds)}
    engine_sha = engines.get("ltl")
    for name, spec, bounds, rev, g, checks in planned:
        answers = {}
        for kind in ("ltl", "recover"):
            jobs = [c[3] for c in checks if c[2] == kind]
            if jobs:
                options = {} if kind == "ltl" else {"kind": kind, "backend": "stateright"}
                answers[kind] = run(g, jobs, limit=product_limit, seconds=seconds, **options)
        for key, r, kind, job, exposure, adequacy in checks:
            res = answers[kind][job]
            if kind == "recover":
                traps = recovery_oracle(g, job[0])
                expected = "Violated" if traps else "Verified"
                if res["verdict"] not in (expected, "Inconclusive"):
                    raise ValueError("engine disagreed with independent recoverability check")
                res = dict(res, trap_states=traps)
            cells.append(dict(requirement=key, model=name, reference=r["reference"],
                              statement=r["statement"], requirement_sha256=fingerprint(r),
                              backend="stateright" if kind == "recover" else "stateright-tl",
                              revision=rev, bounds=bounds, termination_mode=g["mode"],
                              evidence_sha256=spec["sha256"], graph_sha256=fingerprint(g),
                              graph_states=len(g["rows"]), status=res["verdict"],
                              exposure=exposure, adequacy=adequacy, result=res))
    if any(engine_identity(k) != sha for k, sha in engines.items()):
        raise ValueError("engine changed during the campaign")
    priorities = {"Violated": 0, "Inconclusive": 1, "Verified": 2}
    queue = [dict(requirement=c["requirement"], model=c["model"],
                  reason="replay-counterexample" if c["status"] == "Violated"
                  else "resolve-inconclusive" if c["status"] == "Inconclusive"
                  else c["adequacy"])
             for c in sorted(cells, key=lambda c: priorities[c["status"]])
             if c["status"] != "Verified" or c["adequacy"] in
             ("unexercised", "fair-execution-exposure-unchecked")]
    return dict(schema="scout-campaign-result/1", component=component,
                manifest_sha256=fingerprint(m), backend=({"ltl": "stateright-tl", "recover": "stateright"}[next(iter(kinds))]
                         if len(kinds) == 1 else "mixed"),
                engine_sha256=engine_sha, engines=engines,
                limits=dict(seconds_per_model_query_kind=seconds, product_nodes=product_limit),
                cells=cells, comparisons=list(compare_models(cells)), review_queue=queue,
                scope="Verdicts concern supplied finite graphs only; reachability is not "
                      "trace coverage or evidence of source/harness fidelity.")


def compare_ledgers(baseline, candidate):
    """Compare explicitly reviewed campaign results without re-running engines.

    Reports are trusted local evidence, not independently authenticated proofs.
    A changed checker, claim, termination mode or scope blocks regression
    attribution. The model producer revision and graph digest may change: that
    is exactly the change this command is intended to review.
    """
    if any(r.get("schema") != "scout-campaign-result/1" for r in (baseline, candidate)):
        raise ValueError("expected two campaign result ledgers")
    if baseline["component"] != candidate["component"]:
        raise ValueError("cannot diff different component scopes")

    def index(report):
        out = {}
        for cell in report["cells"]:
            key = (cell["model"], cell["requirement"])
            if key in out:
                raise ValueError("duplicate model/requirement pair in result")
            out[key] = cell
        return out

    old, new = index(baseline), index(candidate)
    stable_checker = all(baseline.get(k) == candidate.get(k) for k in
                         ("backend", "engine_sha256", "engines", "limits"))
    rows = []
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key), new.get(key)
        if a is None:
            status = "added"
        elif b is None:
            status = "removed"
        elif not stable_checker:
            status = "checker-or-limits-changed"
        elif any(k not in a or k not in b or a[k] != b[k] for k in
                 ("requirement_sha256", "bounds", "termination_mode")):
            status = "claim-or-model-scope-changed"
        elif a["status"] != b["status"]:
            if b["status"] == "Violated" and a["status"] == "Verified":
                status = ("new-violation" if a["adequacy"] == "trigger-reached"
                          else "new-violation-baseline-exposure-unconfirmed")
            else:
                status = "verdict-changed"
        elif a["adequacy"] != b["adequacy"]:
            status = "exposure-changed"
        elif a["graph_sha256"] != b["graph_sha256"]:
            status = "graph-changed-same-verdict"
        elif a["revision"] != b["revision"] or a["evidence_sha256"] != b["evidence_sha256"]:
            status = "provenance-changed-same-graph"
        else:
            status = "unchanged"
        rows.append(dict(model=key[0], requirement=key[1], change=status,
                         baseline_status=a["status"] if a else None,
                         candidate_status=b["status"] if b else None))
    return dict(schema="scout-campaign-diff/1", component=baseline["component"],
                baseline_manifest=baseline["manifest_sha256"],
                candidate_manifest=candidate["manifest_sha256"],
                changes=rows,
                scope="Compares recorded evidence; it does not establish implementation equivalence.")
