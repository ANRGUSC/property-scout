import json
from scout.adapters import from_record


def raft(path):
    # Exclude the original invariant and both reachability-only predicates.
    keep = {"1": "submitted", "2": "committed", "4": "controller", "5": "complete"}
    patterns = {
        "stop": r"stop .*",
        "restart": r"restart .*",
        "retry": "retry .*",
        "propose": "propose .*",
        "lost": "propose .*lose AppendEntries",
        "elect": "elect .*",
    }
    g = from_record(json.load(open(path)), keep, patterns)
    return g, dict(
        roles=dict(
            submitted="start",
            committed="effect",
            complete="outcome",
            controller="service",
            stop="fault",
            restart="restore",
            retry="event",
            propose="start",
            lost="fault",
            elect="event",
        ),
        fair=["controller"],
        windows=[["stop", "restart"]],
        keys={},
        sources=[
            "stateright-frontends/go/examples/raft/model.go · properties, model, complete, accepted",
            "Single B. All restarts share a class. A restart of another node could discharge a stop. Check keyed follow-ups.",
            "Poll remains enabled. Controller is the class of all non-poll actions. No log agreement predicate supplied.",
        ],
    )


def observe(repos, dest):
    """Add local read-only observables to a temporary copy of the controller.
    No transition or stock query is changed. Record both adapters' graphs."""
    import os, shutil, tempfile, subprocess
    from pathlib import Path

    d = Path(dest).resolve()
    d.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        shutil.copytree(Path(repos) / "stateright-frontends/go", base / "go")
        go = base / "go"
        main = go / "examples/raft/main.go"
        old = "ps := properties()"
        if main.read_text().count(old) != 1:
            raise ValueError("unknown controller")
        main.write_text(
            main.read_text().replace(
                old,
                old + """
        for i := range 3 {
            ps = append(ps, sr.Reachable(fmt.Sprintf("A%d",i+1),
                func(s state) bool { return s.Nodes[i].contains("A") }))
        }""",
            )
        )
        for flavor, tags, src in [
            ("raft35", ["-tags", "raft35"], "/worker"),
            ("raft36", [], "/worker"),
            ("run", [], ""),
        ]:
            subprocess.run(
                [
                    "go",
                    "build",
                    *tags,
                    "-o",
                    str(base / flavor),
                    "./examples/raft" + src,
                ],
                cwd=go,
                check=True,
            )
        for case in ("rolling", "overlap", "migration"):
            rec = base / (case + ".json")
            subprocess.run(
                [str(base / "run"), "-scenario", case],
                cwd=go,
                check=True,
                env=dict(
                    os.environ,
                    SR_WORKERS=str(base),
                    SR_ENGINE=shutil.which("stateright-both"),
                    SR_RECORD=str(rec),
                ),
            )
            shutil.copyfile(rec, d / rec.name)


def extended(path):
    g, p = raft(path)
    data = json.loads(open(path).read())
    names = [n["name"] for n in data["request"]["nodes"]]
    for i in "123":
        name = "A" + i
        index = names.index(name)
        p["roles"][name] = "durable"
        g["atoms"][name] = "state"
        p["keys"][name] = "replica" + i
        for j, r in enumerate(data["rows"]):
            if index in r["truth"]:
                g["rows"][j]["truth"].append(name)
    p["sources"].append(
        "cluster.go · initial, node.contains. A1/A2/A3 say write A appears in that node's durable committed prefix, even when stopped."
    )
    return g, p
