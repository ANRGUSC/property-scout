# When does keeping the original evidence save work?

A team approves a wider capacity range for a bounded queue each round.
A previous answer can be looked up only if its model and contract still
match. The [protocol](PROTOCOL.md) fixes two original operator workflows,
the candidate, three cyclic orders and two larger approval sizes.

## Outcomes at equal total CPU, including review

The original arm uses the archived [pilot B script](../v2/pilot/B/solve.py)
and Scout at 65786c2. It binds each checkpoint to the complete manifest.
As the manifest grows, that binding changes. Giving the same script
stable single-model manifests avoids this invalidation. This **partition
control was faster** than the candidate in every pair.

| One new approval per revision | Previous cumulative | Candidate at same budget | Previous partition | Candidate at partition budget |
|---|---:|---:|---:|---:|
| Trial 1 | 87 | 144 | 144 | 102 |
| Trial 2 | 90 | 144 | 144 | 105 |
| Trial 3 | 84 | 144 | 144 | 114 |

The candidate gained a median **65.5%** validated decisions relative to
the cumulative script. Duplicate submissions fell from 408, 439 and 405
to zero. At the lower partition budgets candidate coverage was **27.1%
lower** in the median. Neither partition nor candidate repeated a submitted
model across revisions. The reduction relative to partition is undefined.

The effect depends on approval frequency. With eight new approvals at
once, candidate coverage was 96 vs 144 against cumulative B and 48 vs 144
against partition. In one shot it was 0 vs 144 at either cutoff. The
candidate had started work but had no fully audited revision at that time.
All arms eventually completed all 144 decisions.

## What changed

The [initial measurement](initial.json) lost 14.6% coverage to cumulative
B in the median. Repeatedly mounting and replaying unchanged prior evidence
took longer than running some checks again. The [follow-up](results.json)
uses a new bounded in-memory ReplaySession. It compares every byte of
the original manifest, ledger payload, repeat and graph plus the current
single-model contract. Changes cause a fresh audit or a refusal. Callers
get a fresh copy of the historical raw answers. Existing review decisions
do not transfer. See [the example](work.py) and [mutation tests](../../tests/test_incremental_replay.py).

Both arms check a real Python deque with identical items. Capacities 1–48
are correlated configurations. An independently written integer oracle
predicts reachable lengths and the three verdicts. A push leaves an item
present and a path to empty exists from every state. Infinite idle steps
after a push refute unconditional eventual draining. Every progress
counterexample must replay on the contract.

The script uses native LTL and a Python recovery traversal. The candidate
uses portable checking with mandatory repeats and sensitivity probes.
It issues 144 primary queries, 144 repeat queries and 192 probe queries
in a full one-at-a-time run. Original engine counters omit its Python
recovery traversal. Total process CPU includes that work, imports,
differencing, persistence and independent review. Each pair is truncated
at its lower full CPU cost. The common input preparation is measured once.
Neither operator uses human or inference calls while running. The study
does not measure the human time to author or maintain the scripts, or
support a general developer productivity estimate.

## Reproduce

Use a full Git checkout, Python 3.11+ on Linux and the [pinned native
tools](../../docs/projects.md). The native LTL SHA-256 is
`28d2042e2bee127ea3a4da7631a8f1eb2d1aa52592f1439c923b7e635d259fd1`.
The release contains the measured Scout implementation. The results
include harness fingerprints, submission and review times and answer
digests. The first commands verify the archived arithmetic. A fresh run
regenerates the evidence and replays the violations. Use fresh paths.

```sh
python -m evaluation.growth.measure evaluation/growth/initial.json
python -m evaluation.growth.measure evaluation/growth/results.json
python -m evaluation.growth.measure fresh.json --run fresh-output
```
