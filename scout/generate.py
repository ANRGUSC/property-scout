"""Compile supported transition APIs into inspectable, bounded drivers."""

from pathlib import Path
import hashlib, json, re, subprocess, tempfile
from .engine import check_graph
from .finite import recognize
from .finite_driver import run_finite
from .adapters import auto_profile

TEMPLATES = Path(__file__).with_name("templates")
IDENT = r"[A-Za-z_]\w*"


def template(name, **values):
    s = (TEMPLATES / (name + ".in")).read_text()
    for k, v in values.items():
        s = s.replace("@" + k + "@", str(v))
    if re.search(r"@[A-Z]+@", s):
        raise ValueError("unresolved driver parameter")
    return s


def fields(code, name):
    m = re.search(r"\bpub\s+struct\s+" + name + r"\s*\{([^{}]*)}", code)
    if not m:
        return {}
    out = {}
    for field in m[1].split(","):
        if not field.strip():
            continue
        f = re.fullmatch(
            r"\s*pub\s+(\w+)\s*:\s*(bool|[ui](?:8|16|32|64)|Option<bool>)\s*", field
        )
        if not f:
            return {}
        out[f[1]] = f[2]
    return out


def discover(root):
    """Use declarations, not repository names. Never execute during discovery."""
    root = Path(root)
    skip = {"vendor", "target", "node_modules", "dist", "build", "__pycache__"}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if any(x.startswith(".") or x in skip for x in rel.parts):
            continue
        if f.is_symlink() or not f.is_file() or f.stat().st_size > 2000000:
            continue
        yield from recognize(f, rel)
        if f.name == "go.mod":
            mod = re.search(r"(?m)^module\s+([\w./-]+)\s*$", f.read_text())
            go = {
                x.name: x.read_text()
                for x in sorted(f.parent.glob("*.go"))
                if not x.name.endswith("_test.go") and not x.is_symlink()
            }
            required = [
                "Campaign",
                "Step",
                "Propose",
                "Ready",
                "HasReady",
                "Advance",
                "BasicStatus",
                "Tick",
            ]
            hits = {}
            for name in required:
                for file, src in go.items():
                    m = re.search(
                        r"(?m)^func\s+\(\w+ \*RawNode\)\s+" + name + r"\(", src
                    )
                    if m:
                        hits[name] = [file, 1 + src.count("\n", 0, m.start())]
            if mod and len(hits) == len(required) and (f.parent / "raftpb").is_dir():
                yield dict(
                    kind="rawnode",
                    path=str(rel),
                    module=mod[1],
                    methods=hits,
                    scenarios=["recovery"],
                )
        if f.suffix != ".rs":
            continue
        code = re.sub(r"//[^\n]*", "", f.read_text())

        def spec(m, kind, **kw):
            return dict(
                kind=kind, path=str(rel), line=1 + code.count("\n", 0, m.start()), **kw
            )

        state = fields(code, "State")
        network = re.search(r"pub\s+fn\s+on_frame\s*\(", code)
        if network and all(
            x in code
            for x in [
                "fn on_timer",
                "fn vote_frame",
                "fn prepare_frame",
                "fn decision_frame",
                "fn fresh",
                "enum Plan",
                "COORDINATOR",
            ]
        ):
            peers = [k for k in state if k not in ("started", "decision")]
            if (
                state.get("started") == "bool"
                and state.get("decision") == "Option<bool>"
                and 2 <= len(peers) <= 5
                and all(
                    state[k] == "Option<bool>"
                    and re.search(r"pub\s+const\s+" + k.upper() + r"\s*:\s*u8", code)
                    for k in peers
                )
            ):
                yield spec(
                    network,
                    "prepare-vote",
                    peers=peers,
                    fields=state,
                    scenarios=["reliable", "loss"],
                )
        for m in re.finditer(
            r"pub\s+fn\s+(" + IDENT + r")\s*\(([^()]*)\)\s*->\s*Option\s*<\s*(\w+)\s*>",
            code,
        ):
            params = [
                re.sub(r"\s+", "", x.split(":")[-1])
                for x in m[2].split(",")
                if x.strip()
            ]
            st = m[3]
            cols = fields(code, st)
            if (
                not cols
                or len(params) not in (2, 3)
                or params[-2] != st
                or (len(params) == 3 and params[0] != "bool")
            ):
                continue
            en = params[-1]
            if not re.fullmatch(IDENT, en):
                continue
            v = re.search(r"\bpub\s+enum\s+" + en + r"\s*\{([^{}]*)}", code)
            if not v:
                continue
            actions = [x.strip() for x in v[1].split(",") if x.strip()]
            if not actions or not all(re.fullmatch(IDENT, x) for x in actions):
                continue
            name = m[1]
            flag = m[2].split(":")[0].strip() if len(params) == 3 else None
            yield spec(
                m,
                "reducer",
                function=name,
                state=st,
                enum=en,
                actions=actions,
                fields=cols,
                flag=flag,
                scenarios=["off", "on"] if flag else ["default"],
            )


def rust_driver(spec, scenario):
    base = template("export.rs")
    if spec["kind"] == "prepare-vote":
        ps = spec["peers"]
        n = len(ps)
        return base + template(
            "network.rs",
            TOTAL=n + 1,
            COUNT=n,
            MASK=(1 << n) - 1,
            IDS=", ".join(k.upper() for k in ps),
            KEY=", ".join("s." + k for k in ps),
            VOTES=", ".join("c." + k for k in ps),
            PEERS="\n".join(
                f'bits.push(("reported_{k}",n.reported & {1<<(i-1)} != 0));'
                for i, k in enumerate(ps, 1)
            ),
            LOSS=str(scenario == "loss").lower(),
        )
    st = spec["state"]
    enum = spec["enum"]
    fields = list(spec["fields"])
    key = ",".join(f'format!("{{:?}}",s.{k})' for k in fields)
    labels = ",".join(f'format!("{k}={{:?}}",s.{k})' for k in fields)
    acts = ",".join(f'("{a}",{enum}::{a})' for a in spec["actions"])
    prefix = "" if not spec["flag"] else str(scenario == "on").lower() + ","
    return base + f"""
fn main() {{
    use pc::*;
    export({st}::default(),
        |s| vec![{key}].join("|"),
        |s| vec![{labels}],
        |s| [{acts}].into_iter().filter_map(|(name,a)|
            {spec['function']}({prefix}s,a).map(|t|(name.to_string(),t))).collect());
}}
"""


def command(cmd, cwd, timeout=120):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} failed\n" + p.stderr[-2400:])
    return p.stdout


def trie(raw):
    rows = []
    ids = {}
    facts = {}
    for line in raw.splitlines():
        seq = json.loads(line)
        path = ()
        if not seq or seq[0]["Action"]:
            raise ValueError("bad scenario root")
        for i, e in enumerate(seq):
            label = e["Action"]
            prev = path
            if i:
                path += (label,)
            if path in ids:
                if facts[path] != e["Facts"]:
                    raise ValueError("inconsistent observation on shared prefix")
                continue
            if i:
                rows[ids[prev]]["actions"].append(
                    dict(name=label, to=len(rows), truth=[])
                )
            ids[path] = len(rows)
            facts[path] = e["Facts"]
            rows.append(dict(truth=[k for k, v in e["Facts"].items() if v], actions=[]))
    return rows, list(facts[()])


def rust_rows(raw, spec, schema=None):
    rows = []
    states = []
    for line in raw.splitlines():
        tag, k, v = line.split("\t")
        if tag == "S" and int(k) == len(rows):
            states.append(v.split(",") if v else [])
            rows.append(dict(truth=states[-1], actions=[]))
        elif tag == "A":
            rows[-1]["actions"].append(dict(name=k, to=int(v), truth=[]))
        else:
            raise ValueError("invalid exporter output")
    names = sorted(set().union(*states))
    if spec["kind"] == "reducer":
        # Projection is independent of the key. Preserve the complete state in the exporter.
        names = [v for v in names if v.split("=")[1] not in ("false", "0", "None")]
        if schema is not None:
            names = list(schema)
        if not names:
            raise ValueError("no non-default state values observed")
        if len(names) > 42:
            raise ValueError("too many scalar predicates, narrow the model")
        for row in rows:
            row["truth"] = [v for v in row["truth"] if v in names]
    else:
        names = sorted(
            set(names)
            | {
                "conflictingReports",
                "unanimityViolation",
                "prematureDecision",
                "allReported",
                "abort",
                "commit",
                "participantCommit",
                "participantAbort",
                "decided",
                "noVote",
                "allYes",
                "allVoted",
            }
            | {"reported_" + k for k in spec["peers"]}
        )
    return rows, names


def project(rows, names, spec):
    steps = {a["name"].split()[0] for r in rows for a in r["actions"]}
    if spec["kind"] == "prepare-vote":
        steps.update(["prepare", "vote", "decision", "start", "lose"])
    if spec["kind"] in ("reducer", "finite"):
        steps.update(spec["actions"])
    for row in rows:
        for a in row["actions"]:
            # A no-cut control has no partition event.
            a["truth"] = (
                [] if a["name"] == "partition 0" else ["do " + a["name"].split()[0]]
            )
    g = check_graph(
        dict(
            format="scout/1",
            mode="Terminal",
            initial=[0],
            rows=rows,
            atoms=dict.fromkeys(names, "state")
            | dict.fromkeys(["do " + s for s in sorted(steps)], "step"),
        )
    )
    p = auto_profile(g)
    p["fair"] = []
    p["sources"] = [
        spec["path"] + " · " + spec["kind"],
        "Finite scenario. No assumed service. Terminal states repeat forever.",
    ]
    if spec["kind"] == "rawnode":
        p["sources"].append(
            "One proposal, a possible isolation, heal, three heartbeats and a restart. Atomic FIFO drain between steps."
        )
    if spec["kind"] == "prepare-vote":
        p["sources"].append(
            "One vote per peer. Single transaction, arbitrary delivery order. Loss mode can drop final decisions."
        )
    if spec["kind"] == "reducer":
        p["sources"].append(
            "All unit actions from Default. Complete scalar state. Numeric predicates are exact equalities."
        )
    if spec["kind"] == "finite":
        p["sources"].append(
            f"{spec['language']} finite machine. Initial state {spec['initial']}. "
            "All actions tried for each state. Requires a pure, deterministic transition."
        )
    for key in p["roles"]:
        if key in (
            "multipleLeaders",
            "unexpectedCommittedValue",
            "conflictingReports",
            "unanimityViolation",
            "prematureDecision",
        ):
            role = "hazard"
        elif key.startswith("committedA_") or key in ("anyCommittedA", "allCommittedA"):
            role = "durable"
        elif key in ("commit", "abort"):
            role = "peer"
        elif key in ("allYes", "allVoted", "majorityStoredA", "noVote"):
            role = "evidence"
        elif key.startswith(("allReported", "reported_", "allApplied", "outcome=")):
            role = "outcome"
        elif re.search(r"paid=|refund|approves", key, re.I):
            role = "effect"
        else:
            continue
        p["roles"][key] = role
    return g, p


def generate(root, spec, scenario, out, *, fault=False, schema=None):
    if scenario not in spec["scenarios"]:
        raise ValueError("unsupported scenario")
    src = (root / spec["path"]).resolve()
    if not src.is_relative_to(root.resolve()):
        raise ValueError("source escapes root")
    out.mkdir(parents=True, exist_ok=True)
    go = spec["kind"] == "rawnode"
    if fault and not go:
        raise ValueError("storage perturbation requires RawNode")
    if spec["kind"] == "finite":
        rows, names, meta = run_finite(src, spec, out, command)
        if schema is not None and set(names) != set(schema):
            raise ValueError("finite state schema drift")
        g, p = project(rows, names, spec)
        return g, p, meta
    code = (
        template("raft.go", MODULE=spec["module"], N=3, FAULT=str(fault).lower())
        if go
        else rust_driver(spec, scenario)
    )
    name = "driver.go" if go else "driver.rs"
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / name).write_text(code)
        if go:
            command(["gofmt", "-w", name], d)
            command(
                [
                    "go",
                    "build",
                    "-mod=readonly",
                    "-o",
                    str(d / "driver"),
                    str(d / name),
                ],
                src.parent,
                300,
            )
        else:
            (d / "source.rs").write_bytes(src.read_bytes())
            command(
                [
                    "rustc",
                    "--edition=2021",
                    "-C",
                    "overflow-checks=yes",
                    name,
                    "-o",
                    "driver",
                ],
                d,
            )
        raw = command(["./driver"], d, 30)
        if raw != command(["./driver"], d, 30):
            raise ValueError("non-repeatable driver output")
        (out / name).write_bytes((d / name).read_bytes())
    rows, names = trie(raw) if go else rust_rows(raw, spec, schema)
    g, p = project(rows, names, spec)
    (out / "snapshots.txt").write_text(raw)
    meta = dict(
        api=spec,
        scenario=scenario,
        storage_fault=fault,
        source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
        driver=name,
        driver_sha256=hashlib.sha256((out / name).read_bytes()).hexdigest(),
        repeatable=True,
    )
    return g, p, meta
