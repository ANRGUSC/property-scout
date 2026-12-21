# Extended finite-model verification

This integration builds on Stateright-TL and Stateright Frontends PR #1 in each repository.
Use the merged frontend revision in the README, which pins the matching TL engine.
The existing temporal miner remains unchanged by default.
## Try a recovery regression

After the [native setup](../README.md#native-setup), run this in a fresh
directory with the installed wheel. A worker may finish or wait. In the
first graph it can retry after waiting. In the second it gets stuck.

```sh
python - <<'PY'
from pathlib import Path
import json
from scout.adapters import graph
for name, retry in [("before", True), ("after", False)]:
    edges = [[("finish", 1), ("wait", 2)], [], [("retry", 0)] if retry else []]
    g = graph([0], lambda i: edges[i], {"done": lambda i: i == 1}, {})
    Path(name + ".json").write_text(json.dumps(g))
PY
property-scout branch before.json -o baseline.json
property-scout branch-diff after.json baseline.json -o diff.json
python - <<'PY'
import json
from pathlib import Path
diff = json.loads(Path("diff.json").read_text())
assert len(diff["regressions"]) == 1
assert diff["cards"][0]["result"]["trap_states"] == 1
print("Recovery lost after wait")
PY
```

In both graphs an execution can avoid finishing forever. The regression
is the loss of the option to finish. The extended commands require fresh
output paths. Use trusted baseline files and inspect the regression list
even when the command completes successfully.


## Branching-time hypotheses

`property-scout branch graph.json.gz -o branching.json` proposes AG EF outcome
and restore goals, conditional AG (start/restore => EF outcome), and shared-path
E(F outcome1 & F outcome2) candidates. Roles are suggestions, not specifications;
use `--profile` to supply a reviewed observation profile. Constant predicates
are excluded at discovery. `--budget` caps checked candidates and the report
records the number proposed. `--product-limit` bounds engine product exploration.
No fairness is assumed. General CTL* failures identify an initial state, not
a linear counterexample to a branching formula. For AG EF, independent
reverse reachability checks the verdict, and a failing prefix is replayed to a
trap from which the goal cannot be reached.

`property-scout branch-diff changed.json.gz branching.json -o diff.json`
rechecks the frozen ASTs with the same completion and observation signature.
Regressions and loss of exercise are recorded separately; a new constant
observable is not evidence of a newly discovered guarantee.
`analyze --branching` adds these reports to baseline and comparison scenarios.
The old LTL report format, rankings and frozen historical pins stay intact.

## Rich fault environments

`property-scout fault-graph SOURCE -o graph.json.gz` compiles and runs the
existing pinned frontend fault models against a compatible trusted source
checkout, twice. It retains the graph and driver metadata; it does not change
the source or frontend checkout. Run `branch` and `mine` on that graph.
This is an optional alternative to the legacy automatic driver.

- Go: v3 RawNode module `go.etcd.io/raft/v3`, with three replicas, competing
  elections and proposals, point-in-time reads and durable-copy observations,
  directed partitions, packet loss/reordering, simulated cache-vs-fsync crash,
  and healing. The exported model uses the baseline embedding policy. These
  are bounded schedules, not arbitrary Raft workloads.
- Rust: compatible self-contained prepare/vote transition module with p/q/r
  fields. Calls actual handlers, explores a single bounded fault (loss,
  duplication, crash/restart), and a timeout/retry. Assertions are observable
  hazards where the harness can distinguish them from unrelated driver errors.
  This assumes the same protocol API, snapshot and checkpoint contract as
  the frontend example, not arbitrary Rust source.

Active reconfiguration, mixed-version deployments, leases, migration and
indeterminate retries still require a suitable custom environment. Protocol
coverage and history observability must be documented per harness.

## Explicit client histories

For a graph with action labels `call` and `return`, a register mapping is:

```json
{
  "kind": "register",
  "initial": 0,
  "actions": {
    "call": {"invoke": 1, "op": "read"},
    "return": {"return": 1, "value": 0}
  }
}
```

`property-scout check-history graph.json --mapping mapping.json --max-depth 64 --max-paths 1000 -o histories.jsonl`
checks bounded paths using the frontend exporter and Rust history checker
(`SCOUT_HISTORY` can specify the executable). Every action must be explicitly
mapped or assigned null. Session and transaction modes use the frontend's
documented schema; transaction checks require known version order.
The sidecar summary records pending/empty/truncated histories and verdicts.
Exit 0 means complete observed history coverage under the specified bounded
enumeration and mapped contract; 1 means a violation, 2 means incomplete or
inconclusive coverage. Do not use quotient graphs for history enumeration.

## Symmetry

For a complete graph and a proposed class ID per row,
`property-scout quotient graph.json --classes classes.json -o quotient.json`
audits state and raw action labels, step facts, and successor class sets before
merging. It retains the original-to-quotient map. This preserves propositional
temporal and branching observations, but not path multiplicity or original slot
identities. It is post-exploration compression, not a way to avoid the initial
10,000-state bound. For pre-exploration reduction, use the frontend's optional
audited Python symmetry API in a model-specific harness; do not merge
replicas with different observable roles or future transitions.

## Validation

The original PR experiment ran the full Property Scout unittest suite, bounded
register-history checks (including incomplete coverage), independent reverse
reachability and CTL* tests, quotient acceptance/rejection, and the two rich
source-bound exporters twice. The reference Go and Rust exports contained
67 and 4,465 states respectively. These are finite model observations, not
a Jepsen coverage benchmark or a performance comparison.

The [comparative benchmark](../evaluation/extended-benchmark.md) reports matched-graph regression coverage, controlled history and branching-time examples, driver graph sizes, and performance measurements.
