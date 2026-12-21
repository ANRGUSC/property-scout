"""Single-occurrence vacuity checks for universal temporal requirements."""

from .witness import explain


def variants(ast, positive=True, path=()):
    """Strengthen one leaf occurrence at a time, leaving all others intact."""
    if isinstance(ast, str):
        # Express constants using only existing atoms and the public grammar.
        replacement = ("and" if positive else "or", ast, ("not", ast))
        yield dict(path=list(path), atom=ast, replacement=not positive), replacement
        return
    op = ast[0]
    for i, child in enumerate(ast[1:], 1):
        flip = op == "not" or (op == "implies" and i == 1)
        for metadata, changed in variants(child, positive != flip, path + (i,)):
            yield metadata, ast[:i] + (changed,) + ast[i + 1:]


def measure(graph, jobs, check):
    """Run a separate batch so probe limits cannot change primary results."""
    groups = {}
    for job in dict.fromkeys(jobs):
        ast, fairness = job
        probes = groups[job] = []
        for info, stronger in variants(ast):
            if len(probes) == 128:
                raise ValueError("coverage supports at most 128 occurrences per requirement")
            probes.append((info, (stronger, fairness)))
    queries = list(dict.fromkeys(query for probes in groups.values() for _, query in probes))
    answers = check(graph, queries) if queries else {}
    for query, result in answers.items():
        if result["verdict"] == "Violated":
            explain(graph, query, result)
    by_job = {}
    for job, probes in groups.items():
        rows = []
        for info, query in probes:
            result = answers[query]
            status = {"Verified": "vacuous", "Violated": "sensitive",
                      "Inconclusive": "inconclusive"}[result["verdict"]]
            rows.append(dict(info, status=status, result=result))
        outcomes = {r["status"] for r in rows}
        status = ("vacuous" if "vacuous" in outcomes else
                  "inconclusive" if "inconclusive" in outcomes else "sensitive")
        by_job[job] = dict(status=status, probes=rows)
    return by_job


def structural_warnings(ast, path=()):
    """Exact, local Boolean identities missed by some single-leaf probes."""
    if isinstance(ast, str):
        return
    op, *args = ast
    if op in ("and", "or", "implies"):
        left, right = args
        if left == right:
            issue = "self-implication" if op == "implies" else "duplicate-operand"
            yield dict(path=list(path), issue=issue, operator=op)
        elif op in ("and", "or") and any(
                not isinstance(a, str) and a[0] == "not" and a[1] == b
                for a, b in ((left, right), (right, left))):
            yield dict(path=list(path), issue="complementary-operands", operator=op)
    for i, arg in enumerate(args, 1):
        yield from structural_warnings(arg, path + (i,))
