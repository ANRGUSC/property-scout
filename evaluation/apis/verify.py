"""Build API campaigns, resume on disk and replay both engines on real objects."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scout import assurance, batch, campaign, gates, project
from scout.adapters import fingerprint
from . import capture, oracle


HERE = Path(__file__).resolve().parent
FROZEN = "7118a6ce16a8637a6533754f0788e963698b7dbe41ec7084e1dbaadcf7c5ee69"
NEXT = ["next", ["not", "ready"]]
CLAIMS = {
    "sqlite": [("begin", ["next", "active"]), ("rollback", ["next", "clean"]),
               ("put1", ["next", "clean"]), ("commit", "ok")],
    "stream": [("rewind", ["next", "clean"]), ("cut", NEXT), ("read", NEXT), ("write", "ok")],
    "permits": [("probe", "same"), ("acquire", "ok"),
                ("release", ["next", "ready"]), ("release", "ok")],
}
OUTCOMES = {"ok", "invalid", "empty", "full", "eof"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def compare(actual, reference, label):
    require(json.dumps(actual, sort_keys=True) == json.dumps(reference, sort_keys=True), label)


def labels(family, state, initial):
    if family == "sqlite":
        ready = state[1]
        clean = state[0] == state[2]
    elif family == "stream":
        ready = state[1] < len(state[0])
        clean = state[1] == 0
    else:
        ready = state[0] > 0
        clean = state == initial
    return [a for a, present in (("home", state == initial), ("active", family == "sqlite" and ready),
                                ("ready", ready), ("clean", clean)) if present]


def build_graph(family, observations):
    initial = observations["initial"]
    commands = observations["commands"]
    atoms = {key: "state" for key in ("home", "active", "ready", "clean")}
    atoms.update({key: "step" for key in sorted(OUTCOMES | set(commands) | {"same"})})
    states = list(dict.fromkeys(tuple(src) for src, *_ in observations["edges"]))
    require(list(states[0]) == initial, "wrong first state")
    rows = [dict(truth=labels(family, list(s), initial), actions=[]) for s in states]
    for src, cmd, dst, outcome in observations["edges"]:
        truth = [cmd] + ([outcome] if outcome in OUTCOMES else []) + (["same"] if src == dst else [])
        rows[states.index(tuple(src))]["actions"].append(
            dict(name=cmd, to=states.index(tuple(dst)), truth=truth))
    require(all([a["name"] for a in r["actions"]] == commands for r in rows), "missing actions")
    return dict(format="scout/1", mode="Terminal", initial=[0], atoms=atoms, rows=rows)


def requirements(family):
    specs = []
    for n, (trigger, consequent) in enumerate(CLAIMS[family], 1):
        formula = ["always", ["implies", trigger, consequent]]
        specs.append(dict(id=f"rule{n}", kind="ltl", trigger=trigger, formula=formula,
                          reference=f"CONTRACT.md / {family} / {n}", statement=json.dumps(formula)))
    return specs + [dict(id="recovery", kind="recover", trigger="ready", formula="home",
                         reference="CONTRACT.md / recovery", statement="Can always return home.")]


def replay(name, observed, trace):
    """Use only command labels to drive fresh objects through every prefix."""
    states = list(dict.fromkeys(tuple(src) for src, *_ in observed["edges"]))
    steps = {(tuple(src), command): [dst, outcome] for src, command, dst, outcome in observed["edges"]}
    state = tuple(observed["initial"])
    compare(capture.observe(name, []), [list(state), "reset"], "bad reset")
    history = []
    require(trace["start"] == 0, "wrong start")
    for segment in ("prefix", "cycle"):
        entry = state
        for hop in trace[segment]:
            command = hop["action"]
            history.append(command)
            answer = capture.observe(name, history)
            compare(answer, steps[state, command], f"{name} API reply at {history}")
            state = tuple(answer[0])
            require(state == states[hop["to"]], "wrong replay target")
    require(state == entry, "cycle not closed")


def save(path, obj):
    with path.open("x", encoding="utf-8") as f:
        print(json.dumps(obj, indent=2, sort_keys=True), file=f)


def study(folder, family, predicted):
    folder.mkdir()
    names = sorted(k for k in predicted if k.startswith(family))
    require(len(names) == 3, "configuration count")
    actual, models, counts = {}, [], Counter()
    revision = sha256(Path(capture.__file__).read_bytes()).hexdigest()
    for name in names:
        obs = actual[name] = capture.capture(name)
        compare(obs, {k: v for k, v in predicted[name].items() if k != "verdicts"}, name)
        graph = build_graph(family, obs)
        save(folder / f"{name}.observed.json", obs)
        save(folder / f"{name}.json", graph)
        models.append(dict(id=name, path=f"{name}.json", revision="sha256:"+revision,
                           bounds=", ".join(obs["commands"]), machine=family, configuration=name,
                           representation="python", sha256=fingerprint(graph)))
        counts["histories"] += sum(len(obs["commands"])**n for n in range(5))
        counts["states"] += len(graph["rows"])
        counts["transitions"] += len(obs["edges"])
    claims = requirements(family)
    path, dbpath = folder / "campaign.json", folder / "project.db"
    save(path, dict(schema="scout-campaign/1", component=family, requirements=claims, models=models))
    with project.connect(dbpath, create=True) as db:
        project.register(db, path, names)
    paused = batch.start(dbpath, family, models=names, backend="dual", max_models=1)
    final = batch.resume(dbpath, family)
    require(paused["status"] == "paused" and paused["pending"] == names[1:]
            and final["completed"][:1] == paused["completed"] and final["status"] == "complete",
            "bad handoff")
    verdicts = {}
    with project.connect(dbpath) as db:
        batch.validate(db)
        runs = list(project.history(db))
        require(len(runs) == 3, "unexpected resubmission")
        for name, run in zip(names, runs, strict=True):
            require(run["repeated"] and run["audit"]["models"] == [name], "repeat or model drift")
            attempts = assurance._audit_run(path, run)
            for key, rows in zip(("ledger", "repeat"), attempts, strict=True):
                cells = {c["requirement"]: c for c in run[key]["cells"]}
                for req, verdict in zip(claims, predicted[name]["verdicts"], strict=True):
                    rid = req["id"]
                    cell, gate = cells[rid], rows[name, rid]
                    cross = cell["cross_check"]
                    require(cell["status"] == verdict == cross["status"] and cell["exposure"] > 0
                            and cross["engine_sha256"] == campaign.portable_identity(), f"{name}/{rid}")
                    require(gate["status"] == "Inconclusive" and all(
                        gate["gates"][k]["status"] == "unknown" for k in gates.HUMAN), "promotion")
                    if key == "ledger":
                        counts[verdict] += 1
                        verdicts.setdefault(name, {})[rid] = verdict
                    if verdict == "Violated":
                        for raw in (cell["result"], cross):
                            replay(name, actual[name], raw["trace"])
                            counts["api_replays"] += 1
    require(counts["Verified"] + counts["Violated"] == 15
            and counts["api_replays"] == 4 * counts["Violated"], "incomplete study")
    return dict(counts=dict(counts), verdicts=verdicts)


def run(root):
    raw = (HERE / "predictions.json").read_bytes()
    require(sha256(raw).hexdigest() == FROZEN, "predictions changed")
    expected = json.loads(raw)
    compare(oracle.predict(), expected, "oracle drift")
    families = {key: study(root / key, key, expected) for key in CLAIMS}
    totals = sum((Counter(r["counts"]) for r in families.values()), Counter())
    result = dict(predictions_sha256=FROZEN, families=families, totals=dict(totals))
    save(root / "results.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        if args.directory:
            args.directory.mkdir(parents=True)
        result = run(args.directory or Path(tmp))
        print(json.dumps(result["totals"], indent=2))
