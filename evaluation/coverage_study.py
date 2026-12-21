"""Replay the prespecified occurrence study. See coverage-study.md."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from examples.lru_cache.build import write as write_cache
from scout.campaign import execute
from .coverage_controls import ADDITIONS, CONTROLS

ROOT = Path(__file__).resolve().parents[1]
CONTROLS_SHA256 = "76a984164004606f7f6c1ba020741104e4d0dba1b81dcc66b83c3f7c2d88bfb0"


def prepare(directory):
    """Prepare one manifest per model, preserving the original graph digests."""
    write_cache(directory / "cache")
    sources = {
        "queue": ROOT / "examples/requirements/campaign.json",
        "scheduler": ROOT / "evaluation/requirements/manifest.json",
        "cache": directory / "cache/campaign.json",
    }
    for family, path in sources.items():
        spec = json.loads(path.read_bytes())
        originals = {r["id"]: r for r in spec["requirements"]}
        for model in spec["models"]:
            name = model["id"]
            controls = [c for c in CONTROLS[family] if c[1] == name]
            if {c[2] for c in controls if c[0] == "original"} != originals.keys():
                raise ValueError(f"original requirement set changed for {name}")
            requirements = list(originals.values())
            for group, _, key, *_ in controls:
                if group != "original":
                    trigger, formula = ADDITIONS[family][key]
                    requirements.append(dict(id=key, trigger=trigger, formula=formula,
                                             statement=f"Study control {key}",
                                             reference="evaluation/coverage_controls.py"))
            folder = directory / "cases" / name
            folder.mkdir(parents=True)
            (folder / model["path"]).write_bytes((path.parent / model["path"]).read_bytes())
            target = folder / "campaign.json"
            target.write_text(json.dumps(dict(spec, models=[model], requirements=requirements)))
            yield family, target, controls


def measure(path, controls, backend, mismatches):
    """Compare paths, not just aggregate labels, when two engines are selected."""
    model = controls[0][1]
    base = execute(path, [model], backend=backend)
    augmented = execute(path, [model], backend=backend, coverage=True)
    baseline = {c["requirement"]: c for c in base["cells"]}
    augmented_cells = {c["requirement"]: c for c in augmented["cells"]}
    if baseline.keys() != augmented_cells.keys() or set(baseline) != {c[2] for c in controls}:
        raise ValueError(f"missing or extra result for {model}")
    rows = []
    for group, _, key, primary, hit, probes in controls:
        a, b = baseline[key], augmented_cells[key]
        for field in ("graph_sha256", "requirement_sha256", "status", "exposure", "adequacy"):
            if a[field] != b[field]:
                mismatches.append([backend, model, key, field, a[field], b[field]])
        coverage = b["coverage"]
        status = coverage["status"]
        leaves = [[p["path"], p["atom"], p["replacement"], p["status"]]
                  for p in coverage["probes"]]
        codes = {"sensitive": "S", "vacuous": "V", "inconclusive": "I"}
        outcomes = "".join(codes[p[-1]] for p in leaves) or "-"
        expected = (primary, hit, probes, "not-applicable" if probes == "-" else
                    "vacuous" if "V" in probes else "sensitive")
        observed = (a["status"], "-" if a["exposure"] is None else "H" if a["exposure"] else "M",
                    outcomes, status)
        if observed != expected:
            mismatches.append([backend, model, key, "prediction", expected, observed])

        def reasons(ledger):
            return sorted(r["reason"] for r in ledger["review_queue"] if r["requirement"] == key)

        prior, after = reasons(base), reasons(augmented)
        baseline_reasons = (["replay-counterexample"] if primary == "Violated" else
                            ["unexercised"] if hit == "M" else [])
        if prior != baseline_reasons:
            mismatches.append([backend, model, key, "baseline", baseline_reasons, prior])
        expected_reasons = prior + (["coverage-vacuous"] if status == "vacuous" else [])
        if sorted(expected_reasons) != after:
            mismatches.append([backend, model, key, "queue", expected_reasons, after])
        rows.append(dict(group=group, model=model, requirement=key, status=a["status"],
                         trigger_hits=a["exposure"], coverage=status, outcomes=outcomes,
                         probes=leaves, baseline=prior, augmented=after))
    return rows, augmented["engines"], augmented["cells"][0]["graph_sha256"]


def totals(rows):
    eligible = [r for r in rows if r["coverage"] != "not-applicable"]
    return dict(cells=len(rows), eligible=len(eligible),
                trigger_missed=sum(r["trigger_hits"] == 0 for r in eligible),
                flagged=sum(r["coverage"] == "vacuous" for r in eligible),
                new_review=sum(bool(r["augmented"]) and not r["baseline"] for r in rows),
                probes=dict(Counter(p[-1] for r in rows for p in r["probes"])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true",
                        help="also run both native checkers on the same inputs")
    args = parser.parse_args()
    frozen = Path(__file__).with_name("coverage_controls.py").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(frozen).hexdigest() != CONTROLS_SHA256:
        raise ValueError("frozen study controls changed")
    rows, mismatches, engines, graphs = [], [], {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for family, path, controls in prepare(Path(tmp)):
            first = None
            for backend in (["portable", "native"] if args.native else ["portable"]):
                batch, hashes, graph = measure(path, controls, backend, mismatches)
                engines.setdefault(backend, {}).update(hashes)
                if first is None:
                    first = batch
                    graphs[controls[0][1]] = graph
                    rows.extend(dict(family=family, **r) for r in batch)
                else:
                    if graph != graphs[controls[0][1]]:
                        mismatches.append(["graph", family, controls[0][1]])
                    for left, right in zip(first, batch, strict=True):
                        if left != right:
                            mismatches.append(["engines", left, right])
    if len(rows) != sum(map(len, CONTROLS.values())):
        raise ValueError("incomplete cohort")
    groups = {g: totals([r for r in rows if r["group"] == g])
              for g in ("original", "planted", "scoped")}
    print(json.dumps(dict(controls_sha256=CONTROLS_SHA256, totals=totals(rows),
                          groups=groups, mismatches=mismatches,
                          engines=engines, graphs=graphs, rows=rows), indent=2))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
