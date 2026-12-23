"""Batch compiler and client for the stateright-frontends v1 wire protocol."""

import json, os, sys, subprocess, threading
from pathlib import Path


class EngineTimeout(RuntimeError):
    """The configured wall-clock limit stopped the native checker."""


def frontend():
    home = os.environ.get("SR_HOME")
    path = (
        Path(home) if home is not None
        else Path(__file__).resolve().parents[2] / "stateright-frontends"
    )
    if not (path / "tools/evidence.py").is_file():
        raise RuntimeError("Set SR_HOME to the stateright-frontends checkout")
    for part in ("tools", "python"):
        if str(path / part) not in sys.path:
            sys.path.insert(0, str(path / part))
    return path


def check_graph(g):
    _validate_and_index(g)
    return g


def _validate_and_index(g):
    if g.get("format") != "scout/1" or g["mode"] not in ("Terminal", "Tlc"):
        raise ValueError("invalid graph header")
    rows = g["rows"]
    kinds = g["atoms"]
    if (
        not g["initial"]
        or not kinds
        or any(not k or v not in ("state", "step") for k, v in kinds.items())
    ):
        raise ValueError("invalid roots or observables")

    def state(s):
        if type(s) != int or not 0 <= s < len(rows):
            raise ValueError("invalid state")

    for s in g["initial"]:
        state(s)
    # Build the frontend's breadth-first numbering during validation. Appending
    # to the work list preserves root order and the first occurrence of each edge.
    order = list(dict.fromkeys(g["initial"]))
    dense = {s: i for i, s in enumerate(order)}
    for s in order:
        row = rows[s]
        if any(kinds[x] != "state" for x in row["truth"]):
            raise ValueError("expected state")
        for a in row["actions"]:
            if not a["name"] or any(kinds[x] != "step" for x in a["truth"]):
                raise ValueError("invalid step")
            t = a["to"]
            state(t)
            if t not in dense:
                dense[t] = len(order)
                order.append(t)
    if len(order) != len(rows):
        raise ValueError("unreachable rows")
    return order, dense


def run(g, jobs, limit=100000, seconds=90, backend="stateright-tl", *, kind="ltl"):
    """Jobs are (formula, fairness tuple[(step, strong)]). Return keyed results."""
    jobs = list(jobs)
    if kind not in ("ltl", "recover", "ctlstar"):
        raise ValueError("unsupported query kind")
    if kind != "ltl" and any(fair for _, fair in jobs):
        raise ValueError("branching queries do not assume fairness")
    if kind == "ctlstar" and backend != "stateright-tl":
        raise ValueError("CTL* requires Stateright-TL")
    if not jobs:
        return {}
    order, dense = _validate_and_index(g)
    # Frontends assigns dense IDs in discovery order. A supplied graph can
    # number its rows differently. Keep action order (including parallel
    # edges) intact and restore the caller's IDs after native replay.
    remap = any(i != s for i, s in enumerate(order))
    if remap:
        g = dict(g, initial=[dense[s] for s in g["initial"]], rows=[
            dict(g["rows"][s], actions=[
                dict(edge, to=dense[edge["to"]]) for edge in g["rows"][s]["actions"]
            ]) for s in order
        ])
    answers = _run_dense(g, jobs, limit, seconds, backend, kind)
    if remap:
        for result in answers.values():
            if "trace" in result:
                trace = result["trace"]
                trace["start"] = order[trace["start"]]
                for hop in trace["prefix"] + trace["cycle"]:
                    hop["to"] = order[hop["to"]]
    return answers


def _run_dense(g, jobs, limit, seconds, backend, kind):
    frontend()
    from evidence import replay

    ids = {}
    nodes = []

    def visit(f):
        if f not in ids:
            if isinstance(f, str):
                op, name, idx = g["atoms"][f], f, [0, 0]
            else:
                op, name = f[0], ""
                idx = [visit(x) for x in f[1:]] + [0, 0]
            ids[f] = len(nodes)
            nodes.append(dict(op=op, name=name, left=idx[0], right=idx[1]))
        return ids[f]

    jobs = list(dict.fromkeys(jobs))
    queries = [
        dict(
            kind=kind,
            root=visit(f),
            fair=[dict(id=visit(x), strong=b) for x, b in fair],
        )
        for f, fair in jobs
    ]
    req = dict(
        version="stateright/1",
        initial=g["initial"],
        mode=g["mode"],
        nodes=nodes,
        queries=queries,
        limits=(
            dict(product_nodes=limit, product_edges=limit * 5)
            if backend == "stateright-tl"
            else {}
        ),
    )

    def truth(o):
        return sorted(ids[x] for x in o["truth"] if x in ids)

    rows = [
        dict(
            truth=truth(r),
            actions=[
                dict(name=a["name"], to=a["to"], truth=truth(a)) for a in r["actions"]
            ],
        )
        for r in g["rows"]
    ]
    encode = json.JSONEncoder(separators=(",", ":")).encode
    encoded = [encode(r) + "\n" for r in rows]
    binary = {
        "stateright-tl": "stateright-engine",
        "stateright": "stateright-upstream",
    }[backend]
    exe = os.environ.get(
        "SCOUT_ENGINE" if backend == "stateright-tl" else "SCOUT_UPSTREAM", binary
    )
    with subprocess.Popen(
        [exe],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as proc:
        timed_out = threading.Event()

        def expire():
            if proc.poll() is None:
                timed_out.set()
                proc.kill()

        timer = threading.Timer(seconds, expire)
        timer.start()
        try:
            print(json.dumps(req), file=proc.stdin, flush=True)
            # Native replay requests the same expansions again. Reuse only
            # exact repeats of a validated request within this batch.
            expansions = {}
            for line in proc.stdout:
                response = expansions.get(line)
                if response is None:
                    msg = json.loads(line)
                    if msg["version"] != req["version"]:
                        raise ValueError("wrong engine version")
                    if "expand" not in msg:
                        break
                    s = msg["expand"]
                    if type(s) != int or not 0 <= s < len(rows):
                        raise ValueError("bad expansion")
                    response = encoded[s]
                    if len(line) <= 64 and len(expansions) < min(len(rows), 4096):
                        expansions[line] = response
                proc.stdin.write(response)
                proc.stdin.flush()
            else:
                if timed_out.is_set():
                    raise EngineTimeout("engine timed out, no verdict")
                raise RuntimeError("engine stopped or timed out, no verdict")
            proc.stdin.close()
            if proc.wait() != 0 or msg["backend"] != backend:
                if timed_out.is_set():
                    raise EngineTimeout("engine timed out, no verdict")
                raise RuntimeError("engine failure")
        except BrokenPipeError as exc:
            if timed_out.is_set():
                raise EngineTimeout("engine timed out, no verdict") from exc
            raise
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            timer.join()
    if "complete" in msg and msg["complete"]["states"] != len(rows):
        raise ValueError("graph size changed")
    answers = {}
    for job, query, res in zip(jobs, queries, msg["results"], strict=True):
        v = res["verdict"]
        if v == "Inconclusive":
            if not res.get("reason") or "trace" in res:
                raise ValueError("malformed abstention")
        elif (
            v not in ("Verified", "Violated")
            or not msg.get("complete")
            or ("trace" in res) != (v == "Violated")
        ):
            raise ValueError("malformed result")
        # Rust also replays and checks each lasso. Re-evaluate it here with
        # the independent frontend fixed-point algorithm and only its sub-DAG.
        # A single query already owns the entire DAG and its row IDs.
        if "trace" in res and (kind != "ltl" or len(jobs) == 1):
            replay(req, rows, query, res)
        elif "trace" in res:
            relevant = set()

            def collect(f):
                if ids[f] in relevant:
                    return
                relevant.add(ids[f])
                if not isinstance(f, str):
                    for child in f[1:]:
                        collect(child)

            collect(job[0])
            relevant.update(ids[x] for x, _ in job[1])
            indexes = sorted(relevant)
            remap = {x: i for i, x in enumerate(indexes)}
            ns = [
                dict(
                    nodes[x],
                    left=remap.get(nodes[x]["left"], 0),
                    right=remap.get(nodes[x]["right"], 0),
                )
                for x in indexes
            ]

            def convert(r):
                return [remap[i] for i in r["truth"] if i in remap]

            tr = res["trace"]
            selected = {tr["start"]} | {h["to"] for h in tr["prefix"] + tr["cycle"]}
            sub = {
                i: dict(
                    truth=convert(rows[i]),
                    actions=[dict(a, truth=convert(a)) for a in rows[i]["actions"]],
                )
                for i in selected
            }
            replay(
                dict(req, nodes=ns),
                sub,
                dict(
                    query,
                    root=remap[query["root"]],
                    fair=[dict(a, id=remap[a["id"]]) for a in query["fair"]],
                ),
                res,
            )
        answers[job] = res
    return answers
