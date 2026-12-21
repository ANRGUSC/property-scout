"""Score committed project evidence against the frozen sequence contract."""

from collections import Counter
from hashlib import sha256
from pathlib import Path

from scout import assurance, campaign, gates, project
from scout.adapters import fingerprint

from . import adjudicate, oracle


def _require(condition, detail):
    if not condition:
        raise ValueError(f"container score: {detail}")


def _contract(path):
    """Bind the supplied campaign to the oracle without trusting its row IDs."""
    manifest = adjudicate.read(path)
    expected = oracle.predictions()
    adjudicate.check("predictions", adjudicate.read(Path(__file__).with_name("predictions.json")),
                     expected)
    axes = {f"{lang}_{policy}_{cap}": (lang, policy, cap)
            for lang in ("py", "cpp", "rust") for policy in oracle.policies()
            for cap in oracle.CAPACITIES}
    _, plans = campaign.plan(path, list(axes))
    adjudicate.check("requirements", manifest["requirements"], adjudicate.requirements())
    _require(manifest["component"] == "Bounded containers" and
             [s["id"] for s in manifest["models"]] == list(axes), "campaign selection")
    states, revisions = {}, {}
    for model, spec, bounds, revision, graph, _ in plans:
        lang, policy, cap = axes[model]
        _require((spec["machine"], spec["representation"], spec["configuration"]) ==
                 (policy, lang, f"cap{cap}"), f"{model} axes")
        _require(bounds == f"capacity {cap}, keys A B C, actions A B C take clear"
                 and spec["path"] == model + ".json"
                 and revision.startswith("sha256:")
                 and revisions.setdefault(lang, revision) == revision, f"{model} binding")
        campaign.validate_digest(revision[7:])
        edges = {s: {a: oracle.step(policy, cap, s, a) for a in oracle.COMMANDS}
                 for s in oracle.reachable(policy, cap)}
        adjudicate.check(model, graph, adjudicate.graph_for(edges))
        states[model] = tuple(edges)
    return manifest, axes, states, expected


def _replay(policy, cap, states, trace, claim=None):
    """Read action labels only as inputs. Check all visited destinations and the loop."""
    _require(trace["start"] == 0 and trace["cycle"], "missing initial state or cycle")
    pre = ()
    failed = False
    for part in ("prefix", "cycle"):
        entry = pre
        for hop in trace[part]:
            command = hop["action"]
            post, removed = oracle.step(policy, cap, pre, command)
            _require(states[hop["to"]] == post, "witness leaves contract graph")
            if claim == "keepsA":
                failed |= command == "A" and "A" not in post
            elif claim == "takesMin":
                failed |= command == "take" and bool(pre) and removed != min(pre)
            elif claim == "keepsOld":
                failed |= command in oracle.KEYS and not set(pre).issubset(post)
            pre = post
    _require(pre == entry, "open witness cycle")
    # Sensitivity probes refute changed formulas, checked by _audit_run.
    _require(claim is None or failed, f"no actual {claim} violation on witness")


def score(database, manifest_path, *, previous=False):
    """Count each model/claim once after both attempts and both checkers agree."""
    manifest, axes, states, expected = _contract(Path(manifest_path))
    order = [model for policy in sorted(oracle.policies(), key=lambda p: sha256(p.encode()).digest())
             for model in sorted(axes) if axes[model][1] == policy]
    models, collapsed, counts = [], set(), Counter()
    engines = None
    # Pin the original checker separately from the candidate under test.
    portable = ("229855e81e9c51c1bd92cd222b5c68d744c1ba6dbce11c2016e81281d6bc0de4"
                if previous else campaign.portable_identity())
    with project.connect(database) as db:
        db.execute("BEGIN")
        _require(db.execute("SELECT id FROM versions").fetchall() == [(1,)], "version history")
        snapshot = project._Snapshot(project._version_row(db, 1))
        with project._mount(db, snapshot, None) as path:
            adjudicate.check("snapshot", snapshot.manifest, manifest)
            for number, run in enumerate(project.history(db), 1):
                _require(run["run_id"] == number and run["version"] == 1
                         and run["repeated"] is True and run["reviews"] == [], "run metadata")
                attempts = assurance._audit_run(path, run, _snapshot=snapshot)
                selected = run["audit"]["models"]
                _require(selected and selected == order[len(models):len(models)+len(selected)],
                         "missing, duplicate or out-of-order models")
                models.extend(selected)
                pairs = {(m, c) for m in selected for c in oracle.CLAIMS}
                for key, rows in zip(("ledger", "repeat"), attempts, strict=True):
                    ledger = run[key]
                    if engines is None:
                        engines = {kind: campaign.engine_identity(kind) for kind in ("ltl", "recover")}
                    _require(ledger["backend"] == "mixed" and ledger["engines"] == engines
                             and ledger["limits"] == dict(seconds_per_model_query_kind=90,
                                                         product_nodes=100000), "checker settings")
                    _require(rows.keys() == pairs and len(ledger["cells"]) == len(pairs), "missing cells")
                    for cell in ledger["cells"]:
                        model, claim = cell["model"], cell["requirement"]
                        _, policy, cap = axes[model]
                        verdict = expected[policy][str(cap)][claim]
                        gate = rows[model, claim]
                        cross = cell["cross_check"]
                        label = f"{key} {model}/{claim}"
                        _require(gate["status"] == "Inconclusive" and all(
                            item["status"] == ("unknown" if name in gates.HUMAN else "pass")
                            for name, item in gate["gates"].items()), f"{label} gates")
                        _require(cell["adequacy"] == "trigger-reached" and cell["exposure"] > 0
                                 and cell["status"] == cell["result"]["verdict"] == verdict
                                 and cross["status"] == verdict and cross["engine_sha256"] == portable,
                                 f"{label} verdict or exposure")
                        if key == "ledger":
                            counts[verdict] += 1
                            collapsed.add((policy, cap, claim))
                        if verdict == "Violated":
                            for raw in (cell["result"], cross):
                                _replay(policy, cap, states[model], raw["trace"], claim)
                                counts["replays"] += 1
                        for probe in cell["coverage"]["probes"]:
                            _replay(policy, cap, states[model], probe["result"]["trace"])
                            counts["probes"] += 1
    _require(counts["replays"] == 4 * counts["Violated"], "incomplete replay")
    return dict(models=models, validated=5 * len(models), verified=counts["Verified"],
                violated=counts["Violated"], replays=counts["replays"],
                probe_replays=counts["probes"], collapsed=len(collapsed))
