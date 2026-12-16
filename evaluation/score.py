"""Run frozen independent checks against local source changes."""

from pathlib import Path
import subprocess, os, sys, shutil, tempfile, json, concurrent.futures
from cases import CASES
from scout.__main__ import read, write
from scout.generate import generate
from scout.workflow import regression
from scout.compare import compare

base = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
study = Path(sys.argv[2]).resolve()
out = Path(sys.argv[3]).resolve()
out.mkdir(exist_ok=True, parents=True)


def case(entry):
    group, desc = entry
    name, src, scene, _ = CASES[group]
    label = desc[0]
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        repo = work / name
        shutil.copytree(
            root / name,
            repo,
            ignore=shutil.ignore_patterns(".git", "target", "node_modules"),
        )
        if label != "clean":
            f = repo / (desc[3] if len(desc) > 3 else src)
            code = f.read_text()
            assert code.count(desc[1]) == 1, desc
            f.write_text(code.replace(desc[1], desc[2]))
        rec = {}
        for arm in sys.argv[4:]:
            try:
                if arm == "auto":
                    ref = study / name / scene
                    b = read(ref / "report.json.gz")
                    g, _, _ = generate(
                        repo,
                        read(ref / "driver.json")["api"],
                        scene,
                        work / "out",
                        schema=[k for k, v in b["atoms"].items() if v == "state"],
                    )
                    d = regression(g, b)
                    index = {c["id"]: c for c in b["cards"]}
                    rec[arm] = [
                        dict(
                            name=index[k]["formula"], verdict=d["queries"][k]["verdict"]
                        )
                        for k in b["shortlist"]
                    ]
                    rec["all_changes"] = len(d["regressions"])
                    rec["equivalent_view"] = compare(read(ref / "graph.json.gz"), g)[
                        "equivalent"
                    ]
                else:
                    wd = base / "arms" / (arm + str(group))
                    r = subprocess.run(
                        [sys.executable, "run.py", str(repo)],
                        cwd=wd,
                        text=True,
                        capture_output=True,
                        timeout=65,
                    )
                    if r.returncode:
                        raise RuntimeError(r.stderr[-1100:])
                    answers = json.loads(r.stdout)
                    assert 0 < len(answers) <= 10
                    rec[arm] = answers
            except Exception as e:
                rec[arm] = dict(error=str(e)[-1100:])
        print(
            name,
            label,
            {
                k: (
                    sum(x["verdict"] == "Violated" for x in v)
                    if isinstance(v, list)
                    else v
                )
                for k, v in rec.items()
            },
            flush=True,
        )
        write(out / (str(group) + "-" + label + ".json"), rec)


jobs = [(g, c) for g, x in CASES.items() for c in [("clean",)] + x[-1]]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(case, jobs))
