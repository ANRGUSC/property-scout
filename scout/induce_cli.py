"""Discover review candidates, optionally checking transfer without re-ranking."""

import gzip
import json
from pathlib import Path

from .adapters import fingerprint
from .campaign import without_duplicates
from .engine import check_graph
from .patterns import render
from .portable import run
from .witness import explain


def register(sub):
    cmd = sub.add_parser("induce", help="Suggest event guards and effects from a scout/1 graph")
    cmd.add_argument("input", type=Path)
    cmd.add_argument("--train", type=Path, action="append", default=[],
                     help="additional training configuration (repeatable)")
    cmd.add_argument("--responses", action="store_true",
                     help="mine strict-future response hypotheses with --train")
    cmd.add_argument("--against", type=Path, help="Test the frozen suggestions on another graph")
    cmd.add_argument("--top", type=int, default=10)
    cmd.add_argument("-o", "--output", type=Path, required=True)


def _load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf8") as f:
        return check_graph(json.load(f, object_pairs_hook=without_duplicates))


def report(source, limit=10, against=None, *, train=(), responses=False):
    from .induction import suggest
    if train:
        from . import generalize
        inputs = [source, *train]
        if len(set(map(fingerprint, inputs))) != len(inputs):
            raise ValueError("duplicate training configuration")
        method = generalize.responses if responses else generalize.suggest
        rows = method(inputs, limit=limit)
    elif responses:
        raise ValueError("--responses requires --train")
    else:
        rows = suggest(source, limit=limit)
    for row in rows:
        row["text"] = render(row["formula"])
    result = dict(format="scout-suggestions/1", source=fingerprint(source),
                  review_required=True, candidates=rows)
    if train:
        result["training"] = list(map(fingerprint, inputs))
        result["family"] = "responses" if responses else "guards-and-effects"
    if against is None:
        return result
    check_graph(against)
    result["against"] = fingerprint(against)
    if train and result["against"] in result["training"]:
        raise ValueError("transfer graph duplicates training data")
    if source["atoms"] != against["atoms"]:
        raise ValueError("transfer requires the same atom names and kinds")
    from collections import Counter
    hits = Counter(k for state in against["rows"] for edge in state["actions"]
                   for k in set(edge["truth"]))
    jobs = [(r["formula"], ()) for r in rows if hits[r["trigger"]]]
    answers = run(against, jobs)
    for row in rows:
        job = (row["formula"], ())
        count = hits[row["trigger"]]
        answer = answers[job] if count else dict(verdict="Unexercised")
        row["transfer"] = dict(answer, support=count)
        if answer["verdict"] == "Violated":
            row["transfer"]["replay"] = explain(against, job, answer)
    return result


def execute(args, parser):
    try:
        source = _load(args.input)
        target = _load(args.against) if args.against else None
        data = json.dumps(report(source, args.top, target,
                                 train=[_load(path) for path in args.train],
                                 responses=args.responses), indent=2, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        opener = gzip.open if args.output.suffix == ".gz" else open
        with opener(args.output, "xt", encoding="utf8") as f:
            f.write(data + "\n")
    except (OSError, EOFError, ValueError, AttributeError, TypeError, KeyError, IndexError) as exc:
        parser.exit(2, f"induce: {exc}\n")
