"""Transfer experiment on the two existing Stateright-TL mutation suites.
Export snapshots from temporary copies. Only the original output is the oracle."""

from pathlib import Path
import tempfile, subprocess, json, os, sys, argparse
from collections import Counter
from evaluate import ROOT, save, read, KS, prob, PINS
from scout.adapters import fingerprint, auto_profile
from scout.miner import analysis, requery
from scout.contrast import rank


def export(repos, suite):
    deps = repos / "stateright-frontends/engine/target/release/deps"
    src = (repos / ("stateright-tl/examples/" + suite + ".rs")).read_text()
    # Add serialization only. No mutation, scheduler or transition is edited.
    if suite == "mutations":
        src = src.replace("#[derive(", "#[derive(serde::Serialize, ")
    mark = "if mode == Mode::Terminal {"
    where = src.index(mark)
    src = src[:where] + """
    if mode == Mode::Terminal {
        let mut actions=vec![];
        for idx in 0..g.states().len() {
           actions.push(g.edges(idx).iter().filter_map(|e|
               e.action.as_ref().map(|a| (format!("{:?}",a),e.to))).collect::<Vec<_>>());
        }
        println!("{}",json!({"states":g.states(),"initial":g.initial(),"actions":actions}));
    }
    """ + src[where:]
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "probes.rs"
        f.write_text(src)
        cmd = [
            "rustc",
            "--edition",
            "2021",
            str(f),
            "-o",
            td + "/run",
            "-L",
            "dependency=" + str(deps),
        ]
        for dep in ("stateright", "serde", "serde_json"):
            libs = sorted(
                deps.glob("lib" + dep + "-*.rlib"), key=lambda p: -p.stat().st_mtime
            )
            cmd.extend(["--extern", dep + "=" + str(libs[0])])
        subprocess.run(cmd, check=True)
        data = subprocess.check_output([td + "/run"], text=True).splitlines()
    pairs = {}
    for i in range(0, len(data), 2):
        raw = json.loads(data[i])
        author = json.loads(data[i + 1])
        name = author[0]["name"]
        assert all(x["name"] == name for x in author)
        pairs[name] = (raw, [x["detected"] for x in author])
    return pairs


def observe(raw, ref, group):
    """Only fields and labels. No stock safe/done functions or authored formulas."""
    atoms = {}
    features = {}
    if group == "commit":
        for key in sorted(ref["states"][0]):
            # The schema uses 2-bit participant sets. Expose components and a full set.
            for mask in (1, 2, 3):
                features[key + str(mask)] = lambda s, k=key, m=mask: s[k] & m == m
    else:
        for phase in sorted({s["phase"] for s in ref["states"]}):
            features[phase] = lambda s, p=phase: s["phase"] == p
        for k in ("wrong", "lost"):
            features[k] = lambda s, k=k: s[k]
        for v in sorted({s["effects"] for s in ref["states"]}):
            features["effects" + str(v)] = lambda s, v=v: s["effects"] == v
    acts = sorted({a for row in ref["actions"] for a, _ in row})
    atoms = dict.fromkeys(features, "state") | dict.fromkeys(
        ("do " + a for a in acts), "step"
    )
    rows = []
    for s, row in zip(raw["states"], raw["actions"], strict=True):
        rows.append(
            dict(
                truth=[k for k, test in features.items() if test(s)],
                actions=[
                    dict(name=a, to=t, truth=["do " + a] if a in acts else [])
                    for a, t in row
                ],
            )
        )
    return dict(
        format="scout/1",
        initial=raw["initial"],
        rows=rows,
        atoms=atoms,
        mode="Terminal",
    )


def main(out, repos, frozen=False):
    if frozen:
        pairs = read(ROOT / "results/native-raw.json.gz")
    else:
        if (
            subprocess.check_output(
                ["git", "-C", str(repos / "stateright-tl"), "rev-parse", "HEAD"],
                text=True,
            ).strip()
            != PINS["stateright-tl"]
        ):
            raise ValueError("wrong stateright-tl revision")
        pairs = export(repos, "mutations") | export(repos, "commit")
    save(out / "native-raw.json.gz", pairs)
    clean = {}
    frozen_orders = {}
    data = {}
    for group in ("delivery", "decision", "election", "commit"):
        raw = pairs[group + "-Clean"][0]
        g = observe(raw, raw, group)
        # No hand-assigned domain roles or fairness. Terminal completion.
        r = analysis(g, auto_profile(g), budget=3500)
        order, counts = rank(g, r, slots=30)
        ids = [x["id"] for x in order]
        k = fingerprint(ids)
        frozen_orders[group] = dict(ids=ids, digest=k, graph=r["graph"], edits=counts)
        save(out / "native" / (group + ".json.gz"), r)
        clean[group] = (raw, r, ids)
        print(group, len(g["rows"]), r["checked"], r["counts"], len(ids), flush=True)
    save(out / "native-freeze.json", frozen_orders)
    for name, (raw, oracle) in pairs.items():
        if name.endswith("-Clean"):
            assert not any(oracle)
            continue
        group = name.split("-")[0]
        ref, r, ids = clean[group]
        alt = observe(raw, ref, group)
        answers = requery(alt, r)
        hit = {x for x, v in answers.items() if v["verdict"] == "Violated"}
        i = next((i for i, c in enumerate(ids, 1) if c in hit), None)
        data[name] = dict(
            original=oracle,
            first=i,
            first_id=ids[i - 1] if i else None,
            trace=answers[ids[i - 1]]["trace"] if i else None,
            any_passed_hit=len(hit),
            passed=len(answers),
            random={k: prob(len(answers), len(hit), k) for k in KS},
            inconclusive=sum(v["verdict"] == "Inconclusive" for v in answers.values()),
        )

    def stats(names):
        return dict(
            n=len(names),
            top={k: sum((data[n]["first"] or 1000) <= k for n in names) for k in KS},
            random={k: round(sum(data[n]["random"][k] for n in names), 3) for k in KS},
            all_pass=sum(bool(data[n]["any_passed_hit"]) for n in names),
        )

    summary = {
        tag: stats([n for n, x in data.items() if pred(n, x)])
        for tag, pred in {
            "all": lambda n, x: True,
            "reference": lambda n, x: any(x["original"][:2]),
            "silent": lambda n, x: not any(x["original"][:2]),
            "spin": lambda n, x: n.endswith("Spin"),
            "flip": lambda n, x: n.endswith("Flip"),
            "suppress": lambda n, x: n.endswith("Suppress"),
            "control": lambda n, x: not n.startswith("commit-"),
        }.items()
    }
    save(out / "native.json", dict(summary=summary, results=data))
    print(summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", type=Path, default=ROOT.parent)
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--frozen", action="store_true")
    args = ap.parse_args()
    main(args.out, args.repos.resolve(), args.frozen)
