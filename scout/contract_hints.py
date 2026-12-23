"""Extract review-only LTL hypotheses from a small, static source language."""

import ast
import gzip
import hashlib
import json
from pathlib import Path
import re

from .adapters import fingerprint
from .campaign import formula as validate_formula
from .engine import check_graph
from .induce_cli import _load
from .patterns import A, F, G, I, N, O, X, render


def _atom(atoms, name, kind):
    if atoms.get(name) != kind:
        raise ValueError(f"expected a declared {kind} atom: {name}")
    return name


def _predicate(node, atoms):
    if isinstance(node, ast.Name):
        return _atom(atoms, node.id, "state")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return N(_predicate(node.operand, atoms))
    if isinstance(node, ast.BoolOp):
        combine = A if isinstance(node.op, ast.And) else O
        result = _predicate(node.values[0], atoms)
        for child in node.values[1:]:
            result = combine(result, _predicate(child, atoms))
        return result
    raise ValueError("expected state names with not/and/or")


def _assertion(stmt):
    if isinstance(stmt, ast.Assert):
        return stmt.test
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call = stmt.value
        fn = call.func
        if (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                and fn.value.id == "self" and fn.attr in ("assertTrue", "assertFalse")):
            if len(call.args) != 1 or call.keywords:
                return False
            return (call.args[0] if fn.attr == "assertTrue"
                    else ast.UnaryOp(op=ast.Not(), operand=call.args[0]))
    return None


def _python(source, atoms, record):
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for stmt in ast.walk(tree):
        if isinstance(stmt, functions) and ast.get_docstring(stmt, clean=False):
            # Read literal lines, preserving physical line numbers. Reject escapes
            # or concatenation rather than guessing the source of a decoded line.
            doc = stmt.body[0]
            raw = ast.get_source_segment(source, doc)
            if "\\" in raw or not re.fullmatch(r'''(?s)("""|\x27{3})(?:(?!\1).)*\1''', raw):
                if re.search(r"(?im)^\s*(requires|ensures):", doc.value.value):
                    record(doc.lineno, "api", reason="expected one plain triple-quoted docstring")
            else:
                for offset, line in enumerate(raw[3:-3].split("\n")):
                    _line(line, doc.lineno + offset, atoms, record, stmt.name)
        expr = _assertion(stmt)
        if expr is None:
            continue
        parent = parents[stmt]
        try:
            if not isinstance(parent, (ast.Module, *functions)):
                raise ValueError("conditional or nested assertion")
            if expr is False:
                raise ValueError("expected a single Boolean argument")
            predicate = _predicate(expr, atoms)
            previous = parent.body.index(stmt)
            trigger = None
            if previous:
                prev = parent.body[previous - 1]
                if (isinstance(prev, ast.Expr) and isinstance(prev.value, ast.Call)
                        and _assertion(prev) is None):
                    call = prev.value
                    if not isinstance(call.func, ast.Name) or call.args or call.keywords:
                        raise ValueError("expected a direct zero-argument step call")
                    trigger = _atom(atoms, call.func.id, "step")
            formula = G(I(trigger, X(predicate))) if trigger else G(predicate)
            validate_formula(json.loads(json.dumps(formula)), atoms)
            record(stmt.lineno, "assertion", formula, trigger, end=stmt.end_lineno,
                   start=prev.lineno if trigger else stmt.lineno)
        except ValueError as exc:
            record(stmt.lineno, "assertion", reason=str(exc), end=stmt.end_lineno)


def _line(line, lineno, atoms, record, function=None):
    line = line.strip().removeprefix("- ").strip()
    kind = "api" if function else "documentation"
    if not re.match(r"(?i)(requires|ensures):" if function else
                    r"(?i)(always|never|after|before)\b", line):
        return
    try:
        trigger = None
        if function:
            match = re.fullmatch(r"(?i:(requires|ensures)):\s+(not )?(\w+)\.?", line)
            if not match:
                raise ValueError("unsupported API clause")
            phase, negative, name = match.groups()
            trigger = _atom(atoms, function, "step")
            phase = phase.lower()
        else:
            match = re.fullmatch(r"(?i:(always|never)) (\w+)\.?", line)
            if match:
                phase, name = match.groups()
                negative = phase.lower() == "never"
            else:
                match = re.fullmatch(
                    r"(?i:(before|after)) (\w+), (immediately |eventually )?(not )?(\w+)\.?", line)
                if not match:
                    raise ValueError("unsupported documentation clause")
                when, trigger, timing, negative, name = match.groups()
                _atom(atoms, trigger, "step")
                if when.lower() == "before" and timing is None:
                    phase = "requires"
                elif when.lower() == "after" and timing:
                    phase = timing.strip()
                else:
                    raise ValueError("specify before, after immediately, or after eventually")
        predicate = _atom(atoms, name, "state")
        if negative:
            predicate = N(predicate)
        if phase in ("ensures", "immediately"):
            predicate = X(predicate)
        elif phase == "eventually":
            predicate = X(F(predicate))
        record(lineno, kind, G(I(trigger, predicate)) if trigger else G(predicate), trigger)
    except ValueError as exc:
        record(lineno, kind, reason=str(exc))


def report(graph, sources):
    """Bind exact names to a validated graph without executing source files."""
    check_graph(graph)
    candidates, refused, files = [], [], []
    for path in map(Path, sources):
        raw = path.read_bytes()
        source = raw.decode("utf8").replace("\r\n", "\n").replace("\r", "\n")
        lines = source.split("\n")
        origin = dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest())
        files.append(origin)

        def record(line, kind, formula=None, trigger=None, *, reason=None, start=None, end=None):
            start, end = start or line, end or line
            provenance = dict(**origin, kind=kind, line=line, start=start, end=end,
                              excerpt="\n".join(lines[start - 1:end]))
            if reason:
                refused.append(dict(provenance=provenance, reason=reason))
                return
            row = dict(provenance=provenance, formula=formula, text=render(formula))
            if trigger:
                row["trigger"] = trigger
            candidates.append(row)

        if path.suffix == ".py":
            _python(source, graph["atoms"], record)
        elif path.suffix in (".md", ".txt", ".rst"):
            for line, content in enumerate(lines, 1):
                _line(content, line, graph["atoms"], record)
        else:
            raise ValueError(f"unsupported source type: {path}")
    return dict(format="scout-hints/1", source=fingerprint(graph), files=files,
                review_required=True, candidates=candidates, refused=refused)


def register(sub):
    cmd = sub.add_parser("hints", help="Extract review candidates from assertions and contracts")
    cmd.add_argument("graph", type=Path)
    cmd.add_argument("sources", type=Path, nargs="+")
    cmd.add_argument("-o", "--output", required=True, type=Path)


def execute(args, parser):
    try:
        result = report(_load(args.graph), args.sources)
        data = json.dumps(result, indent=2, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        opener = gzip.open if args.output.suffix == ".gz" else open
        with opener(args.output, "xt", encoding="utf8") as stream:
            stream.write(data + "\n")
    except (OSError, EOFError, ValueError, AttributeError, TypeError, KeyError, IndexError,
            SyntaxError, RecursionError) as exc:
        parser.exit(2, f"hints: {exc}\n")
