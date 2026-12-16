"""Reliable single-transaction model, adapted from Scout's prepare-vote exporter."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

from scout.engine import run
from scout.generate import command, project, rust_rows

HERE = Path(__file__).resolve().parent
SRC = Path("protocols/two-phase-commit/src/transition.rs")
SPEC = dict(kind="prepare-vote", peers=["p", "q", "r"], path=str(SRC))

# Ranked LTL checks. Terminal states stutter forever.
CLAIMS = [
    ("Commit requires unanimous willingness and yes votes", ("not", "unanimityViolation")),
    ("Start eventually leads to all three reports", ("implies", "do start", ("eventually", "allReported"))),
    ("Participant decisions agree with the coordinator", ("not", "conflictingReports")),
    ("A decision requires delivery of all three votes", ("implies", "decided", "receivedAll")),
    ("Unanimous willingness eventually leads to commit", ("implies", "willingAll", ("eventually", "commit"))),
    ("The coordinator ledger matches delivered votes by sender", "faithfulLedger"),
    ("Each prepare produces the participant's willingness as its vote", "faithfulVotes"),
    ("Pending decision messages carry the coordinator choice", "faithfulDecision"),
    ("Each report gives the participant's recorded decision", "faithfulReports"),
    ("Each node's start flag matches its initiation event", "startedAsExpected"),
]


def graph(repo):
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        d = Path(tmp)
        shutil.copyfile(repo / SRC, d / "source.rs")
        shutil.copyfile(HERE / "driver.rs", d / "driver.rs")
        command(["rustc", "--edition=2021", "driver.rs", "-o", "driver"], d)
        rows, names = rust_rows(command(["./driver"], d), SPEC)
    names = sorted(set(names) | {"receivedAll", "willingAll", "faithfulLedger",
                                "faithfulVotes", "faithfulDecision", "faithfulReports",
                                "startedAsExpected"})
    return project(rows, names, SPEC)[0]


if __name__ == "__main__":
    jobs = [(("always", formula), ()) for name, formula in CLAIMS]
    results = run(graph(Path(sys.argv[1])), jobs)
    print(json.dumps([dict(name=name, verdict=results[job]["verdict"])
                      for (name, _), job in zip(CLAIMS, jobs)]))
