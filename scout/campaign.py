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
from . import coverage as sensitivity, portable
from .witness import explain

DIMENSIONS = ("machine", "representation", "configuration")
IDENT = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}\Z")
HASH = re.compile(r"[a-f0-9]{64}\Z")
ARITY = dict(not_=1, always=1, eventually=1, next=1, and_=2, or_=2,
             implies=2, until=2, weak_until=2)


def obj(v, required, optional=()):
    if (not isinstance(v, dict) or len(v) < len(required)
            or any(k not in v for k in required)
            or (len(v) != len(required) and any(k not in required and k not in optional for k in v))):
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


def _local_bytes(root, name):
    path = Path(string(name))
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("inputs must be approved relative paths under the manifest directory")
    path = (root / path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"not a local input: {name}")
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError(f"input exceeds 64 MiB: {name}")
    return path.read_bytes()


def read_local(root, name):
    return json.loads(_local_bytes(root, name), object_pairs_hook=without_duplicates)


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


# Keep at most the two most recent small native executables, one per
# backend. Each check still reads every byte of the currently selected
# file. A replacement with the same path, timestamp and size must be seen.
_IMAGES = {}
_IMAGE_LIMIT = 4 * 1024 * 1024


def engine_identity(kind="ltl"):
    """Identify the executable selected by the existing engine client."""
    env, exe = ("SCOUT_UPSTREAM", "stateright-upstream") if kind == "recover" else (
        "SCOUT_ENGINE", "stateright-engine")
    path = shutil.which(os.environ.get(env, exe))
    if path is None:
        raise ValueError(f"{exe} not found; set {env} or PATH")
    with open(path, "rb") as src:
        image = src.read(_IMAGE_LIMIT + 1)
        if len(image) > _IMAGE_LIMIT:
            digest = hashlib.sha256(image)
            for block in iter(lambda: src.read(256 * 1024), b""):
                digest.update(block)
            return digest.hexdigest()
    prior = _IMAGES.get(env)
    if prior is not None and prior[0] == image:
        return prior[1]
    value = hashlib.sha256(image).hexdigest()
    _IMAGES[env] = (image, value)
    return value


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
        if not (isinstance(row, dict) and len(row) == 2 and "truth" in row and "actions" in row):
            raise ValueError("expected keys truth, actions")
        if not isinstance(row["truth"], list) or not isinstance(row["actions"], list):
            raise ValueError("invalid state valuation or actions")
        for name in row["truth"]:
            if packet["atoms"].get(string(name)) != "state":
                raise ValueError("row valuation must identify a declared state atom")
        for edge in row["actions"]:
            if not (isinstance(edge, dict) and len(edge) == 3 and
                    "name" in edge and "to" in edge and "truth" in edge):
                raise ValueError("expected keys name, to, truth")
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


def guard_outputs(path, outputs, manifest=None):
    """Keep output paths distinct from the manifest and its model files."""
    path = Path(path).resolve()
    if manifest is None:
        manifest = read_local(path.parent, path.name)
    inputs = [path, *((path.parent / string(spec["path"])).resolve() for spec in manifest["models"])]
    for dest in outputs:
        if dest is None:
            continue
        out = Path(dest).resolve()
        if any(out == src or (out.exists() and src.exists() and out.samefile(src)) for src in inputs):
            raise ValueError("cannot overwrite manifest or model evidence")


def _index_manifest(m):
    obj(m, ("schema", "component", "models", "requirements"))
    if m["schema"] != "scout-campaign/1":
        raise ValueError("unrecognized campaign schema")
    string(m["component"])
    models = unique(m["models"], ("path", "sha256", "revision", "bounds"), DIMENSIONS)
    for spec in models.values():
        for axis in DIMENSIONS:
            if axis in spec:
                string(spec[axis])
    requirements = unique(m["requirements"], ("reference", "statement", "formula"),
                          ("trigger", "fairness", "kind"))
    return models, requirements


def plan(path, approved, *, outputs=(), _snapshot=None):
    """Check selected models; inputs are data, never commands or Python modules."""
    path = Path(path).resolve()
    if _snapshot is None:
        m = read_local(path.parent, path.name)
        models, requirements = _index_manifest(m)
    else:
        if _local_bytes(path.parent, path.name) != _snapshot.encoded:
            raise ValueError("mounted campaign manifest changed")
        m = _snapshot.manifest
        models = _snapshot.models
        # Ledgers retain mutable formula and fairness lists. Keep those private
        # to each invocation, including both independent audits.
        requirements = json.loads(_snapshot.requirements_json)
    if not approved or len(set(approved)) != len(approved) or set(approved) - models.keys():
        raise ValueError("explicit, unique --model approval is required")
    if outputs:
        guard_outputs(path, outputs, m)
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
            elif fair and trigger is not None:
                adequacy = "fair-execution-exposure-unchecked"
            else:
                adequacy = "trigger-reached" if trigger is not None else "no-trigger-declared"
            checks.append((key, r, kind, (ast, tuple(sorted(fair))), exposure, adequacy))
        planned.append((name, spec, bounds, rev, g, checks))
    return m, planned


def review_queue(cells):
    priorities = {"Violated": 0, "Inconclusive": 1, "Verified": 2}
    queue = []
    for c in sorted(cells, key=lambda c: priorities[c["status"]]):
        reasons = []
        if c["status"] == "Violated":
            reasons.append("replay-counterexample")
        elif c["status"] == "Inconclusive":
            reasons.append("resolve-inconclusive")
        elif c["adequacy"] in ("unexercised", "fair-execution-exposure-unchecked"):
            reasons.append(c["adequacy"])
        if c.get("cross_check", {}).get("status") == "Inconclusive":
            reasons.append("cross-check-inconclusive")
        outcome = c.get("coverage", {}).get("status")
        if outcome in ("inconclusive", "vacuous"):
            reasons.append("coverage-" + outcome)
        queue.extend(dict(requirement=c["requirement"], model=c["model"], reason=reason)
                     for reason in reasons)
    return queue


def portable_identity():
    """Fingerprint the Python checker source, independent of its install path."""
    return hashlib.sha256(Path(portable.__file__).read_bytes()).hexdigest()


def independent_result(g, kind, job, primary, secondary, digest):
    verdict = secondary["verdict"]
    if verdict != primary["verdict"] and "Inconclusive" not in (verdict, primary["verdict"]):
        raise ValueError("native and portable verdicts disagree")
    if verdict == "Violated":
        explain(g, job, secondary, kind=kind)
    return dict(backend="portable", engine_sha256=digest, status=verdict,
                **{k: secondary[k] for k in ("reason", "trace") if k in secondary})


def absence_query(trigger, fairness):
    """A counterexample is a fair execution that actually exercises the trigger."""
    return (("always", ("not", trigger)), fairness)


def execute(path, approved, *, seconds=90, product_limit=100000,
            backend="native", cross_check=False, coverage=False, outputs=(), _snapshot=None):
    """Check a fully validated plan. Never fall back to a different checker."""
    if backend not in ("native", "portable") or (cross_check and backend != "native"):
        raise ValueError("select native for independent --cross-check")
    if any(type(x) is not int or x <= 0 for x in (seconds, product_limit)):
        raise ValueError("positive model resource limits required")
    m, planned = plan(path, approved, outputs=outputs, _snapshot=_snapshot)
    kinds = {check[2] for _, _, _, _, _, checks in planned for check in checks}
    use_python = backend == "portable"
    python_sha = portable_identity() if use_python or cross_check else None
    engines = {k: python_sha if use_python else engine_identity(k) for k in sorted(kinds)}
    labels = {k: "portable" if use_python else
              "stateright" if k == "recover" else "stateright-tl" for k in kinds}

    def check(graph, jobs, kind="ltl", *, independent=False):
        if use_python or independent:
            return portable.run(graph, jobs, limit=product_limit, seconds=seconds, kind=kind)
        options = {} if kind == "ltl" else {"kind": kind, "backend": "stateright"}
        return run(graph, jobs, limit=product_limit, seconds=seconds, **options)

    cells = []
    for name, spec, bounds, rev, g, checks in planned:
        graph_sha = fingerprint(g)
        answers, second = {}, {}
        for kind in sorted(kinds):
            jobs = [c[3] for c in checks if c[2] == kind]
            answers[kind] = check(g, jobs, kind)
            if cross_check:
                second[kind] = check(g, jobs, kind, independent=True)
        if coverage:
            verified = [j for j, res in answers.get("ltl", {}).items()
                        if res["verdict"] == "Verified"]
            probes = sensitivity.measure(g, verified, check)
            absences = list(dict.fromkeys(
                absence_query(r["trigger"], job[1])
                for _, r, _, job, hits_count, _ in checks if job[1] and hits_count
            ))
            fair_results = check(g, absences) if absences else {}
        for key, r, kind, job, exposure, adequacy in checks:
            res = answers[kind][job]
            if kind == "recover":
                traps = recovery_oracle(g, job[0])
                expected = "Violated" if traps else "Verified"
                if res["verdict"] not in (expected, "Inconclusive"):
                    raise ValueError("engine disagreed with independent recoverability check")
                res = dict(res, trap_states=traps)
            fair_evidence = None
            if coverage and exposure and job[1]:
                absence = absence_query(r["trigger"], job[1])
                fair_evidence = fair_results[absence]
                if fair_evidence["verdict"] == "Violated":
                    explain(g, absence, fair_evidence)
                    adequacy = "trigger-reached"
                elif fair_evidence["verdict"] != "Inconclusive":
                    raise ValueError("checker failed to extend a reachable trigger to a fair path")
            cell = dict(requirement=key, model=name, reference=r["reference"],
                        statement=r["statement"], requirement_sha256=fingerprint(r),
                        kind=kind, formula=r["formula"], trigger=r.get("trigger"),
                        fairness=r.get("fairness", []), backend=labels[kind],
                        revision=rev, bounds=bounds, termination_mode=g["mode"],
                        evidence_sha256=spec["sha256"], graph_sha256=graph_sha,
                        graph_states=len(g["rows"]), status=res["verdict"],
                        exposure=exposure, adequacy=adequacy, result=res)
            if fair_evidence is not None:
                cell["fair_exposure"] = fair_evidence
            cell.update({k: spec[k] for k in DIMENSIONS if k in spec})
            if res["verdict"] == "Violated":
                cell["trace"] = explain(g, job, res, kind=kind)
            if cross_check:
                cell["cross_check"] = independent_result(
                    g, kind, job, res, second[kind][job], python_sha)
            if coverage:
                cell["coverage"] = (probes[job] if kind == "ltl" and res["verdict"] == "Verified"
                                    else dict(status="not-applicable", probes=[]))
            cells.append(cell)
    if ((python_sha and python_sha != portable_identity()) or
            (not use_python and any(engine_identity(k) != sha for k, sha in engines.items()))):
        raise ValueError("engine changed during the campaign")
    return dict(schema="scout-campaign-result/1", component=m["component"],
                manifest_sha256=_snapshot.digest if _snapshot is not None else fingerprint(m),
                backend=next(iter(labels.values())) if len(set(labels.values())) == 1 else "mixed",
                engine_sha256=engines.get("ltl"), engines=engines,
                limits=dict(seconds_per_model_query_kind=seconds, product_nodes=product_limit),
                cells=cells, comparisons=list(compare_models(cells)), review_queue=review_queue(cells),
                scope="Verdicts concern supplied finite graphs only. Reachability does not "
                      "establish trace coverage or fidelity to the implementation.")


def compare_ledgers(baseline, candidate):
    """Compare recorded campaigns and recompute the revision review queue."""
    from .campaign_diff import compare

    return compare(baseline, candidate)
