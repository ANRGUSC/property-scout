"""Six language clients, fresh recordings, no provided safety or goal atom."""

from pathlib import Path
from collections import Counter
import tempfile, sys, subprocess, re, os, json
from evaluate import save, ROOT, LABS
from scout.adapters import from_record, fingerprint, auto_profile
from scout.engine import frontend
from scout.miner import analysis, requery
from scout.contrast import rank


def collect(front, lang, cmd, lesson, target):
    def run(flag):
        path = target / (lang + lesson + flag + ".json")
        subprocess.run(
            [*cmd, lesson, "both", flag],
            env=dict(os.environ, SR_RECORD=str(path)),
            cwd=front,
            stdout=subprocess.DEVNULL,
            check=True,
            timeout=60,
        )
        return json.loads(path.read_text())

    a = run("0")
    labels = sorted({e["name"] for r in a["rows"] for e in r["actions"]})
    rules = {"do " + x: re.escape(x) for x in labels}
    rules["work"] = r"\+.*"
    g = from_record(a, {}, rules)
    # Keep the generator's default typed guesses, with no case-specific hints.
    r = analysis(g, auto_profile(g), budget=1500)
    order, _ = rank(g, r)
    ids = [c["id"] for c in order]
    b = run("1")
    h = from_record(b, {}, rules)
    v = requery(h, r)
    hits = [i for i, k in enumerate(ids, 1) if v[k]["verdict"] == "Violated"]
    return dict(
        model=lesson,
        clean=fingerprint(g),
        fault=fingerprint(h),
        card_order=fingerprint(ids),
        checked=r["checked"],
        jobs=r["jobs"],
        pass_count=len(v),
        first=min(hits, default=None),
        detected=sum(x["verdict"] == "Violated" for x in v.values()),
        unresolved=sum(x["verdict"] == "Inconclusive" for x in v.values()),
    )


def main(out):
    front = frontend()
    sys.path.insert(0, str(front / "tests"))
    from labs import PROGRAMS

    data = {}
    with tempfile.TemporaryDirectory() as td:
        for lang, cmd in PROGRAMS.items():
            data[lang] = [collect(front, lang, cmd, m, Path(td)) for m in LABS]
            print(lang, [r["first"] for r in data[lang]], flush=True)
    save(out / "portable.json", data)
    assert all(
        x == data["python"] for x in data.values()
    ), "cross-language disagreement"


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results")
