"""End-to-end experiments. Discovery occurs before any changed run."""

import json
import os
import subprocess
import sys


from .generate import generate, discover
from .inventory import scan
from .finite_driver import replay_program
from .engine import frontend
from .miner import analysis, requery
from .contrast import rank
from .relations import infer, verify
from .adapters import fingerprint
from .patterns import G, I, X, N, render
from .viewer import make_model, write_html


def effects(g):
    """Learn action/postcondition relationships that actually change a fact."""
    rows = g["rows"]
    for action, kind in g["atoms"].items():
        if kind != "step":
            continue
        edges = [
            (set(r["truth"]), set(rows[a["to"]]["truth"]))
            for r in rows
            for a in r["actions"]
            if action in a["truth"]
        ]
        if not edges:
            continue
        for x, k in g["atoms"].items():
            if k != "state":
                continue
            after = {x in t for _, t in edges}
            changed = sum((x in s) != (x in t) for s, t in edges)
            if len(after) != 1 or not changed:
                continue
            formula = G(I(action, X(x if True in after else N(x))))
            yield dict(
                id=fingerprint(formula)[:14],
                kind="postcondition",
                ast=formula,
                formula=render(formula),
                args=[action, x],
                exposure=action,
                support=len(edges),
                changes=changed,
            )


def measurements(g, p):
    states = g["rows"]
    steps = [a for r in states for a in r["actions"]]
    for name, kind in g["atoms"].items():
        obs = states if kind == "state" else steps
        hits = sum(name in o["truth"] for o in obs)
        yield dict(
            name=name,
            kind=kind,
            role=p["roles"][name],
            hits=hits,
            total=len(obs),
            changed=(
                sum(
                    (name in r["truth"]) != (name in states[a["to"]]["truth"])
                    for r in states
                    for a in r["actions"]
                )
                if kind == "state"
                else None
            ),
        )


def review(g, p, budget, top):
    r = analysis(g, p, budget)
    r["observations"] = list(measurements(g, p))
    r["contrast"], r["edit_counts"] = rank(g, r, max(30, top))
    r["relations"] = infer(g) + list(effects(g))
    r["relation_checks"] = verify(g, r["relations"])
    # Dedicate review slots to safety risks, persistent data and completion.
    # Keep the first exercised progress question for each end-to-end effect.
    wanted = []
    for c in r["cards"]:
        if c["status"] != "eligible":
            continue
        q = c["query"]
        family = q["family"]
        xs = q["args"]
        if q["scope"] != "global":
            continue
        if (
            family == "absence"
            and p["roles"][xs[0]] == "hazard"
            or family == "stability"
            and p["roles"][xs[0]] == "durable"
            or family == "response"
            and p["roles"][xs[0]] == "start"
            and xs[1].startswith("all")
        ):
            wanted.append(c["id"])
    ids = list(
        dict.fromkeys(
            wanted[: max(1, top - 2)]
            + [z["id"] for z in r["contrast"]]
            + [c["id"] for c in r["cards"] if c["rank"]]
        )
    )
    index = {c["id"]: c for c in r["cards"]}

    def relevant(k):
        c = index[k]
        xs = c["query"]["args"]
        if not any(g["atoms"][x] == "state" for x in xs):
            return False
        if len(xs) > 1 and len({x.split("=")[0] for x in xs}) == 1:
            return False
        if c["query"]["family"] == "response" and xs[-1].startswith("all"):
            return not any(
                index[j]["query"]["family"] == "response"
                and index[j]["query"]["args"][-1] == xs[-1]
                for j in chosen
            )
        return True

    chosen = []
    for k in ids:
        if relevant(k):
            chosen.append(k)
        if len(chosen) == top:
            break
    r["shortlist"] = chosen
    r["ranking"] = "safety and completion plus contrast"
    return r


def regression(g, baseline):
    q = requery(g, baseline)
    rel = verify(g, baseline["relations"])
    lost = []
    for c in baseline["cards"]:
        id = c["id"]
        if (
            id in q
            and q[id]["verdict"] == "Violated"
            and c["status"] in ("eligible", "low priority")
        ):
            lost.append(
                dict(
                    id=id,
                    formula=c["formula"],
                    kind="temporal",
                    shortlisted=id in baseline["shortlist"],
                    trace=q[id]["trace"],
                )
            )
    for c in baseline["relations"]:
        id = c["id"]
        b = baseline["relation_checks"][id]
        if (
            b["verdict"] == "Verified"
            and b["cover"] == "Violated"
            and rel[id]["verdict"] == "Violated"
        ):
            lost.append(
                dict(
                    id=id,
                    formula=c["formula"],
                    kind=c["kind"],
                    shortlisted=False,
                    trace=rel[id]["trace"],
                )
            )
    lost.sort(
        key=lambda z: (
            not z["shortlisted"],
            z["kind"] != "postcondition",
            len(z["trace"]["prefix"]),
            z["id"],
        )
    )
    return dict(
        queries=q,
        relations=rel,
        regressions=lost,
        exposure_lost=[
            k
            for k, v in q.items()
            if v["activation"] == "Verified"
            and any(c["id"] == k and c["witness"] for c in baseline["cards"])
        ],
        inconclusive=[
            k
            for k, v in (q | rel).items()
            if "Inconclusive" in (v["verdict"], v.get("activation"), v.get("cover"))
        ],
    )


def trace(t):
    def fmt(h):
        return h["action"] or "terminal stutter"

    return " → ".join(
        [fmt(x) for x in t["prefix"]]
        + ["repeat (" + " → ".join(fmt(x) for x in t["cycle"]) + ")"]
    )


def describe(g, p, r, meta, out, diff=None):
    idx = {c["id"]: c for c in r["cards"]}
    lines = [
        f"## {out.name}",
        "",
        f"`{meta['api']['path']}` · {len(g['rows'])} reachable snapshots · {sum(len(row['actions']) for row in g['rows'])} transitions.",
        "",
        *p["sources"][1:],
        "",
    ]
    if diff is not None:
        ls = diff["regressions"]
        lines += [
            f"**{len(ls)} changed checks**, including {sum(c['shortlisted'] for c in ls)} on the frozen shortlist. {len(diff['inconclusive'])} inconclusive. {len(diff['exposure_lost'])} lost exercise.",
            "",
            "Changes to assumptions or the environment can explain differences. Check the scenario before diagnosing an implementation fault.",
            "",
        ]
        for c in ls[:5]:
            lines.extend(
                [f"- **{c['kind']}** `{c['formula']}`  ", f"  {trace(c['trace'])}"]
            )
        lines += [
            "",
            f"[Replay]({out.name}/review.html) · [Changed graph]({out.name}/graph.json.gz) · [Full comparison]({out.name}/comparison.json.gz)",
            "",
        ]
    else:
        lines.extend(
            [
                f"Checked {r['checked']} temporal candidates. {r['counts'].get('eligible',0)} passed the role filters. {r['counts'].get('inconclusive',0)} inconclusive.",
                "",
                "### Review first",
                "",
                "Inspect these hypotheses against the intended requirements. They hold on the selected schedules.",
                "",
            ]
        )
        for i, k in enumerate(r["shortlist"], 1):
            lines.append(f"{i}. `{idx[k]['formula']}`")
        lines += ["", "### Behavioral evidence", ""]
        for c in [c for c in r["relations"] if c["kind"] == "postcondition"][:8]:
            lines.append(
                f"- `{c['formula']}` changed the observed fact on {c['changes']} of {c['support']} matching edges."
            )
        challenges = [
            c for c in r["cards"] if c["status"] == "challenge" and c["counter"]
        ]
        lines += [
            "",
            "### Refuted hypotheses",
            "",
            "A failing conjecture can be a wrong requirement. Each trace ends in a repeating cycle.",
            "",
        ]
        for c in challenges[:3]:
            lines.extend([f"- `{c['formula']}`  ", "  " + trace(c["counter"])])
        lines += [
            "",
            f"[Replay]({out.name}/review.html) · [Observation counts]({out.name}/observations.json) · [Driver]({out.name}/{meta['driver']})",
            "",
        ]
    return lines


def workflow(args, write, read, emit):
    root = args.input.resolve()
    if not root.is_dir():
        raise ValueError("expected a repository directory")
    out = args.output.resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("use an empty output directory")
    specs = list(discover(root))
    if getattr(args, "initial_state", None) is not None:
        if len(specs) != 1 or args.initial_state not in specs[0].get("states", []):
            raise ValueError("--initial-state needs one finite machine and a declared state")
        specs[0]["initial"] = args.initial_state
    inventory = scan(root)
    out.mkdir(exist_ok=True, parents=True)
    write(out / "inventory.json", inventory)
    write(out / "plan.json", specs)
    if not specs:
        (out / "README.md").write_text(
            "# No supported transition interface\n\nNo code executed. No checks ran. Use inventory.json and the manual harness workflow in docs/discovery.md.\n"
        )
        raise ValueError(f"No supported transition interface. See {out}/inventory.json")
    if args.plan:
        print(json.dumps(specs, indent=2))
        return
    if len(specs) != 1:
        raise ValueError(
            "multiple interfaces found, select a narrower source directory using plan.json"
        )
    spec = specs[0]
    if args.top < 1 or args.budget < 1:
        raise ValueError("require positive limits")
    if args.storage_fault and spec["kind"] != "rawnode":
        raise ValueError("--storage-fault requires RawNode")
    if args.baseline and args.storage_fault:
        raise ValueError("use one comparison at a time")
    summary = []
    html = {}
    lines = [
        "# Property Scout · " + root.name,
        "",
        "Revision `"
        + str(inventory["revision"] or "unversioned")
        + "`. The driver ran twice with identical output. Conclusions are conditional on the generated finite environment.",
        "",
    ]
    if args.storage_fault:
        lines += [
            "**Injected storage fault** rewrites A to X on one restart. This deliberately violates the storage contract.",
            "",
        ]
    previous = None
    for scene in spec["scenarios"] + (["storage-fault"] if args.storage_fault else []):
        path = out / scene
        prior = None
        if args.baseline and scene == "loss":
            continue  # stress is relative to the reliable run
        if args.baseline:
            base = args.baseline / scene
            old = read(base / "driver.json")
            if {
                k: v
                for k, v in old["api"].items()
                if k not in ("path", "line", "methods")
            } != {
                k: v for k, v in spec.items() if k not in ("path", "line", "methods")
            } or old[
                "scenario"
            ] != scene:
                raise ValueError("scenario drift")
            prior = read(base / "report.json.gz")
            oldg = read(base / "graph.json.gz")
            if prior["graph"] != fingerprint(oldg):
                raise ValueError("baseline graph mismatch")
        elif scene in ("loss", "storage-fault"):
            prior, oldg, base = previous
        schema = (
            [k for k, v in prior["atoms"].items() if v == "state"] if prior else None
        )
        g, p, meta = generate(
            root,
            spec,
            "recovery" if scene == "storage-fault" else scene,
            path,
            fault=scene == "storage-fault",
            schema=schema,
        )
        write(path / "driver.json", meta)
        write(path / "graph.json.gz", g)
        write(path / "observations.json", list(measurements(g, p)))
        diff = None
        if prior:
            r = prior
            diff = regression(g, prior)
            write(path / "comparison.json.gz", diff)
            # Include actual failures even when outside the frozen shortlist.
            missing = [
                c["id"]
                for c in diff["regressions"]
                if c["kind"] == "temporal" and not c["shortlisted"]
            ][:4]
            view = dict(r, shortlist=r["shortlist"] + missing)
            m = make_model(
                view, oldg, scene + " · frozen baseline", [(scene, g, diff["queries"])]
            )
            for card in m["cards"]:
                if card["id"] in missing:
                    card["rank"] = None
            m["sources"] = [
                f"Baseline verdicts and ranks. The {scene} comparison has {len(g['rows'])} states. Δ marks failed baseline properties."
            ] + p["sources"]
            html[scene] = m
        else:
            r = review(g, p, args.budget, args.top)
            write(path / "report.json.gz", r)
            (path / "properties.py").write_text(emit(r, r["shortlist"]))
            previous = r, g, path
            html[scene] = make_model(r, g, scene)
        if spec["kind"] == "finite":
            replay = path / "replay.py"
            replay.write_text(replay_program(g, spec, r, diff, emit))
            check = subprocess.run(
                [sys.executable, "-I", str(replay)], text=True, capture_output=True,
                env=dict(os.environ, SR_HOME=str(frontend().resolve())),
            )
            if check.returncode:
                raise RuntimeError("Stateright Frontends replay failed: " + check.stderr[-1800:])
            evidence = json.loads(check.stdout)
            # In Terminal mode the checker adds one synthetic edge per dead end.
            # Those steps carry no user action. Scout reports real transitions.
            real = sum(len(row["actions"]) for row in g["rows"])
            terminal = sum(not row["actions"] for row in g["rows"])
            if (evidence["states"], evidence["edges"]) != (len(g["rows"]), real + terminal):
                raise ValueError(f"expected {len(g['rows'])} states and {real}+{terminal} "
                                 f"edges, frontend returned {evidence}")
            evidence.update(real_edges=real, terminal_stutters=terminal)
            write(path / "frontend.json", evidence)
        write_html(path / "review.html", dict(models={"model": html[scene]}))
        lines += describe(g, p, r, meta, path, diff)
        rec = dict(
            scenario=scene,
            states=len(g["rows"]),
            edges=sum(len(a["actions"]) for a in g["rows"]),
            atoms=len(g["atoms"]),
            graph=fingerprint(g),
        )
        if prior:
            rec.update(
                changed=len(diff["regressions"]),
                top_hits=sum(c["shortlisted"] for c in diff["regressions"]),
                inconclusive=len(diff["inconclusive"]),
            )
        else:
            rec.update(
                checked=r["checked"],
                jobs=r["jobs"],
                shortlist=len(r["shortlist"]),
                relations=len(r["relations"]),
                inconclusive=r["counts"].get("inconclusive", 0),
            )
        if spec["kind"] == "finite":
            rec.update(language=spec["language"], sdk_temporal=evidence["temporal"],
                       sdk_reachability=evidence["reachability"])
            lines += [f"[Frontend replay]({scene}/replay.py) · [SDK results]({scene}/frontend.json)", ""]
        summary.append(rec)
        print(scene, rec, flush=True)
    write_html(out / "review.html", dict(models=html))
    write(out / "summary.json", summary)
    (out / "README.md").write_text("\n".join(lines) + "\n")
    print(out / "README.md")
    if any(s["inconclusive"] for s in summary):
        raise SystemExit(3)
    if args.fail_on_change and any(s.get("changed") for s in summary):
        raise SystemExit(1)
