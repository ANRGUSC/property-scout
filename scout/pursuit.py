"""Incremental exploration of frozen requirements across bounded configurations."""

from collections import Counter
from contextlib import closing
import gzip
import json
from pathlib import Path
import sqlite3

from .adapters import fingerprint
from .campaign import validate_digest, validate_graph_packet, without_duplicates
from .engine import check_graph
from .patterns import F, G, I, N, X
from .portable import run
from .witness import explain


def check_one(graph, formula, trigger, limit):
    """Record a raw result only. A missing trigger never qualifies as success."""
    check_graph(graph)
    if graph["atoms"].get(trigger) != "step":
        raise ValueError("unknown trigger")
    hits = sum(trigger in a["truth"] for row in graph["rows"] for a in row["actions"])
    job = (formula, ())
    result = run(graph, [job], limit=limit)[job] if hits else dict(verdict="Unexercised")
    if result["verdict"] == "Violated":
        result = dict(result, replay=explain(graph, job, result))
    return dict(result, hits=hits, graph=fingerprint(graph))


def _hypothesis(row):
    # Reconstruct the small induced grammar. Never interpret rendered text.
    event, atom, value = row["trigger"], row["atom"], row["value"]
    if not isinstance(event, str) or not isinstance(atom, str) or type(value) is not bool:
        raise ValueError("invalid induced literal")
    literal = atom if value else N(atom)
    rhs = {"pre": literal, "next": X(literal), "response": X(F(literal))}
    formula = G(I(event, rhs[row["phase"]]))
    if fingerprint(formula) != fingerprint(row["formula"]):
        raise ValueError("formula disagrees with induced hypothesis")
    return formula


def _prepare(frozen, graphs):
    if (frozen.get("format") != "scout-suggestions/1"
            or not isinstance(frozen["candidates"], list)):
        raise ValueError("expected scout-suggestions/1")
    training = {frozen["source"], *frozen.get("training", [])}
    for digest in training:
        validate_digest(digest)
    rows = frozen["candidates"]
    formulas = [_hypothesis(row) for row in rows]
    if len(set(formulas)) != len(rows):
        raise ValueError("duplicate hypothesis")
    targets, support = {}, {}
    for graph in graphs:
        if graph.get("format") != "scout/1":
            raise ValueError("expected scout/1")
        validate_graph_packet(graph)
        key = fingerprint(graph)
        if key in training or key in targets:
            raise ValueError("duplicate target or training configuration")
        for row in rows:
            if (graph["atoms"].get(row["trigger"]) != "step"
                    or graph["atoms"].get(row["atom"]) != "state"):
                raise ValueError("missing or incompatible observable")
        targets[key] = graph
        support[key] = Counter(e for state in graph["rows"] for edge in state["actions"]
                               for e in set(edge["truth"]))
    if not targets:
        raise ValueError("provide at least one target")
    return formulas, targets, support


def _choose(todo, rows, support, results):
    seen, tested, refuted = Counter(), Counter(), set()
    for (i, key), result in results.items():
        if result["hits"]:
            seen[rows[i]["trigger"]] += 1
            tested[i] += 1
        if result["verdict"] == "Violated":
            refuted.add(i)

    def priority(pair):
        i, key = pair
        trigger = rows[i]["trigger"]
        count = support[key][trigger]
        return (not count, bool(seen[trigger]), i not in refuted,
                tested[i], seen[trigger], i, -count, key)

    return min(todo, key=priority)


def pursue(frozen, graphs, db, budget, limit=100000):
    """Spend up to budget new pair attempts and return the current target matrix."""
    if type(budget) is not int or budget < 0 or type(limit) is not int or limit < 1:
        raise ValueError("expected nonnegative budget and positive limit")
    formulas, targets, support = _prepare(frozen, graphs)
    rows = frozen["candidates"]
    # Changing checker semantics must start a fresh history.
    study = fingerprint(["pursuit-portable/1", frozen])
    pairs = [(i, key) for i in range(len(rows)) for key in sorted(targets)]
    results, attempts = {}, []
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA trusted_schema = OFF")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS pursuit_studies(
                id TEXT PRIMARY KEY, suggestions TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pursuit_attempts(
                seq INTEGER PRIMARY KEY, study TEXT, candidate INTEGER, graph TEXT,
                node_limit INTEGER, result TEXT,
                UNIQUE(study, candidate, graph, node_limit));
        """)
        with conn:
            conn.execute("INSERT OR IGNORE INTO pursuit_studies VALUES (?, ?)",
                         (study, json.dumps(frozen, allow_nan=False)))
        for i, key, cap, raw in conn.execute(
                "SELECT candidate, graph, node_limit, result FROM pursuit_attempts "
                "WHERE study=? ORDER BY seq", (study,)):
            if key not in targets:
                continue
            result = json.loads(raw)
            if result["verdict"] == "Violated":
                result["replay"] = explain(targets[key], (formulas[i], ()), result)
            results[i, key] = dict(result, limit=cap)
        todo = {p for p in pairs if p not in results or
                (results[p]["verdict"] == "Inconclusive" and results[p]["limit"] < limit)}
        while todo and len(attempts) < budget:
            i, key = _choose(todo, rows, support, results)
            result = check_one(targets[key], formulas[i], rows[i]["trigger"], limit)
            with conn:
                conn.execute("INSERT INTO pursuit_attempts "
                             "(study,candidate,graph,node_limit,result) VALUES (?,?,?,?,?)",
                             (study, i, key, limit, json.dumps(result, allow_nan=False)))
            results[i, key] = dict(result, limit=limit)
            attempts.append(dict(candidate=i, graph=key, verdict=result["verdict"]))
            todo.remove((i, key))

    matrix = []
    for i, key in pairs:
        default = dict(graph=key, hits=support[key][rows[i]["trigger"]], verdict="Pending")
        matrix.append(dict(candidate=i, **results.get((i, key), default)))
    counts = Counter(r["verdict"] for r in matrix)
    return dict(format="scout-pursuit/1", study=study, review_required=True,
                candidates=rows, graphs=list(targets),
                attempts=attempts, remaining=len(todo), results=matrix,
                counts={k: counts[k] for k in ("Pending", "Inconclusive", "Unexercised",
                                               "Verified", "Violated")})


def register(sub):
    cmd = sub.add_parser("pursue", help="Resume testing frozen suggestions on approved graphs")
    cmd.add_argument("suggestions", type=Path)
    cmd.add_argument("graphs", nargs="+", type=Path)
    cmd.add_argument("--db", type=Path, required=True)
    cmd.add_argument("--budget", type=int, required=True, help="new pair attempts (0 to inspect)")
    cmd.add_argument("--limit", type=int, default=100000, help="portable node cap per attempt")
    cmd.add_argument("-o", "--output", type=Path)


def _read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf8") as stream:
        return json.load(stream, object_pairs_hook=without_duplicates)


def execute(args, parser):
    try:
        if args.output and (args.output.exists() or args.output.resolve() == args.db.resolve()):
            raise ValueError("choose a fresh output path distinct from the database")
        report = pursue(_read(args.suggestions), map(_read, args.graphs),
                        args.db, args.budget, args.limit)
        data = json.dumps(report, indent=2, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            opener = gzip.open if args.output.suffix == ".gz" else open
            with opener(args.output, "xt", encoding="utf8") as stream:
                stream.write(data + "\n")
        else:
            print(data)
    except (OSError, EOFError, ValueError, AttributeError, TypeError, KeyError,
            IndexError, RecursionError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, f"pursue: {exc}\n")
