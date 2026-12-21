"""Repeat the fixed CPU comparison in alternating order and audit all results."""

import argparse
from pathlib import Path
from statistics import median

from scout import campaign
from . import report, trials


def aggregate(runs):
    if len(runs) != 3:
        raise ValueError("three complete rounds required")
    result = {}
    for key in ("equal_cpu", "equal_cpu_with_review"):
        result[key] = {}
        for name in ("coverage_gain", "duplicate_reduction"):
            values = [r[key]["effect"][name] for r in runs]
            result[key][name] = dict(median=median(values), minimum=min(values), maximum=max(values))
    return result


def run(data, root):
    root.mkdir(parents=True, exist_ok=False)
    versions = {kind: campaign.engine_identity(kind) for kind in ("ltl", "recover")}
    versions["portable"] = campaign.portable_identity()
    files = sorted((trials.ROOT / "scout").glob("*.py")) + sorted(trials.HERE.glob("*.py"))
    code = {str(path.relative_to(trials.ROOT)): trials.digest(path) for path in files}
    reports = []
    for number, arms in enumerate((("project", "batch"), ("batch", "project"), report.ARMS), 1):
        out = root / str(number)
        trials.execute(data, out, arms=arms)
        result = report.summarize(data, out, selected=arms)
        result["execution_order"] = list(arms)
        trials.save(out / "report.json", result)
        reports.append(result)
        print(number, result["equal_cpu"], flush=True)
    if (campaign.portable_identity() != versions["portable"]
            or any(campaign.engine_identity(k) != versions[k] for k in ("ltl", "recover"))
            or any(trials.digest(trials.ROOT / k) != v for k, v in code.items())):
        raise ValueError("changed code during study")
    trials.save(root / "results.json", dict(rounds=reports, engines=versions, sources=code,
                                             matched_cpu=aggregate(reports)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.data.resolve(), args.output.resolve())
