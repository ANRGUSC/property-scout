"""Document-only replay for the frozen detailed sample. No subject code or patches."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile

from .corpus import ROOT, load, read, require
from scout.finite import LANGUAGES
from scout.generate import discover

# Project languages were specified before the recount. Incidental build scripts
# and documentation examples in other languages do not change the assignment.
PRIMARY = {"django": ".py", "curl": ".c"}
COUNTS = "language_counts.csv"
RESULTS = ROOT / "availability.json"


def count_suffixes(directory, records):
    """Input is a file list per pinned fix, one tracked regular-file path per line."""
    with (ROOT/COUNTS).open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "regular_files", "primary_files", "go_modules", "rust_files"])
        for r in records:
            paths = (directory/r["fix"]).read_text().splitlines()
            require(paths and len(paths) == len(set(paths)), "missing or duplicate paths")
            writer.writerow([r["id"], len(paths),
                             sum(x.endswith(PRIMARY[r["project"]]) for x in paths),
                             sum(x.split("/")[-1] == "go.mod" for x in paths),
                             sum(x.endswith(".rs") for x in paths)])


def replay(records, cli=False):
    counts = read(COUNTS)
    require([r["id"] for r in counts] == [r["id"] for r in records], "count register drift")
    result = {}
    with tempfile.TemporaryDirectory() as d:
        packet = Path(d)/"record"
        packet.mkdir()
        for i, (record, row) in enumerate(zip(records, counts, strict=True)):
            project = record["project"]
            tally = result.setdefault(project, Counter())
            tally["records"] += 1
            tally["regular_files"] += int(row["regular_files"])
            tally["primary_language_present_and_supported"] += int(
                int(row["primary_files"]) > 0 and PRIMARY[project] in LANGUAGES)
            tally["previous_language_gate"] += int(
                int(row["go_modules"]) > 0 or int(row["rust_files"]) > 0)
            # This unit is the metadata delivered in this dataset. A bibliography
            # link does not constitute an implementation or a machine model.
            (packet/"record.json").write_text(json.dumps(record))
            specs = list(discover(packet))
            if cli:
                out = Path(d)/str(i)
                proc = subprocess.run([sys.executable, "-m", "scout", "analyze", str(packet),
                                       "--plan", "-o", str(out)], text=True, capture_output=True)
                require(proc.returncode == (0 if specs else 2), proc.stderr)
                require(specs or "No supported transition interface" in proc.stderr, proc.stderr)
                require(json.loads((out/"plan.json").read_text()) == specs, "planner disagreement")
            tally["plans_from_metadata_only"] += int(bool(specs))
    return {"metadata": result, "implementation_plans": None, "detection_rate": None,
            "historical_programs_checked": 0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifests", type=Path, help="refresh suffix counts from archived filename lists")
    ap.add_argument("--cli", action="store_true", help="also run the actual read-only CLI per record")
    ap.add_argument("--check", action="store_true", help="compare with committed replay")
    args = ap.parse_args()
    detailed = [r for r in load() if r["domain"]]
    if args.manifests:
        count_suffixes(args.manifests, detailed)
    output = json.dumps(replay(detailed, args.cli), indent=2, sort_keys=True)+"\n"
    if args.check:
        require(output == RESULTS.read_text(), "replay drift")
    print(output, end="")
