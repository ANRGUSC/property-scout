"""Command-line entry point. Run python -m scout --help."""

from pathlib import Path
import json, gzip, argparse
from .inventory import scan
from .adapters import from_record, auto_profile
from .miner import analysis, requery
from .engine import check_graph
from .contrast import rank, immutable
from .compare import compare
from .relations import infer, verify
from .patterns import Query, render
from .campaign import compare_ledgers, execute as execute_campaign, without_duplicates


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def write(path, obj):
    raw = json.dumps(obj, ensure_ascii=False, indent=2).encode()
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def model(path, bindings=None):
    data = read(path)
    if isinstance(data, list):
        return check_graph(data[0]), data[1]
    if data.get("format") == "sr-evidence/1":
        return from_record(data, **(bindings or {})), None
    return check_graph(data), None


def make_observations(d, inventory):
    import re

    out = {}
    for atom in d["atoms"]:
        key = atom.removeprefix("do ").lstrip("+")
        parts = re.sub("([a-z])([A-Z])", r"\1 \2", key).lower().split()
        tokens = set(x for x in parts if len(x) > 2)
        matches = []
        for h in inventory["hits"]:
            line = h["text"].lower()
            score = 3 * int(key.lower() in line) + sum(x in line for x in tokens)
            if score:
                matches.append((-score, h))
        out[atom] = [h for _, h in sorted(matches, key=lambda pair: pair[0])[:5]]
    return dict(
        revision=inventory["revision"], root=inventory["root"], possible_sources=out
    )


def emit_python(r, ids):
    """Generate real Python frontend property constructors, no eval."""

    def fmt(f):
        if isinstance(f, str):
            return "atoms[" + repr(f) + "]"
        op, a, *b = f
        if op == "not":
            return "(~" + fmt(a) + ")"
        if op in ("and", "or"):
            return "(" + fmt(a) + (" & " if op == "and" else " | ") + fmt(b[0]) + ")"
        if op not in ("always", "eventually", "next", "implies", "until", "weak_until"):
            raise ValueError(op)
        return fmt(a) + "." + op + "(" + (fmt(b[0]) if b else "") + ")"

    out = [
        "import stateright as sr",
        "",
        "def properties(atoms):",
        "    # Bind each key to an sr.atom or sr.step on the original model.",
        "    return [",
    ]
    index = {c["id"]: c for c in r["cards"]}
    for cid in ids:
        c = index[cid]
        mode = c["assumption"]
        args = [repr(cid), fmt(c["ast"])]
        if mode in ("weak", "strong"):
            args.extend(
                "sr." + mode + "(atoms[" + repr(x) + "])" for x in r["profile"]["fair"]
            )
        elif mode != "none":
            raise ValueError(mode)
        out.append("        sr.ltl(" + ", ".join(args) + "),")
    return "\n".join(out + ["    ]", ""])


def run_campaign_command(a, parser):
    from .campaign_report import render

    def ledger(path):
        raw = path.read_bytes()
        if path.suffix == ".gz":
            raw = gzip.decompress(raw)
        return json.loads(raw, object_pairs_hook=without_duplicates)

    inputs = [getattr(a, field) for field in ("manifest", "ledger", "baseline", "candidate")
              if hasattr(a, field)]
    outputs = [p.resolve() for p in (a.output, getattr(a, "html", None)) if p]
    if len(set(outputs)) != len(outputs) or set(outputs).intersection(p.resolve() for p in inputs):
        raise ValueError("choose separate input and output paths")

    def html(path, data):
        page = render(data)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(page, encoding="utf-8")

    if a.task == "campaign-report":
        return html(a.output, ledger(a.ledger))
    if a.task == "campaign-audit":
        from .audit import audit
        from .campaign import guard_outputs

        if outputs:
            guard_outputs(a.manifest, outputs)
        summary = audit(a.manifest, ledger(a.ledger), a.model)
        if a.output:
            write(a.output, summary)
        else:
            print(json.dumps(summary, indent=2))
        return
    if a.task == "campaign-diff":
        result = compare_ledgers(ledger(a.baseline), ledger(a.candidate))
    else:
        result = execute_campaign(a.manifest, a.model, seconds=a.seconds,
                                  product_limit=a.product_limit, backend=a.backend,
                                  cross_check=a.cross_check, coverage=a.coverage, outputs=outputs)
        if a.html:
            html(a.html, result)
    write(a.output, result)
    if a.fail_on_review and result["review_queue"]:
        parser.exit(1, f"{a.task}: review required, see JSON report\n")


def main():
    ap = argparse.ArgumentParser(prog="property-scout")
    sub = ap.add_subparsers(dest="task", required=True)
    from . import assurance, batch, charter, fidelity, maintenance, project_cli, qualification
    extensions = (project_cli, batch, assurance, charter, fidelity, maintenance, qualification)
    handlers = {}
    for extension in extensions:
        extension.register(sub)
        for name in extension.COMMANDS:
            handlers[name] = extension.dispatch
    from . import induce_cli
    from . import contract_hints
    contract_hints.register(sub)
    from . import pursuit
    pursuit.register(sub)
    induce_cli.register(sub)
    campaign = sub.add_parser("campaign", help="Check explicit requirements on approved local models")
    campaign.add_argument("manifest", type=Path)
    campaign.add_argument("--model", action="append", required=True)
    campaign.add_argument("-o", "--output", type=Path, required=True)
    campaign.add_argument("--backend", choices=("native", "portable"), default="native",
                          help="use portable for a Python-only check of scout/1 graphs")
    campaign.add_argument("--cross-check", action="store_true",
                          help="also check native primary verdicts using the portable checker")
    campaign.add_argument("--coverage", action="store_true",
                          help="test every atomic occurrence of verified LTL requirements")
    campaign.add_argument("--html", type=Path, help="also write a standalone offline review")
    campaign.add_argument("--seconds", type=int, default=90)
    campaign.add_argument("--product-limit", type=int, default=100000)
    campaign.add_argument("--fail-on-review", action="store_true",
                          help="write report and exit 1 if any result needs review")
    ledger_diff = sub.add_parser("campaign-diff", help="Compare two reviewed campaign results")
    ledger_diff.add_argument("baseline", type=Path)
    ledger_diff.add_argument("candidate", type=Path)
    ledger_diff.add_argument("-o", "--output", type=Path, required=True)
    ledger_diff.add_argument("--fail-on-review", action="store_true")
    report = sub.add_parser("campaign-report", help="Render an offline review from saved results")
    report.add_argument("ledger", type=Path)
    report.add_argument("-o", "--output", type=Path, required=True)
    audit = sub.add_parser("campaign-audit", help="Replay saved witnesses against approved models")
    audit.add_argument("manifest", type=Path)
    audit.add_argument("ledger", type=Path)
    audit.add_argument("--model", action="append", required=True)
    audit.add_argument("-o", "--output", type=Path)
    lift = sub.add_parser(
        "lean",
        help="Prove discovered local relations against the pinned SDDE extraction",
    )
    lift.add_argument("input", type=Path, help="SDDE repository root")
    lift.add_argument("analysis", type=Path, help="Trusted scout analyze directory")
    lift.add_argument("-o", "--output", type=Path, required=True)
    run = sub.add_parser(
        "analyze", help="Generate and execute a bounded driver for a trusted repository"
    )
    run.add_argument("input", type=Path)
    run.add_argument("-o", "--output", type=Path, default=Path("scout-run"))
    run.add_argument(
        "--plan",
        action="store_true",
        help="Discover interfaces without executing the project",
    )
    run.add_argument("--budget", type=int, default=600)
    run.add_argument("--top", type=int, default=10)
    run.add_argument(
        "--baseline", type=Path, help="Recheck the frozen formulas of a previous run"
    )
    run.add_argument(
        "--storage-fault",
        action="store_true",
        help="Also inject a changed commitment into the simulated RawNode storage",
    )
    run.add_argument("--fail-on-change", action="store_true")
    for cmd, helptext in [
        ("scan", "Index code landmarks without execution"),
        ("prepare", "Convert a recording and suggest an editable observation profile"),
        ("mine", "Check a recording or complete finite model"),
        ("diff", "Check frozen passing properties on another graph"),
        ("compare", "Try to certify observational equivalence"),
        ("emit", "Write Python frontend properties"),
    ]:
        p = sub.add_parser(cmd, help=helptext)
        p.add_argument("input", type=Path)
        if cmd in ("diff", "compare"):
            p.add_argument("other", type=Path)
        if cmd in ("prepare", "mine"):
            p.add_argument("--source", type=Path)
        if cmd in ("prepare", "mine", "compare", "diff"):
            p.add_argument("--bindings", type=Path)
        if cmd == "mine":
            p.add_argument("--profile", type=Path)
            p.add_argument("--budget", type=int, default=1500)
            p.add_argument("--product-limit", type=int, default=100000)
            p.add_argument("--ranking", choices=("role", "contrast"))
            p.add_argument("--html", type=Path)
        if cmd in ("mine", "emit"):
            p.add_argument("--top", type=int, default=10)
        p.add_argument("-o", "--output", type=Path, required=True)
    run.add_argument("--branching", action="store_true", help="Also discover branching-time hypotheses")
    for cmd in ("branch", "branch-diff", "check-history", "fault-graph", "quotient"):
        p = sub.add_parser(cmd)
        p.add_argument("input", type=Path)
        p.add_argument("-o", "--output", type=Path, required=True)
        if cmd == "branch-diff":
            p.add_argument("baseline", type=Path)
        if cmd == "branch":
            p.add_argument("--profile", type=Path)
            p.add_argument("--budget", type=int, default=30)
        if cmd == "check-history":
            p.add_argument("--mapping", type=Path, required=True)
            p.add_argument("--max-depth", type=int, default=64)
            p.add_argument("--max-paths", type=int, default=1000)
        elif cmd == "quotient":
            p.add_argument("--classes", type=Path, required=True)
        elif cmd != "fault-graph":
            p.add_argument("--product-limit", type=int, default=100000)
    a = ap.parse_args()
    if a.task == "pursue":
        return pursuit.execute(a, ap)
    if a.task == "hints":
        return contract_hints.execute(a, ap)
    if a.task == "induce":
        return induce_cli.execute(a, ap)
    if a.task in handlers:
        return handlers[a.task](a, ap)
    if a.task in ("campaign", "campaign-diff", "campaign-report", "campaign-audit"):
        try:
            run_campaign_command(a, ap)
        except (ValueError, KeyError, TypeError, OSError, RuntimeError, IndexError,
                AttributeError, OverflowError, EOFError) as exc:
            ap.exit(2, f"{a.task}: {exc}\n")
        return
    if a.task in ("branch", "branch-diff", "check-history", "fault-graph", "quotient"):
        from .branching import discover, recheck
        from .engine import frontend
        import os, subprocess
        try:
            # A mistyped output must never replace an input or retained evidence.
            outputs = [a.output]
            suffix = {"check-history": ".summary.json", "fault-graph": ".driver.json",
                      "quotient": ".mapping.json"}.get(a.task)
            if suffix:
                outputs.append(Path(str(a.output) + suffix))
            for dest in outputs:
                if dest.exists() or dest.is_symlink():
                    raise ValueError(f"choose a new output path: {dest}")
            if a.task == "fault-graph":
                from .fault_driver import generate
                g, meta = generate(a.input, a.output)
                write(a.output, g)
                write(Path(str(a.output) + ".driver.json"), meta)
                print(meta)
                return 0
            g, p = model(a.input)
            if a.task == "quotient":
                from .adapters import quotient, fingerprint
                h, mapping = quotient(g, read(a.classes))
                write(a.output, h)
                write(Path(str(a.output) + ".mapping.json"), dict(source=fingerprint(g), mapping=mapping))
                return 0
            if a.task == "check-history":
                frontend()
                try:
                    from histories import run as histories, status
                except ImportError as exc:
                    raise RuntimeError("check-history requires Frontends v0.4.0 in SR_HOME") from exc
                a.output.parent.mkdir(parents=True, exist_ok=True)
                import tempfile
                mapping = read(a.mapping)
                with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as out:
                    counts = histories(g, mapping, a.max_depth, a.max_paths, out,
                                       os.environ.get("SCOUT_HISTORY", "stateright-history"))
                    out.seek(0)
                    with a.output.open("x", encoding="utf-8") as dest:
                        import shutil
                        shutil.copyfileobj(out, dest)
                write(Path(str(a.output) + ".summary.json"), counts)
                print(counts)
                return status(counts)
            result = (discover(g, read(a.profile) if a.profile else p, a.budget, a.product_limit)
                      if a.task == "branch" else recheck(g, read(a.baseline), a.product_limit))
            write(a.output, result)
            return 3 if any(c["result"]["verdict"] == "Inconclusive" for c in result["cards"]) else 0
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, IndexError, subprocess.SubprocessError) as err:
            ap.error(str(err))
    if a.task == "lean":
        from .lean import lift

        try:
            return lift(a.input, a.analysis, a.output)
        except (OSError, RuntimeError, ValueError) as err:
            ap.error(str(err))
    if a.task == "analyze":
        from .workflow import workflow

        try:
            return workflow(a, write, read, emit_python)
        except (RuntimeError, ValueError, OSError) as err:
            ap.error(str(err))
    if a.task == "scan":
        data = scan(a.input)
        write(a.output, data)
        print(data["files"], "files,", len(data["hits"]), "candidate lines")
        return
    if a.task == "emit":
        r = read(a.input)
        ids = r.get("shortlist", [c["id"] for c in r["cards"] if c["rank"]])
        a.output.write_text(emit_python(r, ids[: a.top]))
        return
    bind = read(a.bindings) if a.bindings else {}
    if a.task == "diff":
        r = read(a.input)
        g, _ = model(a.other, bind)
        changes = requery(g, r)
        for cid in r.get("shortlist", []):
            if changes[cid]["verdict"] != "Verified":
                print(cid, changes[cid]["verdict"])
        write(
            a.output, dict(queries=changes, relations=verify(g, r.get("relations", [])))
        )
        return
    g, p = model(a.input, bind)
    if a.task == "compare":
        x = compare(g, model(a.other, bind)[0])
        write(a.output, x)
        print(x["detail"])
        return
    if a.task == "prepare":
        data = [g, p or auto_profile(g)]
        if a.source:
            data[1]["anchors"] = make_observations(g, scan(a.source))
        write(a.output, data)
        return
    if a.profile:
        p = read(a.profile)
    mode = a.ranking or ("role" if p else "contrast")
    if a.product_limit <= 0 or a.top < 1:
        raise ValueError("use positive limits")
    r = analysis(g, p, a.budget, a.product_limit)
    if a.source:
        r["profile"]["anchors"] = make_observations(g, scan(a.source))
    order, sizes = rank(g, r, max(30, a.top))
    r["contrast"] = order
    r["edit_counts"] = sizes
    r["relations"] = infer(g, r["profile"].get("keys"))
    r["relation_checks"] = verify(g, r["relations"])
    ids = (
        [c["id"] for c in order]
        if mode == "contrast"
        else [c["id"] for c in r["cards"] if c["rank"]]
    )
    r["shortlist"] = ids[: a.top]
    r["ranking"] = mode
    write(a.output, r)
    print(
        f'{r["states"]} states, {r["checked"]} candidates, {r["jobs"]} temporal checks'
    )
    index = {c["id"]: c for c in r["cards"]}
    for i, k in enumerate(r["shortlist"], 1):
        c = index[k]
        print(i, k, c["assumption"], c["formula"])
    print(
        len(r["relations"]),
        "supplemental relationships,",
        r["counts"].get("challenge", 0),
        "refuted high-priority candidates",
    )
    if a.html:
        from .viewer import single

        single(r, g, a.html, a.input.name)


if __name__ == "__main__":
    raise SystemExit(main())
