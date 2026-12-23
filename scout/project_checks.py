"""Explicit supplemental checks on approved finite project snapshots."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import campaign, engine
from .adapters import fingerprint
from .witness import explain


REQUEST = "scout-project-checks/1"
RESULT = "scout-project-check-results/1"
PATH_OPS = dict(always=1, eventually=1, next=1, until=2, weak_until=2)
BOOL_OPS = {"not": 1, "and": 2, "or": 2, "implies": 2}
COUNT_KEYS = ("paths", "emitted", "pending", "empty", "depth_cut", "path_cut",
              "violated", "inconclusive")


def _positive(n):
    if type(n) is not int or n < 1:
        raise ValueError("supplemental check limits must be positive integers")
    return n


def _ctlstar(ast, atoms, *, path=False, depth=0):
    if depth > 48:
        raise ValueError("maximum CTL* formula depth exceeded")
    if isinstance(ast, str) and atoms.get(ast) == "state":
        return ast
    if isinstance(ast, list) and ast and isinstance(ast[0], str):
        op, *args = ast
        if op in ("exists", "forall") and len(args) == 1:
            return op, _ctlstar(args[0], atoms, path=True, depth=depth+1)
        arity = BOOL_OPS.get(op) or (PATH_OPS.get(op) if path else None)
        if arity == len(args):
            return op, *(_ctlstar(a, atoms, path=path, depth=depth+1) for a in args)
    raise ValueError("invalid CTL* formula or undeclared state observable")


def _state_atoms(ast):
    if isinstance(ast, str):
        return {ast}
    return set().union(*(_state_atoms(a) for a in ast[1:]))


def _uint(value):
    if type(value) is not int or not 0 <= value < 2**64:
        raise ValueError("history mapping expected an unsigned 64-bit integer")


def _mapping(mapping, graph):
    kind = mapping.get("kind") if isinstance(mapping, dict) else None
    if kind not in ("register", "session", "transactions"):
        raise ValueError("expected a register, session or transactions history mapping")
    campaign.obj(mapping, ("kind", "actions") if kind == "transactions"
                 else ("kind", "initial", "actions"))
    if kind != "transactions":
        _uint(mapping["initial"])
    actions = mapping["actions"]
    names = {a["name"] for r in graph["rows"] for a in r["actions"]}
    if not isinstance(actions, dict) or set(actions) != names:
        raise ValueError("history mapping must explicitly map every graph action including ignored actions")
    for event in actions.values():
        if event is None:
            continue
        if not isinstance(event, dict):
            raise ValueError("expected an action event object or null")
        if kind == "transactions":
            campaign.obj(event, (), ("reads", "writes", "aborted"))
            if not event or type(event.get("aborted", False)) is not bool:
                raise ValueError("invalid transaction event")
            for record in ("reads", "writes"):
                versions = event.get(record, {})
                if not isinstance(versions, dict):
                    raise ValueError("expected a transaction version map")
                for version in versions.values():
                    _uint(version)
        elif "invoke" in event:
            op = event.get("op")
            if op not in ("read", "write"):
                raise ValueError("expected a read or write invocation")
            campaign.obj(event, ("invoke", "op", "value") if op == "write" else ("invoke", "op"))
            _uint(event["invoke"])
            if op == "write":
                _uint(event["value"])
        else:
            campaign.obj(event, ("return",), ("value",))
            _uint(event["return"])
            if "value" in event:
                _uint(event["value"])


def _specs(request):
    campaign.obj(request, ("schema", "checks"))
    if request["schema"] != REQUEST:
        raise ValueError(f"expected {REQUEST}")
    specs = campaign.unique(request["checks"], ("model", "kind"),
                            ("formula", "mapping", "max_depth", "max_paths"))
    for spec in specs.values():
        campaign.string(spec["model"])
        kind = spec["kind"]
        if kind == "history":
            campaign.obj(spec, ("id", "model", "kind", "mapping", "max_depth", "max_paths"))
            _positive(spec["max_depth"])
            _positive(spec["max_paths"])
        elif kind in ("ctlstar", "recover"):
            campaign.obj(spec, ("id", "model", "kind", "formula"))
        else:
            raise ValueError(f"unsupported supplemental check kind: {kind}")
    return specs


def load(path, selected, request, snapshot):
    """Use approved evidence and validate the explicit checks before running them."""
    jobs = []
    models = {}
    for spec in _specs(request).values():
        model, kind = spec["model"], spec["kind"]
        if model not in selected or model not in snapshot.files:
            raise ValueError(f"supplemental check requires a selected approved model: {model}")
        if model not in models:
            name, digest = snapshot.files[model]
            packet = campaign.read_local(path.parent, str(name))
            if fingerprint(packet) != digest:
                raise ValueError(f"approved evidence digest changed: {model}")
            models[model] = campaign.validate_graph_packet(packet), digest
        graph, digest = models[model]
        if kind == "history":
            _mapping(spec["mapping"], graph)
            ast = None
        elif kind == "recover":
            ast = campaign.string(spec["formula"])
            if graph["atoms"].get(ast) != "state":
                raise ValueError("recover requires one declared state observable")
        else:
            ast = _ctlstar(spec["formula"], graph["atoms"])
        jobs.append((spec, graph, digest, ast))
    return jobs


def _sha(path):
    with open(path, "rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def _tool_identity(home, kind, checker):
    names = ["evidence.py"]
    if kind == "history":
        names.extend(("histories.py", "inspect_trace.py"))
    tools = dict(frontend={name: _sha(home / "tools" / name) for name in names})
    if checker is not None:
        tools.update(checker_sha256=_sha(checker), python_sha256=_sha(sys.executable))
    else:
        tools["checker_sha256"] = campaign.engine_identity("ctlstar")
    return tools


def _history_checker():
    exe = shutil.which(os.environ.get("SCOUT_HISTORY", "stateright-history"))
    if exe is None:
        raise ValueError("stateright-history not found; set SCOUT_HISTORY or PATH")
    return Path(exe).resolve()


def _history(graph, spec, home, checker, seconds):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
        (root / "mapping.json").write_text(json.dumps(spec["mapping"]), encoding="utf-8")
        args = [sys.executable, str(home / "tools/histories.py"),
                str(root / "graph.json"), str(root / "mapping.json"),
                "--max-depth", str(spec["max_depth"]), "--max-paths", str(spec["max_paths"]),
                "--check", str(checker)]
        try:
            proc = subprocess.run(args, capture_output=True, encoding="utf-8", timeout=seconds)
        except subprocess.TimeoutExpired:
            return dict(reason="time-limit")
    if proc.returncode not in (0, 1, 2):
        raise ValueError("history checker failed: " + proc.stderr.strip())
    try:
        counts = json.loads(proc.stderr, object_pairs_hook=campaign.without_duplicates)
    except ValueError as exc:
        raise ValueError("history check failed: " + proc.stderr.strip()) from exc
    paths = [json.loads(line, object_pairs_hook=campaign.without_duplicates)
             for line in proc.stdout.splitlines()]
    return dict(counts=counts, paths=paths)


def _branch(graph, kind, ast, seconds, product_limit):
    job = ast, ()
    try:
        result = engine.run(graph, [job], limit=product_limit, seconds=seconds, kind=kind)[job]
    except engine.EngineTimeout:
        result = dict(verdict="Inconclusive", reason="time-limit")
    if kind == "recover":
        traps = campaign.recovery_oracle(graph, ast)
        expected = "Violated" if traps else "Verified"
        if result["verdict"] not in (expected, "Inconclusive"):
            raise ValueError("engine disagreed with independent recoverability check")
        result = dict(result, trap_states=traps)
    hits = {atom: campaign.hits(graph, atom) for atom in sorted(_state_atoms(ast))}
    return dict(result=result, state_count=len(graph["rows"]), hits=hits)


def _history_status(attempt, limits):
    if attempt == {"reason": "time-limit"}:
        return "incomplete", ["time-limit"]
    campaign.obj(attempt, ("counts", "paths"))
    counts, paths = attempt["counts"], attempt["paths"]
    campaign.obj(counts, COUNT_KEYS)
    if (type(counts["path_cut"]) is not bool
            or any(type(counts[key]) is not int or counts[key] < 0
                   for key in COUNT_KEYS if key != "path_cut")
            or not 0 < counts["paths"] <= limits["max_paths"]
            or counts["paths"] != counts["emitted"] + counts["pending"] + counts["empty"]
            or counts["depth_cut"] > counts["paths"]
            or counts["path_cut"] and counts["paths"] != limits["max_paths"]
            or not isinstance(paths, list) or len(paths) != counts["emitted"]):
        raise ValueError("invalid retained history counts")
    verdicts = []
    for entry in paths:
        campaign.obj(entry, ("start", "steps", "depth_cut", "history", "report"))
        if not isinstance(entry["steps"], list) or len(entry["steps"]) > limits["max_depth"]:
            raise ValueError("history evidence exceeds depth bound")
        verdict = entry["report"]["verdict"]
        if verdict not in ("Verified", "Violated", "Inconclusive"):
            raise ValueError("invalid retained history verdict")
        verdicts.append(verdict)
    if (verdicts.count("Violated") != counts["violated"]
            or verdicts.count("Inconclusive") != counts["inconclusive"]):
        raise ValueError("history summary disagrees with retained verdicts")
    reasons = [key.replace("_", "-") for key in ("depth_cut", "path_cut", "pending", "empty",
                                                  "inconclusive") if counts[key]]
    if not counts["emitted"]:
        reasons.append("no-completed-history")
    if counts["violated"]:
        return "violation-observed", reasons
    return ("incomplete" if reasons else "observed-pass"), reasons


def _branch_status(attempt):
    campaign.obj(attempt, ("result", "state_count", "hits"))
    states = _positive(attempt["state_count"])
    hits = attempt["hits"]
    if (not isinstance(hits, dict) or not hits
            or any(type(n) is not int or not 0 <= n <= states for n in hits.values())):
        raise ValueError("invalid branching observation counts")
    result = attempt["result"]
    verdict = result["verdict"]
    if (("trace" in result) != (verdict == "Violated")
            or verdict == "Inconclusive" and not result.get("reason")):
        raise ValueError("invalid retained branching result")
    if verdict == "Violated":
        return "violation-observed", []
    if verdict == "Inconclusive":
        return "incomplete", ["time-limit" if result.get("reason") == "time-limit"
                              else "checker-inconclusive"]
    if verdict != "Verified":
        raise ValueError("invalid branching verdict")
    if any(n in (0, states) for n in hits.values()):
        return "incomplete", ["constant-observable"]
    return "observed-pass", []


def _outcome(kind, first, repeat, limits):
    if kind == "history":
        a, ar = _history_status(first, limits)
        b, br = _history_status(repeat, limits)
    else:
        a, ar = _branch_status(first)
        b, br = _branch_status(repeat)
    reasons = list(dict.fromkeys(ar + br))
    if first != repeat:
        reasons.append("repeat-disagreement")
    if "violation-observed" in (a, b):
        return "violation-observed", reasons
    return ("incomplete" if reasons else "observed-pass"), reasons


def execute(jobs, request, manifest_sha256, *, seconds, product_limit):
    _positive(seconds)
    _positive(product_limit)
    home = engine.frontend().resolve()
    results = []
    for spec, graph, digest, ast in jobs:
        kind = spec["kind"]
        if kind == "history":
            checker = _history_checker()
            limits = dict(seconds=seconds, max_depth=spec["max_depth"], max_paths=spec["max_paths"])
            tools = _tool_identity(home, kind, checker)
            first = _history(graph, spec, home, checker, seconds)
            repeat = _history(graph, spec, home, checker, seconds)
            if _history_checker() != checker:
                raise ValueError("history checker selection changed during the check")
        else:
            checker = None
            limits = dict(seconds=seconds, product_nodes=product_limit)
            tools = _tool_identity(home, kind, checker)
            first = _branch(graph, kind, ast, seconds, product_limit)
            repeat = _branch(graph, kind, ast, seconds, product_limit)
        if _tool_identity(home, kind, checker) != tools:
            raise ValueError("supplemental check tools changed during the check")
        status, reasons = _outcome(kind, first, repeat, limits)
        row = dict(id=spec["id"], model=spec["model"], kind=kind,
                   manifest_sha256=manifest_sha256, evidence_sha256=digest,
                   graph_sha256=fingerprint(graph), spec_sha256=fingerprint(spec),
                   first=first, repeat=repeat, limits=limits, tools=tools, status=status,
                   reasons=reasons, review_required=True)
        results.append(dict(row, result_sha256=fingerprint(row)))
    return dict(schema=RESULT, request=request, request_sha256=fingerprint(request), results=results)


def _audit_paths(attempt, graph, limits):
    for entry in attempt.get("paths", ()):
        state = entry["start"]
        if type(state) is not int or state not in graph["initial"]:
            raise ValueError("invalid retained history root")
        for hop in entry["steps"]:
            campaign.obj(hop, ("slot", "action", "to"))
            edges = graph["rows"][state]["actions"]
            slot = hop["slot"]
            if type(slot) is not int or not 0 <= slot < len(edges):
                raise ValueError("invalid retained history action slot")
            edge = edges[slot]
            if hop["action"] != edge["name"] or type(hop["to"]) is not int or hop["to"] != edge["to"]:
                raise ValueError("retained history path disagrees with graph")
            state = edge["to"]
        cut = bool(graph["rows"][state]["actions"])
        if entry["depth_cut"] is not cut or cut and len(entry["steps"]) != limits["max_depth"]:
            raise ValueError("retained history depth cut disagrees with graph")


def _audit_branch(attempt, graph, spec):
    kind = spec["kind"]
    ast = spec["formula"] if kind == "recover" else _ctlstar(spec["formula"], graph["atoms"])
    hits = {atom: campaign.hits(graph, atom) for atom in _state_atoms(ast)}
    if attempt["state_count"] != len(graph["rows"]) or attempt["hits"] != hits:
        raise ValueError("retained branching exposure disagrees with graph")
    result = attempt["result"]
    if kind == "recover":
        traps = campaign.recovery_oracle(graph, ast)
        expected = "Violated" if traps else "Verified"
        if result.get("trap_states") != traps or result["verdict"] not in (expected, "Inconclusive"):
            raise ValueError("retained recoverability verdict disagrees with graph")
        if result["verdict"] == "Violated":
            explain(graph, (ast, ()), result, kind="recover")
    elif result["verdict"] == "Violated":
        trace = result["trace"]
        if trace["start"] not in graph["initial"] or trace["prefix"] != [] or trace["cycle"] != []:
            raise ValueError("invalid retained CTL* initial-state diagnostic")


def validate(evidence, ledger, snapshot, graphs):
    """Check retained supplemental evidence without running the checker again."""
    campaign.obj(evidence, ("schema", "request", "request_sha256", "results"))
    if evidence["schema"] != RESULT or evidence["request_sha256"] != fingerprint(evidence["request"]):
        raise ValueError("supplemental check request digest mismatch")
    specs = _specs(evidence["request"])
    models = {row["model"]: row for row in ledger["cells"]}
    if not isinstance(evidence["results"], list) or [row["id"] for row in evidence["results"]] != list(specs):
        raise ValueError("supplemental check results differ from the request")
    for row in evidence["results"]:
        spec = specs[row["id"]]
        model = models.get(spec["model"])
        kind = spec["kind"]
        fields = ("id", "kind", "model", "result_sha256", "manifest_sha256", "evidence_sha256",
                  "graph_sha256", "spec_sha256", "tools", "limits", "first", "repeat", "status", "reasons",
                  "review_required")
        campaign.obj(row, fields)
        body = {key: val for key, val in row.items() if key != "result_sha256"}
        if (model is None or row["result_sha256"] != fingerprint(body) or row["review_required"] is not True
                or row["kind"] != kind or row["model"] != spec["model"]
                or row["manifest_sha256"] != snapshot.digest
                or ledger["manifest_sha256"] != snapshot.digest
                or row["evidence_sha256"] != model["evidence_sha256"]
                or row["evidence_sha256"] != snapshot.files[spec["model"]][1]
                or row["graph_sha256"] != model["graph_sha256"]
                or row["spec_sha256"] != fingerprint(spec)):
            raise ValueError("supplemental check evidence binding mismatch")
        expected = dict(seconds=ledger["limits"]["seconds_per_model_query_kind"])
        if kind == "history":
            expected.update(max_depth=spec["max_depth"], max_paths=spec["max_paths"])
        else:
            expected["product_nodes"] = ledger["limits"]["product_nodes"]
        if row["limits"] != expected:
            raise ValueError("supplemental check limits differ from the run or request")
        tools = row["tools"]
        identity_fields = ("checker_sha256", "frontend")
        sources = ("evidence.py",)
        if kind == "history":
            identity_fields += ("python_sha256",)
            sources += ("histories.py", "inspect_trace.py")
            campaign.validate_digest(tools["python_sha256"])
        campaign.obj(tools, identity_fields)
        campaign.obj(tools["frontend"], sources)
        campaign.validate_digest(tools["checker_sha256"])
        for digest in tools["frontend"].values():
            campaign.validate_digest(digest)
        if _outcome(kind, row["first"], row["repeat"], row["limits"]) != (row["status"], row["reasons"]):
            raise ValueError("supplemental check status disagrees with retained observations")
        graph = graphs.get(spec["model"])
        if graph is not None:
            if row["graph_sha256"] != fingerprint(graph):
                raise ValueError("supplemental check graph digest mismatch")
            if kind == "history":
                _mapping(spec["mapping"], graph)
            for attempt in (row["first"], row["repeat"]):
                if kind == "history":
                    _audit_paths(attempt, graph, row["limits"])
                else:
                    _audit_branch(attempt, graph, spec)


def summary(evidence):
    return dict(schema=evidence["schema"], request_sha256=evidence["request_sha256"],
                results=[{key: value for key, value in row.items() if key not in ("first", "repeat")}
                         for row in evidence["results"]])
