"""Reuse pinned frontend fault harnesses against compatible trusted source."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .engine import check_graph, frontend
from .generate import discover


def command(args, cwd, env):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True, timeout=300)


def prepare_vote(raw):
    labels, edges = [], []
    for line in raw.splitlines():
        kind, key, value = line.split("\t")
        if kind == "S" and int(key) == len(labels):
            labels.append(value.split(",") if value else [])
            edges.append([])
        elif kind == "A" and edges and key:
            edges[-1].append(dict(name=key, to=int(value), truth=["do " + key.split()[0]]))
        else:
            raise ValueError("invalid prepare/vote row")
    facts = sorted({x for row in labels for x in row} | {"hazard"})
    actions = sorted({x for row in edges for edge in row for x in edge["truth"]})
    return check_graph(dict(format="scout/1", mode="Terminal", initial=[0],
                            atoms=dict.fromkeys(facts, "state") | dict.fromkeys(actions, "step"),
                            rows=[dict(truth=f, actions=e) for f, e in zip(labels, edges)]))


def generate(root, output):
    root = root.resolve()
    specs = list(discover(root))
    if len(specs) != 1:
        raise ValueError("select exactly one supported transition interface")
    spec = specs[0]
    src = (root / spec["path"]).resolve()
    if not src.is_relative_to(root):
        raise ValueError("source escapes root")
    home = frontend().resolve()
    env = os.environ.copy()
    # Build isolated copies; do not modify either checkout.
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        if spec["kind"] == "prepare-vote" and set(spec["peers"]) == {"p", "q", "r"}:
            shutil.copytree(home / "examples/prepare-vote", d / "driver",
                            ignore=shutil.ignore_patterns("target", "__pycache__"))
            env["ESP_2PC"] = str(src)
            env["CARGO_TARGET_DIR"] = str(d / "target")
            work = d / "driver"
            command(["cargo", "build", "--locked"], work, env)
            exe = [str(d / "target/debug/prepare-vote")]
            parse = prepare_vote
        elif spec["kind"] == "rawnode" and spec["module"] == "go.etcd.io/raft/v3":
            shutil.copytree(home / "go", d / "driver")
            work = d / "driver"
            # Do not let a caller's -modfile redirect the isolated build.
            env.pop("GOFLAGS", None)
            command(["go", "mod", "edit", "-replace=go.etcd.io/raft/v3=" + str(src.parent)], work, env)
            template = Path(__file__).parent / "templates/raftfaults.go.in"
            (work / "scout_export").mkdir()
            (work / "scout_export/main.go").write_bytes(template.read_bytes())
            command(["go", "build", "-mod=mod", "-o", str(d / "export"), "./scout_export"], work, env)
            exe = [str(d / "export")]
            parse = lambda raw: check_graph(json.loads(raw))
        else:
            raise ValueError("rich driver requires matching p/q/r or raft/v3 interface")
        raw = command(exe, work, env)
        if raw != command(exe, work, env):
            raise ValueError("non-repeatable rich driver")
        g = parse(raw)
        if len(g["rows"]) > 10000:
            raise ValueError("state cap exceeded")
        output.parent.mkdir(parents=True, exist_ok=True)
        revision = command(["git", "rev-parse", "HEAD"], home, env).strip()
        try:
            source_revision = command(["git", "rev-parse", "HEAD"], src.parent, env).strip()
            dirty = bool(command(["git", "status", "--porcelain"], src.parent, env).strip())
        except subprocess.CalledProcessError:
            source_revision, dirty = None, None
        metadata = dict(api=spec, frontend_revision=revision, source_revision=source_revision,
                        source_dirty=dirty,
                        source=str(src), source_file_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                        repeatable=True, graph_states=len(g["rows"]))
    return g, metadata
