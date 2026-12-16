"""Bounded RawNode recovery campaign. Ranking is fixed before evaluation."""
import json
from pathlib import Path
import sys
import tempfile

from scout.generate import command, project, trie
from scout.engine import run
from scout.patterns import G, N, A, I

checks = [
    ("Ready never publishes a write commit without two durable copies of A", G(A(N("unsafe"), I("anyCommittedA", "majorityStoredA")))),
    ("Each replica commits the reachable quorum prefix at each drain, including recovery", G(N("commitMismatch"))),
    ("Each applied index reaches exactly the quorum-committed prefix available locally after draining", G(N("applyMismatch"))),
    ("Ready delivers the committed prefix exactly once per boot from the snapshot", G(N("deliveryMismatch"))),
    ("Each durable log equals the reachable proposal prefix after each drain", G(N("logMismatch"))),
    ("Persisted HardState equals live HardState after each drain", G(N("diskMismatch"))),
    ("All replicas retain their vote for the sole campaigner across restart", G(N("voteMismatch"))),
    ("The leader tracks each durable log end accurately after draining", G(N("matchMismatch"))),
    ("Only the restarted replica forgets the elected leader ID", G(N("leadMismatch"))),
    ("The sole election advances every replica by exactly one term across recovery", G(N("termMismatch"))),
]

def main(repo):
    driver = Path(__file__).with_name("driver.go").resolve()
    with tempfile.TemporaryDirectory() as d:
        binary = str(Path(d) / "driver")
        command(["go", "build", "-mod=readonly", "-o", binary, str(driver)], repo, 300)
        raw = command([binary], d, 30)
    rows, names = trie(raw)
    graph, _ = project(rows, names, dict(path="go.mod", kind="rawnode"))
    jobs = [(formula, ()) for name, formula in checks]
    results = run(graph, jobs)
    print(json.dumps([dict(name=name, verdict=results[(formula, ())]["verdict"])
                      for name, formula in checks]))

if __name__ == "__main__":
    main(Path(sys.argv[1]))
